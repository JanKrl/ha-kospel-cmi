"""Kospel electric heater HTTP API client (C.MI and ModBus-over-HTTP)."""

from .controller.base import KospelController, WaterHeaterController
from .controller.device import EkcoM3
from .controller.ppe4 import Ppe4
from .exceptions import (
    IncompleteRegisterRefreshError,
    KospelConnectionError,
    KospelError,
    KospelWriteError,
    RegisterMissingError,
    RegisterReadError,
    RegisterValueInvalidError,
)
from .kospel.backend import HttpCmiBackend, HttpModbusBackend
from .kospel.cmi import CmiClient, CmiClientProtocol
from .kospel.discovery import (
    MODEL_ID_PPE4,
    MODEL_NAMES,
    DeviceDetail,
    KospelDeviceInfo,
    discover_devices,
    probe_cmi_device,
    probe_device,
    probe_modbus_device,
)
from .kospel.modbus import ModbusClient, ModbusClientProtocol

__all__ = [
    "CmiClient",
    "CmiClientProtocol",
    "DeviceDetail",
    "EkcoM3",
    "HttpCmiBackend",
    "HttpModbusBackend",
    "IncompleteRegisterRefreshError",
    "KospelConnectionError",
    "KospelController",
    "KospelDeviceInfo",
    "KospelError",
    "KospelWriteError",
    "MODEL_ID_PPE4",
    "MODEL_NAMES",
    "ModbusClient",
    "ModbusClientProtocol",
    "Ppe4",
    "RegisterMissingError",
    "RegisterReadError",
    "RegisterValueInvalidError",
    "WaterHeaterController",
    "discover_devices",
    "probe_cmi_device",
    "probe_device",
    "probe_modbus_device",
]
