"""LAN sweep for inverters / data loggers.

Tries a TCP connect to every host on the local /24 on the ports inverter
dongles listen on. For LuxPower dongles it also waits briefly for the
heartbeat frame, which carries the dongle (datalog) serial.
"""
from __future__ import annotations

import asyncio
import ipaddress
import os
import socket
from typing import Any, Optional

from .drivers.luxpower import TCP_HEARTBEAT, parse_frame, read_exact_frame

PORT_HINTS = {
    8000: {"driver_id": "luxpower", "label": "LuxPower dongle"},
    502: {"driver_id": "deye_sunsynk", "label": "Modbus TCP (Deye/Sunsynk, Huawei, Solis, …)"},
    8899: {"driver_id": "deye_sunsynk", "label": "Solarman logger (Deye/Sunsynk, Sofar, …)"},
}


def local_subnet() -> Optional[str]:
    """CIDR of the LAN this server sits on. Override with LAN_SUBNET (e.g. in Docker)."""
    if os.environ.get("LAN_SUBNET"):
        return os.environ["LAN_SUBNET"]
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))  # no packets sent; just picks the outbound interface
        ip = s.getsockname()[0]
        s.close()
    except OSError:
        return None
    return str(ipaddress.ip_network(f"{ip}/24", strict=False))


async def _probe(ip: str, port: int, timeout: float) -> Optional[dict[str, Any]]:
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(ip, port), timeout)
    except (OSError, asyncio.TimeoutError):
        return None
    found: dict[str, Any] = {"host": ip, "port": port, **PORT_HINTS.get(port, {"driver_id": None, "label": f"port {port}"})}
    try:
        if found.get("driver_id") == "luxpower":
            try:
                frame = await asyncio.wait_for(read_exact_frame(reader), 2.5)
                p = parse_frame(frame)
                if p["tcp_func"] == TCP_HEARTBEAT:
                    found["datalog_serial"] = p["datalog"].decode(errors="replace")
            except Exception:  # noqa: BLE001 — port open but silent or encrypted dongle
                found["note"] = "port open but no heartbeat — may be an encrypted (3.x) dongle"
    finally:
        writer.close()
    return found


async def sweep(subnet: Optional[str] = None, ports: tuple[int, ...] = (8000, 502, 8899), timeout: float = 0.8) -> dict[str, Any]:
    cidr = subnet or local_subnet()
    if not cidr:
        return {"subnet": None, "devices": [], "error": "could not determine local subnet"}
    net = ipaddress.ip_network(cidr, strict=False)
    if net.num_addresses > 1024:
        return {"subnet": cidr, "devices": [], "error": "subnet too large; narrow it to a /24"}
    sem = asyncio.Semaphore(256)

    async def guarded(ip: str, port: int):
        async with sem:
            return await _probe(ip, port, timeout)

    results = await asyncio.gather(*(guarded(str(ip), port) for ip in net.hosts() for port in ports))
    devices = [r for r in results if r]
    devices.sort(key=lambda d: (tuple(int(x) for x in d["host"].split(".")), d["port"]))
    return {"subnet": cidr, "devices": devices}
