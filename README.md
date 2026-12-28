# ⚡ Energy Dash

Open-source solar + battery monitoring for installers and homeowners. Pick your
inverter from a list, enter its connection details, and get a live energy-flow
dashboard, daily stats, and history — all running on a small box on the LAN.

Status: **v0.1** — setup wizard, live dashboard, simulator driver, and two real
drivers awaiting hardware confirmation: LuxPower (WiFi/LAN dongle, local TCP) and
Deye / Sunsynk (Modbus TCP).

## Quick start

Without Docker (needs Python 3.9+ — 3.11+ recommended — and Node 20+):

```bash
./dev.sh
# open http://localhost:5173  →  Add site  →  Simulator
```

`dev.sh` creates a virtualenv in `backend/.venv`, installs dependencies the first
time, and runs both servers with hot reload. Or run them by hand:

```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --port 8000
# in another terminal — proxies /api and /ws to :8000
cd frontend && npm install && npm run dev
```

With Docker (for a Pi / mini PC deployment):

```bash
docker compose up --build
# open http://localhost:8080
```

Tests: `cd backend && pytest`

## How it works

```
backend/app/
  drivers/          one module per inverter family
    base.py         InverterDriver interface + normalized Snapshot
    registry.py     brand → driver map; exposes each driver's config_schema to the wizard
    mock.py         simulator (realistic PH solar day, household load, optional EV block)
    deye_sunsynk.py Modbus TCP driver
    luxpower.py     LuxPower dongle local-TCP driver (protocol test in tests/test_luxpower.py)
  poller.py         one asyncio task per site; stores readings, fans out over websocket
  insights/         kWh integration, self-consumption / self-sufficiency, history buckets
  db.py             SQLAlchemy models (SQLite by default; set ENERGY_DB_URL for Postgres)
  main.py           FastAPI routes + /ws/sites/{id}
frontend/src/
  pages/SetupWizard.tsx   renders fields straight from the driver's config_schema
  pages/SiteDashboard.tsx live flow diagram, today's stats, 24 h chart
  components/EnergyFlow.tsx
```

### Snapshot sign conventions (W)

| field             | meaning                                   |
|-------------------|-------------------------------------------|
| `pv_power_w`      | solar production (≥ 0)                    |
| `load_power_w`    | house consumption (≥ 0)                   |
| `battery_power_w` | **+ discharging, − charging**             |
| `grid_power_w`    | **+ importing, − exporting**              |

Balance: `load ≈ pv + battery + grid`.

## Adding an inverter brand

1. Create `backend/app/drivers/<brand>.py` subclassing `InverterDriver`.
2. Fill `info` (id, name, vendor, connection type, models) and `config_schema()` —
   the setup wizard renders exactly those fields, so no UI changes are needed.
3. Implement `connect()`, `read_snapshot()` (map registers / API fields to the
   normalized `Snapshot`), and `close()`.
4. Register it in `drivers/registry.py`.
5. Add a test in `backend/tests/` — ideally against a recorded register dump so it
   runs without hardware.

## API

| method | path                          | purpose                              |
|--------|-------------------------------|--------------------------------------|
| GET    | `/api/drivers`                | brands + config schemas              |
| POST   | `/api/drivers/test`           | try a connection, return one snapshot|
| GET/POST | `/api/sites`                | list / create sites                  |
| DELETE | `/api/sites/{id}`             | remove a site                        |
| GET    | `/api/sites/{id}/latest`      | newest reading                       |
| GET    | `/api/sites/{id}/history`     | downsampled series (`hours`, `bucket`)|
| GET    | `/api/sites/{id}/summary`     | today's kWh + ratios (`date=`)       |
| WS     | `/ws/sites/{id}`              | live snapshots                       |

## Roadmap

- [ ] Drivers: Huawei SUN2000 (Modbus TCP), Growatt (cloud), SolarEdge (cloud), Fronius (local HTTP), Solis, GoodWe
- [ ] Record-and-replay fixtures for driver tests
- [ ] Monthly / yearly views, export to CSV
- [ ] Alerts (offline inverter, low SOC, no production during daylight)
- [ ] Tariff model (Meralco TOU / net metering) → ₱ savings
- [ ] EV charging integration (Tesla Fleet API) + "best time to charge" insights
- [ ] Installer multi-site cloud view with per-customer access
