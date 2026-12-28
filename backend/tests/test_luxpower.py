"""Protocol test with a fake dongle: no hardware needed."""
import asyncio
import struct

import pytest

from app.drivers.luxpower import (
    DEV_READ_INPUT, HEADER, TCP_HEARTBEAT, TCP_TRANSLATED, LuxPowerDriver, build_read_input, crc16_modbus, parse_frame,
)

DATALOG = b"BA12345678"
INVERTER = b"5173012345"


def make_reply(register: int, values: list[int]) -> bytes:
    """Build a protocol-2 ReadInput reply the way the dongle does."""
    data = bytearray([0, 0, 1, DEV_READ_INPUT]) + INVERTER + struct.pack("<H", register)
    vals = b"".join(struct.pack("<H", v) for v in values)
    data += bytes([len(vals)]) + vals
    struct.pack_into("<H", data, 0, len(data))
    data += struct.pack("<H", crc16_modbus(bytes(data[2:])))
    frame = bytearray(18)
    frame[0:2] = HEADER
    struct.pack_into("<H", frame, 2, 2)
    struct.pack_into("<H", frame, 4, 18 + len(data) - 6)
    frame[6] = 1
    frame[7] = TCP_TRANSLATED
    frame[8:18] = DATALOG
    return bytes(frame) + bytes(data)


def make_heartbeat() -> bytes:
    frame = bytearray(19)
    frame[0:2] = HEADER
    struct.pack_into("<H", frame, 2, 2)
    struct.pack_into("<H", frame, 4, 13)
    frame[6] = 1
    frame[7] = TCP_HEARTBEAT
    frame[8:18] = DATALOG
    return bytes(frame)


# Realistic midday block: 4.2 kW PV, charging 1.5 kW, exporting 1.8 kW, SOC 72 / SOH 100
REGS = [0] * 40
REGS[4] = 532          # 53.2 V battery
REGS[5] = 72 | (100 << 8)
REGS[7], REGS[8] = 2100, 2100
REGS[10], REGS[11] = 1500, 0
REGS[12], REGS[15] = 2305, 5998
REGS[16], REGS[17] = 2700, 0   # inverter AC out 2.7 kW
REGS[26], REGS[27] = 1800, 0   # to grid 1.8 kW
REGS[28], REGS[29] = 123, 118  # 12.3 + 11.8 kWh today
REGS[31], REGS[36], REGS[37] = 140, 90, 12


def test_request_frame_roundtrip():
    req = build_read_input(DATALOG, INVERTER, 0, 40)
    p = parse_frame(req)
    assert p["tcp_func"] == TCP_TRANSLATED and p["datalog"] == DATALOG
    assert p["device_function"] == DEV_READ_INPUT and p["register"] == 0 and p["values"] == [40]


def test_reply_parse_and_checksum():
    p = parse_frame(make_reply(0, REGS))
    assert p["values"] == REGS
    bad = bytearray(make_reply(0, REGS)); bad[30] ^= 0xFF
    with pytest.raises(Exception):
        parse_frame(bytes(bad))


async def fake_dongle(reader, writer):
    writer.write(make_heartbeat())  # dongle chatters first
    head = await reader.readexactly(6)
    await reader.readexactly(struct.unpack_from("<H", head, 4)[0])  # consume the request
    writer.write(make_reply(0, REGS))
    await writer.drain()
    await asyncio.sleep(0.1)
    writer.close()


@pytest.mark.asyncio
async def test_snapshot_from_fake_dongle():
    server = await asyncio.start_server(fake_dongle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    drv = LuxPowerDriver({"host": "127.0.0.1", "port": port, "datalog_serial": DATALOG.decode(), "inverter_serial": INVERTER.decode()})
    try:
        await drv.connect()
        s = await drv.read_snapshot()
    finally:
        await drv.close()
        server.close()
    assert s.pv_power_w == 4200
    assert s.battery_soc_pct == 72 and s.extra["soh_pct"] == 100
    assert s.battery_power_w == -1500          # charging
    assert s.grid_power_w == -1800             # exporting
    assert s.load_power_w == 2700 - 1800       # 900 W house load
    assert s.energy_pv_today_kwh == pytest.approx(24.1)
    assert s.energy_export_today_kwh == 9.0 and s.energy_import_today_kwh == 1.2
    # power balance holds
    assert abs(s.load_power_w - (s.pv_power_w + s.battery_power_w + s.grid_power_w)) <= 1
