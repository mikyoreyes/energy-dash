"""SQLite storage via SQLAlchemy. Swap the URL for Postgres/Timescale later."""
from __future__ import annotations

from typing import Optional

import json
import os
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, Integer, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

DB_URL = os.environ.get("ENERGY_DB_URL", "sqlite:///./data/energy.db")
os.makedirs("./data", exist_ok=True)
engine = create_engine(DB_URL, connect_args={"check_same_thread": False} if DB_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Site(Base):
    __tablename__ = "sites"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    driver_id: Mapped[str] = mapped_column(String(60))
    config_json: Mapped[str] = mapped_column(Text)  # driver config (wizard output)
    poll_seconds: Mapped[int] = mapped_column(Integer, default=10)
    timezone: Mapped[str] = mapped_column(String(60), default="Asia/Manila")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    @property
    def config(self) -> dict:
        return json.loads(self.config_json)

    def to_dict(self, redact: bool = True) -> dict:
        cfg = self.config
        if redact:
            cfg = {k: ("••••" if "pass" in k or "token" in k or "secret" in k else v) for k, v in cfg.items()}
        return {
            "id": self.id,
            "name": self.name,
            "driver_id": self.driver_id,
            "config": cfg,
            "poll_seconds": self.poll_seconds,
            "timezone": self.timezone,
            "created_at": self.created_at.isoformat(),
        }


class Reading(Base):
    __tablename__ = "readings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    site_id: Mapped[int] = mapped_column(Integer, index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, index=True)
    pv_power_w: Mapped[float] = mapped_column(Float)
    load_power_w: Mapped[float] = mapped_column(Float)
    battery_power_w: Mapped[float] = mapped_column(Float)
    battery_soc_pct: Mapped[float] = mapped_column(Float)
    grid_power_w: Mapped[float] = mapped_column(Float)
    energy_pv_today_kwh: Mapped[float] = mapped_column(Float, default=0)
    energy_load_today_kwh: Mapped[float] = mapped_column(Float, default=0)
    energy_import_today_kwh: Mapped[float] = mapped_column(Float, default=0)
    energy_export_today_kwh: Mapped[float] = mapped_column(Float, default=0)
    extra_json: Mapped[str] = mapped_column(Text, default="{}")

    def to_dict(self) -> dict:
        return {
            "ts": self.ts.replace(tzinfo=None).isoformat() + "Z",
            "pv_power_w": self.pv_power_w,
            "load_power_w": self.load_power_w,
            "battery_power_w": self.battery_power_w,
            "battery_soc_pct": self.battery_soc_pct,
            "grid_power_w": self.grid_power_w,
            "energy_pv_today_kwh": self.energy_pv_today_kwh,
            "energy_load_today_kwh": self.energy_load_today_kwh,
            "energy_import_today_kwh": self.energy_import_today_kwh,
            "energy_export_today_kwh": self.energy_export_today_kwh,
            "extra": json.loads(self.extra_json or "{}"),
        }


def init_db() -> None:
    Base.metadata.create_all(engine)


def get_session() -> Session:
    return SessionLocal()


def latest_reading(session: Session, site_id: int) -> Optional[Reading]:
    return session.scalars(
        select(Reading).where(Reading.site_id == site_id).order_by(Reading.ts.desc()).limit(1)
    ).first()
