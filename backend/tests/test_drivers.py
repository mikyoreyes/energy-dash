import pytest
from app.drivers.registry import list_drivers, build_driver
from app.drivers.mock import MockDriver


def test_registry_exposes_schemas():
    drivers = list_drivers()
    ids = {d["id"] for d in drivers}
    assert {"mock", "deye_sunsynk"} <= ids
    for d in drivers:
        assert d["config_schema"], d["id"]


def test_missing_required_config_rejected():
    with pytest.raises(ValueError):
        build_driver("deye_sunsynk", {})


@pytest.mark.asyncio
async def test_mock_snapshot_balances():
    d = MockDriver({"pv_kw": 8.2, "battery_kwh": 5, "base_load_w": 600, "ev_charge_kw": 0})
    await d.connect()
    s = await d.read_snapshot()
    # Power balance: load = pv + battery_discharge + grid_import (within rounding)
    assert abs(s.load_power_w - (s.pv_power_w + s.battery_power_w + s.grid_power_w)) <= 3
    assert 0 <= s.battery_soc_pct <= 100
