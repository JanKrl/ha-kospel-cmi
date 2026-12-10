"""Temporary compatibility aliases for kospel_cmi.kospel.cmi and modbus.

Prefer ``CmiClient`` / ``CmiClientProtocol`` and ``ModbusClient`` /
``ModbusClientProtocol`` directly.
"""

from .cmi import CmiClient, CmiClientProtocol
from .modbus import ModbusClient, ModbusClientProtocol

CmiBackend = CmiClientProtocol
HttpCmiBackend = CmiClient
ModbusBackend = ModbusClientProtocol
HttpModbusBackend = ModbusClient

__all__ = [
    "CmiBackend",
    "HttpCmiBackend",
    "HttpModbusBackend",
    "ModbusBackend",
]
