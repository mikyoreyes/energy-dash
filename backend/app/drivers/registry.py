"""Brand → driver registry. To add a brand: write a driver module and list it here."""
from __future__ import annotations

from dataclasses import asdict
from typing import Any

from .base import InverterDriver
from .deye_sunsynk import DeyeSunsynkDriver
from .luxpower import LuxPowerDriver
from .mock import MockDriver

DRIVERS: dict[str, type[InverterDriver]] = {
    MockDriver.info.id: MockDriver,
    DeyeSunsynkDriver.info.id: DeyeSunsynkDriver,
    LuxPowerDriver.info.id: LuxPowerDriver,
    # Coming next: huawei (Modbus TCP), growatt (cloud), solaredge (cloud), fronius (local HTTP)
}


def list_drivers() -> list[dict[str, Any]]:
    return [
        {**asdict(d.info), "config_schema": [asdict(f) for f in d.config_schema()]}
        for d in DRIVERS.values()
    ]


def get_driver_class(driver_id: str) -> type[InverterDriver]:
    try:
        return DRIVERS[driver_id]
    except KeyError:
        raise KeyError(f"Unknown driver '{driver_id}'. Known: {', '.join(DRIVERS)}")


def build_driver(driver_id: str, config: dict[str, Any]) -> InverterDriver:
    cls = get_driver_class(driver_id)
    merged = dict(config)
    for f in cls.config_schema():
        if merged.get(f.key) in (None, "") and f.default is not None:
            merged[f.key] = f.default
    missing = [f.key for f in cls.config_schema() if f.required and merged.get(f.key) in (None, "")]
    if missing:
        raise ValueError(f"Missing required config: {', '.join(missing)}")
    return cls(merged)
