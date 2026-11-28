import uuid
from fastapi.testclient import TestClient

from app.database.database import init_db
from app.main import app

init_db()
client = TestClient(app)


def test_multi_tenant_application_enrollment_otlp_and_token_lifecycle():
    suffix = uuid.uuid4().hex[:6]
    # 1. Register Company A and Company B
    res_a = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": f"Company A {suffix}",
            "email": f"admin-a-{suffix}@companya.com",
            "password": "password123",
            "websites": [],
        },
    )
    assert res_a.status_code == 200
    token_a = res_a.json()["token"]

    res_b = client.post(
        "/api/v1/auth/signup",
        json={
            "company_name": f"Company B {suffix}",
            "email": f"admin-b-{suffix}@companyb.com",
            "password": "password123",
            "websites": [],
        },
    )
    assert res_b.status_code == 200
    token_b = res_b.json()["token"]

    # 2. Enroll Application under Company A
    enroll_res = client.post(
        "/api/v1/applications",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "name": f"Image Processing Workload {suffix}",
            "description": "Flask image processor",
            "technology": "Python / Flask",
            "environment": "Development",
            "metrics_enabled": True,
            "logs_enabled": True,
            "traces_enabled": True,
        },
    )
    assert enroll_res.status_code == 200
    enroll_data = enroll_res.json()
    app_uid = enroll_data["application"]["app_uid"]
    ingest_token = enroll_data["ingestion_token"]
    assert app_uid.startswith("app_")
    assert ingest_token.startswith("otel_app_")

    # 3. Tenant isolation: Company B cannot list or inspect Company A's app
    list_b = client.get("/api/v1/applications", headers={"Authorization": f"Bearer {token_b}"})
    assert list_b.status_code == 200
    assert all(a["app_uid"] != app_uid for a in list_b.json()["applications"])

    tel_b = client.get(
        f"/api/v1/applications/{app_uid}/telemetry",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert tel_b.status_code == 404

    # 4. Ingest OTLP metrics, logs, and traces authenticated by ingestion token
    m_res = client.post(
        "/api/v1/otlp/v1/metrics",
        headers={"Authorization": f"Bearer {ingest_token}"},
        json={"cpu_percent": 42.5, "memory_percent": 55.0, "application_id": "spoofed_id"},
    )
    assert m_res.status_code == 200
    assert m_res.json()["application_id"] == app_uid  # Must ignore spoofed payload ID

    l_res = client.post(
        "/api/v1/otlp/v1/logs",
        headers={"Authorization": f"Bearer {ingest_token}"},
        json={"resourceLogs": [{"body": "Image resized"}]},
    )
    assert l_res.status_code == 200

    t_res = client.post(
        "/api/v1/otlp/v1/traces",
        headers={"Authorization": f"Bearer {ingest_token}"},
        json={"resourceSpans": [{"span": "resize_op"}]},
    )
    assert t_res.status_code == 200

    # 5. Rotate token -> old token must be rejected (403), new token succeeds
    rot_res = client.post(
        f"/api/v1/applications/{app_uid}/rotate-token",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert rot_res.status_code == 200
    new_ingest_token = rot_res.json()["ingestion_token"]

    old_try = client.post(
        "/api/v1/otlp/v1/metrics",
        headers={"Authorization": f"Bearer {ingest_token}"},
        json={"cpu_percent": 10.0, "memory_percent": 20.0},
    )
    assert old_try.status_code == 403

    new_try = client.post(
        "/api/v1/otlp/v1/metrics",
        headers={"Authorization": f"Bearer {new_ingest_token}"},
        json={"cpu_percent": 10.0, "memory_percent": 20.0},
    )
    assert new_try.status_code == 200

    # 6. Revoke token -> new token is also rejected (403)
    rev_res = client.post(
        f"/api/v1/applications/{app_uid}/revoke",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert rev_res.status_code == 200

    rev_try = client.post(
        "/api/v1/otlp/v1/metrics",
        headers={"Authorization": f"Bearer {new_ingest_token}"},
        json={"cpu_percent": 10.0, "memory_percent": 20.0},
    )
    assert rev_try.status_code == 403
