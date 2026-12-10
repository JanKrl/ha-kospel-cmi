"""Kospel HTTP API clients and device discovery."""

from .cmi import CmiClient, CmiClientProtocol
from .discovery import (
    MODEL_NAMES,
    DeviceDetail,
    KospelDeviceInfo,
    discover_devices,
    probe_device,
)
from .modbus import ModbusClient, ModbusClientProtocol

__all__ = [
    "CmiClient",
    "CmiClientProtocol",
    "DeviceDetail",
    "KospelDeviceInfo",
    "MODEL_NAMES",
    "ModbusClient",
    "ModbusClientProtocol",
    "discover_devices",
    "probe_device",
]
