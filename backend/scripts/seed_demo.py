"""Seed a demo site with N days of simulated 5-minute readings so charts have history.
Usage: python -m scripts.seed_demo [days]"""
import asyncio, json, sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.db import Reading, Site, get_session, init_db
from app.drivers.mock import MockDriver


async def main(days: int):
    init_db()
    cfg = {"pv_kw": 8.2, "battery_kwh": 5, "base_load_w": 600, "ev_charge_kw": 7, "timezone": "Asia/Manila"}
    with get_session() as s:
        site = s.query(Site).filter_by(name="Demo home").first()
        if not site:
            site = Site(name="Demo home", driver_id="mock", config_json=json.dumps(cfg), poll_seconds=10)
            s.add(site); s.commit(); s.refresh(site)
        drv = MockDriver(cfg)
        tz = ZoneInfo(cfg["timezone"])
        t = datetime.now(tz) - timedelta(days=days)
        end = datetime.now(tz)
        drv._local_now = lambda: t  # drive the simulator's clock
        rows = []
        while t < end:
            snap = await drv.read_snapshot()
            rows.append(Reading(site_id=site.id, ts=t.astimezone(timezone.utc).replace(tzinfo=None),
                pv_power_w=snap.pv_power_w, load_power_w=snap.load_power_w, battery_power_w=snap.battery_power_w,
                battery_soc_pct=snap.battery_soc_pct, grid_power_w=snap.grid_power_w,
                energy_pv_today_kwh=snap.energy_pv_today_kwh, energy_load_today_kwh=snap.energy_load_today_kwh,
                energy_import_today_kwh=snap.energy_import_today_kwh, energy_export_today_kwh=snap.energy_export_today_kwh,
                extra_json=json.dumps(snap.extra)))
            t += timedelta(minutes=5)
        s.add_all(rows); s.commit()
        print(f"seeded {len(rows)} readings for site {site.id}")

asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 2))
