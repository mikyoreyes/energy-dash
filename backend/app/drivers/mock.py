"""Mock driver: simulates a hybrid inverter with battery so the whole app can be
built and demoed without hardware. Produces a realistic Philippine solar day
(sunrise ~06:00, peak ~12:00, sunset ~18:00) and a household load curve with
an optional evening EV charging block."""
from __future__ import annotations

from typing import Optional

import math
import random
from datetime import datetime
from zoneinfo import ZoneInfo

from .base import ConfigField, DriverInfo, InverterDriver, Snapshot


class MockDriver(InverterDriver):
    info = DriverInfo(
        id="mock",
        name="Simulator (no hardware)",
        vendor="Demo",
        connection="mock",
        models=["Virtual hybrid 8 kW"],
        notes="Generates realistic data. Use this to explore the app before wiring a real inverter.",
    )

    @classmethod
    def config_schema(cls) -> list[ConfigField]:
        return [
            ConfigField("pv_kw", "PV array size (kWp)", "number", default=8.2),
            ConfigField("battery_kwh", "Battery capacity (kWh)", "number", default=5),
            ConfigField("base_load_w", "Typical base load (W)", "number", default=600),
            ConfigField(
                "ev_charge_kw", "EV charger (kW, 0 = none)", "number", required=False, default=7
            ),
            ConfigField("timezone", "Site timezone", "text", default="Asia/Manila"),
        ]

    def __init__(self, config):
        super().__init__(config)
        self.soc = 55.0
        self.e_pv = self.e_load = self.e_imp = self.e_exp = 0.0
        self._last: Optional[datetime] = None
        self._day: Optional[int] = None

    async def connect(self) -> None:
        return None

    def _local_now(self) -> datetime:
        tz = ZoneInfo(self.config.get("timezone") or "Asia/Manila")
        return datetime.now(tz)

    async def read_snapshot(self) -> Snapshot:
        now = self._local_now()
        h = now.hour + now.minute / 60 + now.second / 3600
        pv_kw = float(self.config.get("pv_kw") or 8.2)
        batt_kwh = float(self.config.get("battery_kwh") or 5)
        base = float(self.config.get("base_load_w") or 600)
        ev_kw = float(self.config.get("ev_charge_kw") or 0)

        # Solar: half-sine between 06:00 and 18:00, with cloud noise
        if 6 <= h <= 18:
            pv = pv_kw * 1000 * math.sin(math.pi * (h - 6) / 12) ** 1.3
            pv *= 0.85 + 0.15 * math.sin(h * 7.3) + random.uniform(-0.05, 0.05)
        else:
            pv = 0.0
        pv = max(pv, 0.0)

        # Load: base + morning/evening bumps + aircon in afternoon + EV at 20:00-23:00
        load = base
        load += 900 * math.exp(-((h - 7.0) ** 2) / 0.8)      # breakfast
        load += 1800 * math.exp(-((h - 19.5) ** 2) / 2.0)    # dinner / evening
        load += 1200 * math.exp(-((h - 14.0) ** 2) / 6.0)    # aircon
        if ev_kw and 20 <= h < 23:
            load += ev_kw * 1000
        load *= 1 + random.uniform(-0.04, 0.04)

        # Battery logic: surplus charges battery (<= 0.5C), deficit discharges
        surplus = pv - load
        max_batt_w = batt_kwh * 1000 * 0.5
        if surplus > 0 and self.soc < 100:
            batt = -min(surplus, max_batt_w)  # charging
        elif surplus < 0 and self.soc > 10:
            batt = min(-surplus, max_batt_w)  # discharging
        else:
            batt = 0.0
        grid = load - pv - batt  # >0 import, <0 export

        # Integrate energy
        if self._day != now.date().toordinal():
            self._day = now.date().toordinal()
            self.e_pv = self.e_load = self.e_imp = self.e_exp = 0.0
        if self._last is not None:
            dt_h = (now - self._last).total_seconds() / 3600
            self.e_pv += pv * dt_h / 1000
            self.e_load += load * dt_h / 1000
            self.e_imp += max(grid, 0) * dt_h / 1000
            self.e_exp += max(-grid, 0) * dt_h / 1000
            self.soc = min(100, max(0, self.soc - batt * dt_h / (batt_kwh * 1000) * 100))
        self._last = now

        return Snapshot(
            ts=self.now(),
            pv_power_w=round(pv),
            load_power_w=round(load),
            battery_power_w=round(batt),
            battery_soc_pct=round(self.soc, 1),
            grid_power_w=round(grid),
            energy_pv_today_kwh=round(self.e_pv, 3),
            energy_load_today_kwh=round(self.e_load, 3),
            energy_import_today_kwh=round(self.e_imp, 3),
            energy_export_today_kwh=round(self.e_exp, 3),
            extra={"inverter_temp_c": round(38 + pv / 800 + random.uniform(-1, 1), 1)},
        )
