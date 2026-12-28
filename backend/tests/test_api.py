import os
os.environ["ENERGY_DB_URL"] = "sqlite:///./data/test.db"
from fastapi.testclient import TestClient
from app.main import app


def test_setup_flow():
    with TestClient(app) as c:
        drivers = c.get("/api/drivers").json()
        assert any(d["id"] == "mock" for d in drivers)
        t = c.post("/api/drivers/test", json={"driver_id": "mock", "config": {"pv_kw": 8.2}}).json()
        assert t["ok"] and "pv_power_w" in t["snapshot"]
        r = c.post("/api/sites", json={"name": "Test site", "driver_id": "mock", "config": {"pv_kw": 8.2}, "poll_seconds": 2})
        assert r.status_code == 201, r.text
        sid = r.json()["id"]
        assert any(s["id"] == sid for s in c.get("/api/sites").json())
        assert c.get(f"/api/sites/{sid}/summary").status_code == 200
        assert c.delete(f"/api/sites/{sid}").status_code == 204
