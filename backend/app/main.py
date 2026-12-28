"""Energy Dash API."""
from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .db import Site, get_session, init_db, latest_reading
from .discover import local_subnet, sweep
from .drivers.base import DriverError
from .drivers.registry import build_driver, list_drivers
from .insights.summary import daily_summary, history
from .poller import poller

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    await poller.start_all()
    yield
    await poller.stop_all()


app = FastAPI(title="Energy Dash", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ---------- setup / drivers ----------

class TestRequest(BaseModel):
    driver_id: str
    config: dict[str, Any]


class SiteCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    driver_id: str
    config: dict[str, Any]
    poll_seconds: int = Field(default=10, ge=2, le=600)
    timezone: str = "Asia/Manila"


@app.get("/api/drivers")
def api_drivers():
    return list_drivers()


@app.post("/api/drivers/test")
async def api_test_driver(req: TestRequest):
    try:
        driver = build_driver(req.driver_id, req.config)
        return await asyncio.wait_for(driver.test_connection(), timeout=15)
    except (KeyError, ValueError) as e:
        raise HTTPException(400, str(e))
    except (DriverError, OSError, asyncio.TimeoutError) as e:
        return {"ok": False, "error": str(e) or "timeout"}


@app.get("/api/discover")
async def api_discover(subnet: Optional[str] = None):
    """Sweep the LAN for inverter dongles. Takes a few seconds on a /24."""
    return await sweep(subnet)


@app.get("/api/discover/subnet")
def api_discover_subnet():
    return {"subnet": local_subnet()}


# ---------- sites ----------

@app.get("/api/sites")
def api_sites():
    with get_session() as s:
        out = []
        for site in s.query(Site).order_by(Site.id).all():
            d = site.to_dict()
            d["status"] = poller.status.get(site.id, {"ok": None})
            lr = latest_reading(s, site.id)
            d["latest"] = lr.to_dict() if lr else None
            out.append(d)
        return out


@app.post("/api/sites", status_code=201)
async def api_create_site(body: SiteCreate):
    try:
        build_driver(body.driver_id, body.config)  # validate
    except (KeyError, ValueError) as e:
        raise HTTPException(400, str(e))
    with get_session() as s:
        site = Site(
            name=body.name,
            driver_id=body.driver_id,
            config_json=json.dumps(body.config),
            poll_seconds=body.poll_seconds,
            timezone=body.timezone,
        )
        s.add(site)
        s.commit()
        s.refresh(site)
        poller.start(site)
        return site.to_dict()


@app.delete("/api/sites/{site_id}", status_code=204)
async def api_delete_site(site_id: int):
    with get_session() as s:
        site = s.get(Site, site_id)
        if not site:
            raise HTTPException(404)
        poller.stop(site_id)
        s.delete(site)
        s.commit()


@app.get("/api/sites/{site_id}/latest")
def api_latest(site_id: int):
    with get_session() as s:
        lr = latest_reading(s, site_id)
        if not lr:
            raise HTTPException(404, "no readings yet")
        return lr.to_dict()


@app.get("/api/sites/{site_id}/history")
def api_history(site_id: int, hours: int = 24, bucket: int = 5):
    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=hours)
    with get_session() as s:
        return history(s, site_id, since, bucket)


@app.get("/api/sites/{site_id}/summary")
def api_summary(site_id: int, date: Optional[str] = None):
    with get_session() as s:
        site = s.get(Site, site_id)
        if not site:
            raise HTTPException(404)
        tz = ZoneInfo(site.timezone)
        day = datetime.strptime(date, "%Y-%m-%d").date() if date else datetime.now(tz).date()
        local_start = datetime.combine(day, datetime.min.time(), tzinfo=tz)
        utc_start = local_start.astimezone(timezone.utc).replace(tzinfo=None)
        return {"date": day.isoformat(), **daily_summary(s, site_id, utc_start)}


@app.websocket("/ws/sites/{site_id}")
async def ws_live(ws: WebSocket, site_id: int):
    await ws.accept()
    q = poller.broadcaster.subscribe(site_id)
    try:
        while True:
            payload = await q.get()
            await ws.send_json(payload)
    except WebSocketDisconnect:
        pass
    finally:
        poller.broadcaster.unsubscribe(site_id, q)


@app.get("/api/health")
def health():
    return {"ok": True, "sites_polling": list(poller.tasks)}
