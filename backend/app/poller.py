"""One asyncio task per site: build its driver, poll, store, and fan out to
websocket subscribers. Sites can be added/removed at runtime."""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any

from .db import Reading, Site, get_session
from .drivers.base import DriverError
from .drivers.registry import build_driver

log = logging.getLogger("poller")


class SiteBroadcaster:
    def __init__(self) -> None:
        self._subs: dict[int, set[asyncio.Queue]] = {}

    def subscribe(self, site_id: int) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=50)
        self._subs.setdefault(site_id, set()).add(q)
        return q

    def unsubscribe(self, site_id: int, q: asyncio.Queue) -> None:
        self._subs.get(site_id, set()).discard(q)

    def publish(self, site_id: int, payload: dict[str, Any]) -> None:
        for q in list(self._subs.get(site_id, ())):
            if q.full():
                q.get_nowait()
            q.put_nowait(payload)


class Poller:
    def __init__(self) -> None:
        self.tasks: dict[int, asyncio.Task] = {}
        self.status: dict[int, dict[str, Any]] = {}
        self.broadcaster = SiteBroadcaster()

    async def start_all(self) -> None:
        with get_session() as s:
            for site in s.query(Site).all():
                self.start(site)

    def start(self, site: Site) -> None:
        self.stop(site.id)
        self.tasks[site.id] = asyncio.create_task(self._run(site), name=f"poll-site-{site.id}")

    def stop(self, site_id: int) -> None:
        t = self.tasks.pop(site_id, None)
        if t:
            t.cancel()
        self.status.pop(site_id, None)

    async def stop_all(self) -> None:
        for sid in list(self.tasks):
            self.stop(sid)

    async def _run(self, site: Site) -> None:
        driver = build_driver(site.driver_id, site.config)
        backoff = site.poll_seconds
        while True:
            try:
                await driver.connect()
                backoff = site.poll_seconds
                while True:
                    snap = await driver.read_snapshot()
                    with get_session() as s:
                        s.add(
                            Reading(
                                site_id=site.id,
                                ts=snap.ts.astimezone(timezone.utc).replace(tzinfo=None),
                                pv_power_w=snap.pv_power_w,
                                load_power_w=snap.load_power_w,
                                battery_power_w=snap.battery_power_w,
                                battery_soc_pct=snap.battery_soc_pct,
                                grid_power_w=snap.grid_power_w,
                                energy_pv_today_kwh=snap.energy_pv_today_kwh,
                                energy_load_today_kwh=snap.energy_load_today_kwh,
                                energy_import_today_kwh=snap.energy_import_today_kwh,
                                energy_export_today_kwh=snap.energy_export_today_kwh,
                                extra_json=json.dumps(snap.extra),
                            )
                        )
                        s.commit()
                    self.status[site.id] = {"ok": True, "last_ts": snap.ts.isoformat(), "error": None}
                    self.broadcaster.publish(site.id, snap.to_dict())
                    await asyncio.sleep(site.poll_seconds)
            except asyncio.CancelledError:
                await driver.close()
                raise
            except (DriverError, OSError, Exception) as e:  # noqa: BLE001
                log.warning("site %s poll error: %s", site.id, e)
                self.status[site.id] = {
                    "ok": False,
                    "last_ts": self.status.get(site.id, {}).get("last_ts"),
                    "error": str(e),
                    "at": datetime.now(timezone.utc).isoformat(),
                }
                await driver.close()
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, 300)


poller = Poller()
