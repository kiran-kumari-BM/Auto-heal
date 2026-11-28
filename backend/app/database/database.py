from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase

# Store the database inside the backend directory.
BASE_DIR = Path(__file__).resolve().parents[2]
DATABASE_URL = f"sqlite:///{BASE_DIR / 'autoheal.db'}"


class Base(DeclarativeBase):
    pass


engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


def run_migrations(target_engine=None):
    """Safely apply schema migrations to preserve existing database records."""
    eng = target_engine or engine
    with eng.connect() as conn:
        # Check incidents table
        res = conn.execute(text("PRAGMA table_info(incidents)"))
        cols = {row[1] for row in res.fetchall()}
        if cols:
            if "resolved_at" not in cols:
                conn.execute(text("ALTER TABLE incidents ADD COLUMN resolved_at DATETIME;"))
            if "resolution_reason" not in cols:
                conn.execute(text("ALTER TABLE incidents ADD COLUMN resolution_reason VARCHAR(1000);"))

        # Check container_metrics table
        res = conn.execute(text("PRAGMA table_info(container_metrics)"))
        metric_cols = {row[1] for row in res.fetchall()}
        if metric_cols:
            if "network_rx_bps" not in metric_cols:
                conn.execute(text("ALTER TABLE container_metrics ADD COLUMN network_rx_bps FLOAT DEFAULT 0.0;"))
            if "network_tx_bps" not in metric_cols:
                conn.execute(text("ALTER TABLE container_metrics ADD COLUMN network_tx_bps FLOAT DEFAULT 0.0;"))
            if "disk_read_bps" not in metric_cols:
                conn.execute(text("ALTER TABLE container_metrics ADD COLUMN disk_read_bps FLOAT DEFAULT 0.0;"))
            if "disk_write_bps" not in metric_cols:
                conn.execute(text("ALTER TABLE container_metrics ADD COLUMN disk_write_bps FLOAT DEFAULT 0.0;"))
            if "restart_count" not in metric_cols:
                conn.execute(text("ALTER TABLE container_metrics ADD COLUMN restart_count INTEGER DEFAULT 0;"))
            if "uptime_seconds" not in metric_cols:
                conn.execute(text("ALTER TABLE container_metrics ADD COLUMN uptime_seconds FLOAT DEFAULT 0.0;"))
            if "container_state" not in metric_cols:
                conn.execute(text("ALTER TABLE container_metrics ADD COLUMN container_state VARCHAR(50) DEFAULT 'running';"))

        # Check external_targets table
        res = conn.execute(text("PRAGMA table_info(external_targets)"))
        ext_cols = {row[1] for row in res.fetchall()}
        if ext_cols and "company_id" not in ext_cols:
            conn.execute(text("ALTER TABLE external_targets ADD COLUMN company_id INTEGER;"))

        conn.commit()


def init_db(target_engine=None):
    # Import models before creating tables.
    from app.database import models  # noqa: F401

    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)
    run_migrations(eng)
