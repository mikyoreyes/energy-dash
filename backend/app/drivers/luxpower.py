"""LuxPower (LXP) hybrid inverters via the WiFi/LAN dongle's local TCP service.

The dongle listens on TCP port 8000 and wraps Modbus-like register reads in its
own frame format. No cloud account needed. Protocol per the community
reference implementation (celsworth/lxp-bridge).

Frame (client -> dongle), all little-endian:
  A1 1A | protocol u16 | (frame_len-6) u16 | 01 | tcp_func | datalog serial[10] | data
  data = data_len u16 | addr 00 | dev_func | inverter serial[10] | register u16 | count u16 | crc16(modbus) over data[2:]

Input register block 0..39 (one u16 each):
   5  soc (low byte) / soh (high byte)        7-9  pv1..pv3 power W
  10  charge W      11 discharge W            16  inverter AC out W   17  AC rectify in W
  24  EPS W         26 to-grid W              27  from-grid W
  28-30 pv1..3 kWh today x10   31 inv kWh  32 rec kWh  33 chg kWh  34 dischg kWh
  35 eps kWh  36 to-grid kWh  37 from-grid kWh

Known limitation: dongles on firmware 3.x / "E-WiFi ENC" refuse port 8000.
Those need RS485 (Modbus RTU/TCP adapter) instead.
"""
from __future__ import annotations

from typing import Optional

import asyncio
import struct

from .base import ConfigField, DriverError, DriverInfo, InverterDriver, Snapshot

HEADER = b"\xa1\x1a"
TCP_HEARTBEAT = 193
TCP_TRANSLATED = 194
DEV_READ_INPUT = 4


def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def build_read_input(datalog: bytes, inverter: bytes, register: int, count: int) -> bytes:
    data = bytearray(16)
    data[3] = DEV_READ_INPUT
    data[4:14] = inverter
    data[14:16] = struct.pack("<H", register)
    data += struct.pack("<H", count)
    struct.pack_into("<H", data, 0, len(data))
    data += struct.pack("<H", crc16_modbus(bytes(data[2:])))
    frame = bytearray(18)
    frame[0:2] = HEADER
    struct.pack_into("<H", frame, 2, 1)  # protocol 1
    struct.pack_into("<H", frame, 4, 18 + len(data) - 6)
    frame[6] = 1
    frame[7] = TCP_TRANSLATED
    frame[8:18] = datalog
    return bytes(frame) + bytes(data)


def parse_frame(frame: bytes) -> dict:
    """Parse one dongle frame. Returns {'tcp_func', 'protocol', 'datalog', ...}."""
    if len(frame) < 19 or frame[0:2] != HEADER:
        raise DriverError("bad frame header")
    protocol = struct.unpack_from("<H", frame, 2)[0]
    tcp_func = frame[7]
    out = {"tcp_func": tcp_func, "protocol": protocol, "datalog": frame[8:18]}
    if tcp_func != TCP_TRANSLATED:
        return out
    data = frame[20:-2]
    if struct.unpack_from("<H", frame[-2:])[0] != crc16_modbus(data):
        raise DriverError("checksum mismatch")
    out["device_function"] = data[1]
    out["inverter"] = data[2:12]
    out["register"] = struct.unpack_from("<H", data, 12)[0]
    if protocol == 1:
        values = data[14:]
    else:
        n = data[14]
        values = data[15 : 15 + n]
    out["values"] = [struct.unpack_from("<H", values, i)[0] for i in range(0, len(values) - 1, 2)]
    return out


async def read_exact_frame(reader: asyncio.StreamReader) -> bytes:
    head = await reader.readexactly(6)
    if head[0:2] != HEADER:
        raise DriverError(f"unexpected bytes from dongle: {head.hex()}")
    rest_len = struct.unpack_from("<H", head, 4)[0]
    return head + await reader.readexactly(rest_len)


