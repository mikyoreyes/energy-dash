"""Derived metrics from stored readings. Pure functions, easy to unit test."""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import Reading


def _energy_from_power(rows: list[Reading], attr: str, sign: int = 1) -> float:
    """Trapezoidal kWh integration of a power series (only the given sign)."""
    kwh = 0.0
    for a, b in zip(rows, rows[1:]):
        dt_h = (b.ts - a.ts).total_seconds() / 3600
        if dt_h <= 0 or dt_h > 1:  # gap → skip
            continue
        pa = max(sign * getattr(a, attr), 0)
        pb = max(sign * getattr(b, attr), 0)
        kwh += (pa + pb) / 2 * dt_h / 1000
    return kwh


def daily_summary(session: Session, site_id: int, day_start_utc: datetime) -> dict:
    day_end = day_start_utc + timedelta(days=1)
    rows = list(
        session.scalars(
            select(Reading)
            .where(Reading.site_id == site_id, Reading.ts >= day_start_utc, Reading.ts < day_end)
            .order_by(Reading.ts)
        )
    )
    if not rows:
        return {"samples": 0}

    pv = _energy_from_power(rows, "pv_power_w")
    load = _energy_from_power(rows, "load_power_w")
    imp = _energy_from_power(rows, "grid_power_w", +1)
    exp = _energy_from_power(rows, "grid_power_w", -1)
    batt_in = _energy_from_power(rows, "battery_power_w", -1)
    batt_out = _energy_from_power(rows, "battery_power_w", +1)

    # Prefer the inverter's own daily counters when the driver reports them
    # (they cover the whole day even if we only started polling recently).
    last = rows[-1]
    source = "integrated"
    if (last.energy_pv_today_kwh or last.energy_load_today_kwh or last.energy_import_today_kwh or last.energy_export_today_kwh):
        pv, load, imp, exp = last.energy_pv_today_kwh, last.energy_load_today_kwh, last.energy_import_today_kwh, last.energy_export_today_kwh
        source = "inverter"

    self_consumed = max(pv - exp, 0)
    return {
        "samples": len(rows),
        "source": source,
        "pv_kwh": round(pv, 2),
        "load_kwh": round(load, 2),
        "grid_import_kwh": round(imp, 2),
        "grid_export_kwh": round(exp, 2),
        "battery_charge_kwh": round(batt_in, 2),
        "battery_discharge_kwh": round(batt_out, 2),
        "self_consumption_pct": round(100 * self_consumed / pv, 1) if pv > 0 else None,
        "self_sufficiency_pct": round(100 * (load - imp) / load, 1) if load > 0 else None,
        "peak_pv_w": max(r.pv_power_w for r in rows),
        "peak_load_w": max(r.load_power_w for r in rows),
        "soc_min": min(r.battery_soc_pct for r in rows),
        "soc_max": max(r.battery_soc_pct for r in rows),
    }


def history(session: Session, site_id: int, since: datetime, bucket_minutes: int = 5) -> list[dict]:
    """Downsampled series for charts (average per bucket)."""
    rows = session.execute(
        select(
            func.min(Reading.ts),
            func.avg(Reading.pv_power_w),
            func.avg(Reading.load_power_w),
            func.avg(Reading.battery_power_w),
            func.avg(Reading.battery_soc_pct),
            func.avg(Reading.grid_power_w),
        )
        .where(Reading.site_id == site_id, Reading.ts >= since)
        .group_by(func.strftime("%Y-%m-%d %H", Reading.ts), (func.strftime("%M", Reading.ts) / bucket_minutes))
        .order_by(func.min(Reading.ts))
    ).all()
    return [
        {
            "ts": r[0].isoformat() + "Z",
            "pv_power_w": round(r[1]),
            "load_power_w": round(r[2]),
            "battery_power_w": round(r[3]),
            "battery_soc_pct": round(r[4], 1),
            "grid_power_w": round(r[5]),
        }
        for r in rows
    ]
