import base64
import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app.adapters.prometheus.external_scraper import ExternalWebsiteCollector
from app.database.database import SessionLocal
from app.database.models import AuditEvent, CompanyUser, ExternalTarget

router = APIRouter(
    prefix="/auth",
    tags=["Company Auth & Onboarding"],
)

AUTH_SECRET = os.getenv("AUTOHEAL_AUTH_SECRET", "autoheal-enterprise-sre-secret-key-2026")


def _hash_password(password: str, salt: Optional[str] = None) -> str:
    salt_hex = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_hex.encode("utf-8"), 100_000).hex()
    return f"{salt_hex}${digest}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, expected_digest = stored.split("$", 1)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_hex.encode("utf-8"), 100_000).hex()
        return hmac.compare_digest(actual, expected_digest)
    except Exception:
        return False


def _create_token(user: CompanyUser) -> str:
    payload = {
        "sub": user.id,
        "email": user.email,
        "company_name": user.company_name,
        "role": user.role,
        "exp": int((datetime.now(timezone.utc) + timedelta(days=7)).timestamp()),
    }
    raw = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("utf-8")
    sig = hmac.new(AUTH_SECRET.encode("utf-8"), raw.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def _decode_token(token: str) -> dict:
    try:
        raw, sig = token.split(".", 1)
        expected_sig = hmac.new(AUTH_SECRET.encode("utf-8"), raw.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            raise ValueError("Invalid token signature")
        payload = json.loads(base64.urlsafe_b64decode(raw.encode("utf-8")).decode("utf-8"))
        if payload.get("exp", 0) < int(datetime.now(timezone.utc).timestamp()):
            raise ValueError("Token expired")
        return payload
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"Invalid or expired session token: {exc}") from exc


class WebsiteOnboardingItem(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    metrics_url: str = Field(..., min_length=5, max_length=1024)
    environment: str = Field(default="production", max_length=50)
    memory_limit_mb: int = Field(default=512, ge=32, le=65536)


class CompanySignupRequest(BaseModel):
    company_name: str = Field(..., min_length=2, max_length=255)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    websites: list[WebsiteOnboardingItem] = Field(default_factory=list)


class CompanyLoginRequest(BaseModel):
    email: str
    password: str


@router.post("/signup")
def company_signup(payload: CompanySignupRequest):
    """
    Register a new company account and immediately onboard its deployed
    Prometheus-embedded websites into AutoHeal & Prometheus service discovery.
    """
    session = SessionLocal()
    try:
        email_norm = payload.email.strip().lower()
        existing = session.query(CompanyUser).filter(CompanyUser.email == email_norm).first()
        if existing:
            raise HTTPException(status_code=409, detail="An account with this work email already exists.")

        user = CompanyUser(
            company_name=payload.company_name.strip(),
            email=email_norm,
            password_hash=_hash_password(payload.password),
            role="admin",
        )
        session.add(user)
        session.flush()

        registered_sites = []
        collector = ExternalWebsiteCollector()
        for site in payload.websites:
            name_clean = site.name.strip()
            url_clean = site.metrics_url.strip()
            if not name_clean or not url_clean:
                continue

            dup = session.query(ExternalTarget).filter(ExternalTarget.name == name_clean).first()
            if dup:
                continue

            target = ExternalTarget(
                company_id=user.id,
                name=name_clean,
                metrics_url=url_clean,
                environment=site.environment.strip() or "production",
                memory_limit_mb=site.memory_limit_mb,
                enabled=True,
                last_status="unknown",
            )
            session.add(target)
            session.flush()

            try:
                res = collector.scrape_target(target)
                target.last_status = res["status"]
                target.last_latency_ms = res["latency_ms"]
                target.last_scraped_at = datetime.now(timezone.utc)
                target.last_error = res["error"]
            except Exception as exc:
                target.last_status = "down"
                target.last_scraped_at = datetime.now(timezone.utc)
                target.last_error = str(exc)

            registered_sites.append({
                "id": target.id,
                "name": target.name,
                "metrics_url": target.metrics_url,
                "last_status": target.last_status,
            })

        session.add(
            AuditEvent(
                event_type="company_registered",
                resource_type="company",
                resource_id=str(user.id),
                actor=email_norm,
                details=json.dumps({
                    "company_name": user.company_name,
                    "websites_registered": len(registered_sites),
                }),
                timestamp=datetime.now(timezone.utc),
            )
        )
        session.commit()
        session.refresh(user)

        if registered_sites:
            ExternalWebsiteCollector.sync_prometheus_file_sd(session)

        return {
            "token": _create_token(user),
            "user": {
                "id": user.id,
                "company_name": user.company_name,
                "email": user.email,
                "role": user.role,
            },
            "registered_websites": registered_sites,
        }
    finally:
        session.close()


@router.post("/login")
def company_login(payload: CompanyLoginRequest):
    """Authenticate an existing company operator."""
    session = SessionLocal()
    try:
        email_norm = payload.email.strip().lower()
        user = session.query(CompanyUser).filter(CompanyUser.email == email_norm).first()
        if not user or not _verify_password(payload.password, user.password_hash):
            raise HTTPException(status_code=401, detail="Invalid work email or password.")

        return {
            "token": _create_token(user),
            "user": {
                "id": user.id,
                "company_name": user.company_name,
                "email": user.email,
                "role": user.role,
            },
        }
    finally:
        session.close()


@router.get("/me")
def get_current_company_user(authorization: Optional[str] = Header(default=None)):
    """Validate Bearer token and return the authenticated company profile."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing authentication token.")
    token = authorization.split(" ", 1)[1].strip()
    payload = _decode_token(token)
    return {
        "id": payload["sub"],
        "company_name": payload["company_name"],
        "email": payload["email"],
        "role": payload.get("role", "admin"),
    }
