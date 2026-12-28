"""Inverter driver interface.

Every supported inverter brand implements InverterDriver. The rest of the app
(poller, API, UI) only ever sees the normalized Snapshot and the ConfigField
schema, so adding a brand never touches the UI.

Sign conventions (W):
  pv_power_w       >= 0  solar production
  load_power_w     >= 0  house consumption
  battery_power_w  > 0 discharging, < 0 charging
  grid_power_w     > 0 importing from grid, < 0 exporting to grid
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Literal, Optional


@dataclass
class Snapshot:
    ts: datetime
    pv_power_w: float
    load_power_w: float
    battery_power_w: float
    battery_soc_pct: float
    grid_power_w: float
    energy_pv_today_kwh: float = 0.0
    energy_load_today_kwh: float = 0.0
    energy_import_today_kwh: float = 0.0
    energy_export_today_kwh: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)  # brand-specific, shown raw

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["ts"] = self.ts.isoformat()
        return d


@dataclass
class ConfigField:
    """Describes one field the setup wizard must render for this driver."""

    key: str
    label: str
    type: Literal["text", "password", "number", "select", "ip"] = "text"
    required: bool = True
    default: Any = None
    help: Optional[str] = None
    options: Optional[list[dict[str, str]]] = None  # for type == "select"


@dataclass
class DriverInfo:
    id: str
    name: str
    vendor: str
    connection: Literal["modbus_tcp", "modbus_rtu", "cloud", "local_http", "mock"]
    models: list[str]
    has_battery: bool = True
    has_grid_meter: bool = True
    notes: Optional[str] = None


class DriverError(Exception):
    pass


class InverterDriver(ABC):
    """Base class. Subclasses are constructed with the config dict the wizard saved."""

    info: DriverInfo

    def __init__(self, config: dict[str, Any]):
        self.config = config

    @classmethod
    @abstractmethod
    def config_schema(cls) -> list[ConfigField]:
        """Fields the setup wizard needs for this brand."""

    @abstractmethod
    async def connect(self) -> None:
        """Open connection / authenticate. Raise DriverError on failure."""

    @abstractmethod
    async def read_snapshot(self) -> Snapshot:
        """Read one normalized snapshot."""

    async def close(self) -> None:  # optional
        return None

    async def test_connection(self) -> dict[str, Any]:
        """Used by the wizard's 'Test' button."""
        await self.connect()
        try:
            snap = await self.read_snapshot()
            return {"ok": True, "snapshot": snap.to_dict()}
        finally:
            await self.close()

    @staticmethod
    def now() -> datetime:
        return datetime.now(timezone.utc)
