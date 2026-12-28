"""Deye / Sunsynk / Sol-Ark hybrid inverters over Modbus TCP.

Works with the inverter's LAN port, a Solarman data-logger in TCP bridge mode,
or a Waveshare RS485-to-Ethernet adapter. Register map follows the widely
published Deye 'SG04LP3' / Sunsynk 5K-8K hybrid documentation; adjust in
REGISTERS if your model differs (most single-phase 5-8 kW units match).

Requires: pymodbus>=3.6
"""
from __future__ import annotations

from .base import ConfigField, DriverError, DriverInfo, InverterDriver, Snapshot

# holding registers (function code 03). Values are int16 unless noted.
REGISTERS = {
    "battery_soc": 184,       # %
    "battery_power": 190,     # W, signed, + = discharge
    "grid_power": 169,        # W, signed, + = import (total CT)
    "load_power": 178,        # W
    "pv1_power": 186,         # W
    "pv2_power": 187,         # W
    "pv_today": 108,          # 0.1 kWh
    "load_today": 84,         # 0.1 kWh
    "grid_import_today": 76,  # 0.1 kWh
    "grid_export_today": 77,  # 0.1 kWh
    "inverter_temp": 90,      # 0.1 °C (offset -1000)
}


def _s16(v: int) -> int:
    return v - 0x10000 if v >= 0x8000 else v


class DeyeSunsynkDriver(InverterDriver):
    info = DriverInfo(
        id="deye_sunsynk",
        name="Deye / Sunsynk hybrid (Modbus TCP)",
        vendor="Deye",
        connection="modbus_tcp",
        models=["SUN-5K-SG03LP1", "SUN-8K-SG01LP1", "SUN-12K-SG04LP3", "Sunsynk 5K/8K", "Sol-Ark 12K"],
        notes="Connect via LAN port, Solarman logger (port 8899) or RS485-to-TCP adapter (port 502).",
    )

    @classmethod
    def config_schema(cls) -> list[ConfigField]:
        return [
            ConfigField("host", "Inverter / logger IP address", "ip", help="e.g. 192.168.1.50"),
            ConfigField("port", "Modbus TCP port", "number", default=502),
            ConfigField("unit_id", "Modbus unit / slave ID", "number", default=1),
            ConfigField(
                "logger_serial",
                "Solarman logger serial (only if using a Solarman dongle)",
                "text",
                required=False,
                help="10-digit number printed on the WiFi dongle. Leave blank for direct Modbus TCP.",
            ),
        ]

    def __init__(self, config):
        super().__init__(config)
        self._client = None

    async def connect(self) -> None:
        try:
            from pymodbus.client import AsyncModbusTcpClient
        except ImportError as e:  # pragma: no cover
            raise DriverError("pymodbus is not installed") from e
        self._client = AsyncModbusTcpClient(
            self.config["host"], port=int(self.config.get("port") or 502), timeout=5
        )
        ok = await self._client.connect()
        if not ok:
            raise DriverError(f"Could not connect to {self.config['host']}:{self.config.get('port', 502)}")

    async def close(self) -> None:
        if self._client:
            self._client.close()
            self._client = None

    async def _read(self, addr: int, count: int = 1) -> list[int]:
        unit = int(self.config.get("unit_id") or 1)
        rr = await self._client.read_holding_registers(addr, count=count, slave=unit)
        if rr.isError():
            raise DriverError(f"Modbus read failed at {addr}: {rr}")
        return rr.registers

    async def read_snapshot(self) -> Snapshot:
        if not self._client:
            await self.connect()
        r = REGISTERS
        # Read the contiguous block 169..190 in one go, plus the energy block.
        live = await self._read(169, 22)
        at = lambda a: live[a - 169]  # noqa: E731
        energy_lo = await self._read(76, 2)
        load_today = (await self._read(r["load_today"], 1))[0]
        pv_today = (await self._read(r["pv_today"], 1))[0]
        temp = (await self._read(r["inverter_temp"], 1))[0]

        pv = at(r["pv1_power"]) + at(r["pv2_power"])
        return Snapshot(
            ts=self.now(),
            pv_power_w=pv,
            load_power_w=at(r["load_power"]),
            battery_power_w=_s16(at(r["battery_power"])),
            battery_soc_pct=at(r["battery_soc"]),
            grid_power_w=_s16(at(r["grid_power"])),
            energy_pv_today_kwh=pv_today / 10,
            energy_load_today_kwh=load_today / 10,
            energy_import_today_kwh=energy_lo[0] / 10,
            energy_export_today_kwh=energy_lo[1] / 10,
            extra={"inverter_temp_c": (temp - 1000) / 10},
        )
