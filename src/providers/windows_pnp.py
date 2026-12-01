from __future__ import annotations

import ctypes
from ctypes import wintypes
import re

from src.models import PeripheralBattery, clean_device_name, infer_category
from src.providers.base import BatteryProvider

DIGCF_PRESENT = 0x00000002
DIGCF_ALLCLASSES = 0x00000004
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

DEVPROP_TYPE_BYTE = 0x00000003
DEVPROP_TYPE_BOOLEAN = 0x00000011
DEVPROP_TYPE_STRING = 0x00000012


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_str(cls, guid_str: str) -> "GUID":
        cleaned = guid_str.strip("{}")
        parts = cleaned.split("-")
        d1 = int(parts[0], 16)
        d2 = int(parts[1], 16)
        d3 = int(parts[2], 16)
        d4_bytes = bytes.fromhex(parts[3] + parts[4])
        return cls(d1, d2, d3, (ctypes.c_ubyte * 8)(*d4_bytes))


class SP_DEVINFO_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("ClassGuid", GUID),
        ("DevInst", wintypes.DWORD),
        ("Reserved", ctypes.c_size_t),
    ]


class DEVPROPKEY(ctypes.Structure):
    _fields_ = [
        ("fmtid", GUID),
        ("pid", wintypes.ULONG),
    ]


DEVPKEY_Device_BatteryLevel = DEVPROPKEY(
    GUID.from_str("{104EA319-6EE2-4701-BD47-8DDBF425BBE5}"), 2
)
DEVPKEY_Device_FriendlyName = DEVPROPKEY(
    GUID.from_str("{A45C254E-DF1C-4EFD-8020-67D146A850E0}"), 14
)
DEVPKEY_NAME = DEVPROPKEY(
    GUID.from_str("{B725F130-47EF-101A-A5F1-02608C9EEBAC}"), 10
)
DEVPKEY_Device_Class = DEVPROPKEY(
    GUID.from_str("{A45C254E-DF1C-4EFD-8020-67D146A850E0}"), 9
)

_setupapi = ctypes.WinDLL("setupapi", use_last_error=True)

_setupapi.SetupDiGetClassDevsW.argtypes = [
    ctypes.POINTER(GUID),
    wintypes.LPCWSTR,
    wintypes.HWND,
    wintypes.DWORD,
]
_setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p

_setupapi.SetupDiEnumDeviceInfo.argtypes = [
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(SP_DEVINFO_DATA),
]
_setupapi.SetupDiEnumDeviceInfo.restype = wintypes.BOOL

_setupapi.SetupDiGetDevicePropertyW.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(SP_DEVINFO_DATA),
    ctypes.POINTER(DEVPROPKEY),
    ctypes.POINTER(wintypes.ULONG),
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    wintypes.DWORD,
]
_setupapi.SetupDiGetDevicePropertyW.restype = wintypes.BOOL

_setupapi.SetupDiGetDeviceInstanceIdW.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(SP_DEVINFO_DATA),
    wintypes.LPWSTR,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
]
_setupapi.SetupDiGetDeviceInstanceIdW.restype = wintypes.BOOL

_setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
_setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL


def _read_prop_byte(hdev: ctypes.c_void_p, dev_info: SP_DEVINFO_DATA, key: DEVPROPKEY) -> int | None:
    prop_type = wintypes.ULONG()
    val = ctypes.c_ubyte()
    req_size = wintypes.DWORD()
    ok = _setupapi.SetupDiGetDevicePropertyW(
        hdev,
        ctypes.byref(dev_info),
        ctypes.byref(key),
        ctypes.byref(prop_type),
        ctypes.byref(val),
        ctypes.sizeof(val),
        ctypes.byref(req_size),
        0,
    )
    if ok and prop_type.value == DEVPROP_TYPE_BYTE:
        return int(val.value)
    return None


def _read_prop_str(hdev: ctypes.c_void_p, dev_info: SP_DEVINFO_DATA, key: DEVPROPKEY) -> str | None:
    prop_type = wintypes.ULONG()
    buf = ctypes.create_unicode_buffer(512)
    req_size = wintypes.DWORD()
    ok = _setupapi.SetupDiGetDevicePropertyW(
        hdev,
        ctypes.byref(dev_info),
        ctypes.byref(key),
        ctypes.byref(prop_type),
        buf,
        ctypes.sizeof(buf),
        ctypes.byref(req_size),
        0,
    )
    if ok and prop_type.value == DEVPROP_TYPE_STRING:
        return buf.value.strip()
    return None


def _read_instance_id(hdev: ctypes.c_void_p, dev_info: SP_DEVINFO_DATA) -> str:
    buf = ctypes.create_unicode_buffer(512)
    req_size = wintypes.DWORD()
    if _setupapi.SetupDiGetDeviceInstanceIdW(hdev, ctypes.byref(dev_info), buf, len(buf), ctypes.byref(req_size)):
        return buf.value
    return ""


class WindowsPnpBatteryProvider(BatteryProvider):
    """Reads DEVPKEY_Device_BatteryLevel via Windows SetupAPI (Bluetooth/BLE/PnP)."""

    name = "Windows PnP"

    def get_devices(self) -> list[PeripheralBattery]:
        hdev = _setupapi.SetupDiGetClassDevsW(
            None, None, None, DIGCF_PRESENT | DIGCF_ALLCLASSES
        )
        if not hdev or hdev == INVALID_HANDLE_VALUE:
            return []

        devices: list[PeripheralBattery] = []
        seen_keys: set[str] = set()
        try:
            idx = 0
            while True:
                dev_info = SP_DEVINFO_DATA()
                dev_info.cbSize = ctypes.sizeof(SP_DEVINFO_DATA)
                if not _setupapi.SetupDiEnumDeviceInfo(hdev, idx, ctypes.byref(dev_info)):
                    break
                idx += 1

                battery = _read_prop_byte(hdev, dev_info, DEVPKEY_Device_BatteryLevel)
                if battery is None or battery > 100:
                    continue

                raw_name = (
                    _read_prop_str(hdev, dev_info, DEVPKEY_Device_FriendlyName)
                    or _read_prop_str(hdev, dev_info, DEVPKEY_NAME)
                )
                if not raw_name:
                    continue

                dev_class = _read_prop_str(hdev, dev_info, DEVPKEY_Device_Class) or ""
                if dev_class.lower() == "battery":
                    # Skip internal laptop/UPS ACPI battery entries
                    continue

                instance_id = _read_instance_id(hdev, dev_info)
                clean_name = clean_device_name(raw_name)

                # Deduplicate multiple Bluetooth profiles for the same physical device
                mac_match = re.search(r"DEV_([0-9A-F]{12})", instance_id, re.IGNORECASE)
                dedup_key = mac_match.group(1).upper() if mac_match else clean_name.lower()
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)

                source = "Bluetooth" if "BTH" in instance_id.upper() else (dev_class or "Windows PnP")
                devices.append(
                    PeripheralBattery(
                        id=f"pnp:{instance_id or clean_name}",
                        name=clean_name,
                        battery_percent=battery,
                        category=infer_category(clean_name, dev_class),
                        source=source,
                    )
                )
        finally:
            _setupapi.SetupDiDestroyDeviceInfoList(hdev)

        return devices
