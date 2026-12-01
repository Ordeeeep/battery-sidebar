from __future__ import annotations

import ctypes
from ctypes import wintypes

from src.models import DeviceCategory, PeripheralBattery
from src.providers.base import BatteryProvider

BATTERY_DEVTYPE_GAMEPAD = 0x00

BATTERY_TYPE_DISCONNECTED = 0x00
BATTERY_TYPE_WIRED = 0x01
BATTERY_TYPE_ALKALINE = 0x02
BATTERY_TYPE_NIMH = 0x03

BATTERY_LEVEL_EMPTY = 0x00
BATTERY_LEVEL_LOW = 0x01
BATTERY_LEVEL_MEDIUM = 0x02
BATTERY_LEVEL_FULL = 0x03

_LEVEL_MAP = {
    BATTERY_LEVEL_EMPTY: 5,
    BATTERY_LEVEL_LOW: 25,
    BATTERY_LEVEL_MEDIUM: 65,
    BATTERY_LEVEL_FULL: 100,
}


class XINPUT_BATTERY_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BatteryType", ctypes.c_ubyte),
        ("BatteryLevel", ctypes.c_ubyte),
    ]


def _load_xinput():
    for dll_name in ("xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll"):
        try:
            lib = ctypes.WinDLL(dll_name)
            if hasattr(lib, "XInputGetBatteryInformation"):
                lib.XInputGetBatteryInformation.argtypes = [
                    wintypes.DWORD,
                    ctypes.c_ubyte,
                    ctypes.POINTER(XINPUT_BATTERY_INFORMATION),
                ]
                lib.XInputGetBatteryInformation.restype = wintypes.DWORD
                return lib
        except OSError:
            continue
    return None


_xinput = _load_xinput()


class XInputBatteryProvider(BatteryProvider):
    """Reads battery info for Xbox controllers via XInput."""

    name = "XInput"

    def get_devices(self) -> list[PeripheralBattery]:
        if _xinput is None:
            return []

        devices: list[PeripheralBattery] = []
        for idx in range(4):
            info = XINPUT_BATTERY_INFORMATION()
            res = _xinput.XInputGetBatteryInformation(
                idx, BATTERY_DEVTYPE_GAMEPAD, ctypes.byref(info)
            )
            if res != 0:  # ERROR_SUCCESS == 0
                continue
            if info.BatteryType == BATTERY_TYPE_DISCONNECTED:
                continue

            if info.BatteryType == BATTERY_TYPE_WIRED:
                percent = 100
                charging = True
                status = "Conectado via cabo"
            else:
                percent = _LEVEL_MAP.get(info.BatteryLevel, 50)
                charging = False
                status = None

            label = "Xbox Wireless Controller" if idx == 0 else f"Xbox Controller #{idx + 1}"
            devices.append(
                PeripheralBattery(
                    id=f"xinput:{idx}",
                    name=label,
                    battery_percent=percent,
                    category=DeviceCategory.GAMEPAD,
                    source="XInput",
                    charging=charging,
                    status_text=status,
                )
            )
        return devices