class LuxPowerDriver(InverterDriver):
    info = DriverInfo(
        id="luxpower",
        name="LuxPower hybrid (WiFi / LAN dongle)",
        vendor="LuxPower",
        connection="local_http",
        models=["LXP-LB-US 12K", "LXP-SNA 12K", "LXP 3600/5000 ACS", "SNA 6K", "Hybrid 8-12K", "Luxpower rebrands (e.g. EG4 18kPV)"],
        notes="Local, no cloud. Needs the dongle serial (BA…/DG… on the dongle label) and inverter serial. "
        "Dongle firmware 3.x (encrypted) blocks local access — use an RS485 adapter instead.",
    )

    @classmethod
    def config_schema(cls) -> list[ConfigField]:
        return [
            ConfigField("host", "Dongle IP address", "ip", help="Find it in your router's device list"),
            ConfigField("port", "Port", "number", default=8000),
            ConfigField("datalog_serial", "Dongle serial (10 characters)", "text", help="Printed on the WiFi dongle, starts with BA or DG"),
            ConfigField("inverter_serial", "Inverter serial (10 characters)", "text", help="On the inverter label and in the LuxPower app"),
        ]

    def __init__(self, config):
        super().__init__(config)
        self._reader: Optional[asyncio.StreamReader] = None
        self._writer: Optional[asyncio.StreamWriter] = None

    def _serial(self, key: str) -> bytes:
        s = str(self.config.get(key) or "").strip().encode()
        if len(s) != 10:
            raise DriverError(f"{key} must be exactly 10 characters")
        return s

    async def connect(self) -> None:
        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self.config["host"], int(self.config.get("port") or 8000)), timeout=8
            )
        except (OSError, asyncio.TimeoutError) as e:
            raise DriverError(f"Could not reach dongle at {self.config['host']}:{self.config.get('port', 8000)} — {e}") from e

    async def close(self) -> None:
        if self._writer:
            self._writer.close()
            try:
                await self._writer.wait_closed()
            except Exception:  # noqa: BLE001
                pass
        self._reader = self._writer = None

    async def _read_inputs(self, register: int, count: int) -> list[int]:
        if not self._writer or not self._reader:
            await self.connect()
        assert self._writer and self._reader
        self._writer.write(build_read_input(self._serial("datalog_serial"), self._serial("inverter_serial"), register, count))
        await self._writer.drain()
        # The dongle interleaves heartbeats; skip until we get our data.
        for _ in range(6):
            try:
                frame = await asyncio.wait_for(read_exact_frame(self._reader), timeout=8)
            except asyncio.IncompleteReadError as e:
                raise DriverError("dongle closed the connection — firmware 3.x dongles block local access") from e
            except asyncio.TimeoutError as e:
                raise DriverError("no reply from dongle (check serials and that port 8000 is open)") from e
            p = parse_frame(frame)
            if p["tcp_func"] == TCP_HEARTBEAT:
                self._writer.write(frame)  # echo heartbeat back, as the cloud would
                await self._writer.drain()
                continue
            if p.get("device_function") == DEV_READ_INPUT and p.get("register") == register:
                return p["values"]
        raise DriverError("unexpected replies from dongle")

    async def read_snapshot(self) -> Snapshot:
        r = await self._read_inputs(0, 40)
        if len(r) < 40:
            raise DriverError(f"short register block ({len(r)} of 40)")
        soc = r[5] & 0xFF
        pv = r[7] + r[8] + r[9]
        charge, discharge = r[10], r[11]
        p_inv, p_rec = r[16], r[17]
        p_eps = r[24]
        to_grid, from_grid = r[26], r[27]
        load = p_inv - p_rec + from_grid - to_grid + p_eps
        return Snapshot(
            ts=self.now(),
            pv_power_w=pv,
            load_power_w=max(load, 0),
            battery_power_w=discharge - charge,
            battery_soc_pct=soc,
            grid_power_w=from_grid - to_grid,
            energy_pv_today_kwh=(r[28] + r[29] + r[30]) / 10,
            energy_load_today_kwh=max((r[31] - r[32] + r[37] - r[36] + r[35]) / 10, 0),
            energy_import_today_kwh=r[37] / 10,
            energy_export_today_kwh=r[36] / 10,
            extra={
                "status": r[0],
                "soh_pct": r[5] >> 8,
                "battery_v": r[4] / 10,
                "grid_v": r[12] / 10,
                "grid_hz": r[15] / 100,
                "battery_charge_today_kwh": r[33] / 10,
                "battery_discharge_today_kwh": r[34] / 10,
            },
        )
