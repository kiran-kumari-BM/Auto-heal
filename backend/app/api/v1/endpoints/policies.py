from fastapi import APIRouter
from app.database.database import SessionLocal
from app.database.models import RecoveryPolicy

router = APIRouter(
    prefix="/policies",
    tags=["Policies"],
)


@router.get("/")
def list_policies():
    """List configured recovery policies (read-only)."""
    session = SessionLocal()
    try:
        policies = session.query(RecoveryPolicy).all()
        return {
            "count": len(policies),
            "policies": [
                {
                    "id": p.id,
                    "policy_name": p.policy_name,
                    "action": p.action,
                    "target_label": p.target_label,
                    "enabled": p.enabled,
                    "requires_approval": p.requires_approval,
                    "max_attempts": p.max_attempts,
                    "cooldown_seconds": p.cooldown_seconds,
                }
                for p in policies
            ],
        }
    finally:
        session.close()
