from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.database import SessionLocal
from app.monitoring.demo_service import demo_service

router = APIRouter()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/scenarios")
def list_demo_scenarios():
    """List all supported controlled demonstration scenarios."""
    return {
        "target": "autoheal-target",
        "scenarios": demo_service.list_scenarios(),
    }


@router.get("/status")
def get_demo_status(db: Session = Depends(get_db)):
    """Retrieve live target container state, telemetry, and active scenario status."""
    return demo_service.get_status(db)


@router.post("/scenarios/{scenario_id}/start")
def start_demo_scenario(scenario_id: str, db: Session = Depends(get_db)):
    """Start an isolated, bounded demonstration fault injection on autoheal-target."""
    try:
        return demo_service.start_scenario(db, scenario_id)
    except ValueError as exc:
        err_msg = str(exc)
        status_code = 409 if "currently RUNNING" in err_msg else 400
        raise HTTPException(status_code=status_code, detail=err_msg)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to start scenario: {exc}")


@router.post("/reset")
def reset_demo_state(db: Session = Depends(get_db)):
    """Reset all active demonstration fault simulations on autoheal-target."""
    try:
        return demo_service.reset(db)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to reset demo: {exc}")
