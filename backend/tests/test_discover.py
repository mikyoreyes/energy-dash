"""Loopback-only test: a fake LuxPower dongle on 127.0.0.1 is found and its serial captured."""
import asyncio
import pytest
from app.discover import sweep
from tests.test_luxpower import make_heartbeat, DATALOG


async def dongle(reader, writer):
    writer.write(make_heartbeat())
    await writer.drain()
    await asyncio.sleep(0.2)
    writer.close()


@pytest.mark.asyncio
async def test_sweep_finds_fake_dongle(monkeypatch):
    server = await asyncio.start_server(dongle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    import app.discover as d
    monkeypatch.setitem(d.PORT_HINTS, port, {"driver_id": "luxpower", "label": "test"})
    try:
        r = await sweep("127.0.0.1/32", ports=(port,), timeout=0.5)
    finally:
        server.close()
    assert r["devices"] and r["devices"][0]["host"] == "127.0.0.1"
    assert r["devices"][0]["datalog_serial"] == DATALOG.decode()
