from __future__ import annotations

import logging
from typing import Any

import hid

from src.models import DeviceCategory, PeripheralBattery, infer_category
from src.providers.base import BatteryProvider

logger = logging.getLogger(__name__)

SONY_VID = 0x054C
DUALSENSE_PIDS = {0x0CE6: "DualSense Wireless Controller", 0x0DF2: "DualSense Edge"}
DUALSHOCK4_PIDS = {0x05C4: "DualShock 4", 0x09CC: "DualShock 4 (v2)"}

LOGITECH_VID = 0x046D
HIDPP_USAGE_PAGE = 0xFF00
HIDPP_SHORT_LEN = 7
HIDPP_LONG_LEN = 20
HIDPP_SW_ID = 0x0A  # arbitrary software ID (1..15)


class HidBatteryProvider(BatteryProvider):
    """Reads battery levels via HID (DualSense, DualShock 4, Logitech HID++ 2.0)."""

    name = "HID"

    def get_devices(self) -> list[PeripheralBattery]:
        devices: list[PeripheralBattery] = []
        try:
            all_hid = hid.enumerate()
        except Exception as exc:
            logger.debug("hid.enumerate failed: %s", exc)
            return devices

        seen_paths: set[bytes | str] = set()
        seen_logitech_receivers: set[str] = set()

        for info in all_hid:
            vid = info.get("vendor_id", 0)
            pid = info.get("product_id", 0)
            path = info.get("path")
            if not path or path in seen_paths:
                continue

            if vid == SONY_VID and (pid in DUALSENSE_PIDS or pid in DUALSHOCK4_PIDS):
                seen_paths.add(path)
                dev = self._read_sony_controller(info)
                if dev:
                    devices.append(dev)
            elif vid == LOGITECH_VID and info.get("usage_page") == HIDPP_USAGE_PAGE:
                # Multiple collections share the same serial/interface; probe each unique path once
                serial = info.get("serial_number") or str(path)
                usage = info.get("usage", 0)
                recv_key = f"{pid}:{serial}:{usage}"
                if recv_key in seen_logitech_receivers:
                    continue
                seen_logitech_receivers.add(recv_key)
                devices.extend(self._read_logitech_hidpp(info))

        return devices

    def _read_sony_controller(self, info: dict[str, Any]) -> PeripheralBattery | None:
        pid = info["product_id"]
        path = info["path"]
        is_dualsense = pid in DUALSENSE_PIDS
        default_name = DUALSENSE_PIDS.get(pid) or DUALSHOCK4_PIDS.get(pid, "PlayStation Controller")

        dev = hid.device()
        try:
            dev.open_path(path)
            dev.set_nonblocking(False)
            report = dev.read(64, timeout_ms=150)
            if not report:
                return None

            if is_dualsense:
                # USB report ID 0x01: byte 53 = battery (low nibble 0..10), byte 54 = power state
                # Bluetooth report ID 0x31: byte 54 = battery, byte 55 = power state
                if report[0] == 0x01 and len(report) >= 55:
                    bat_byte = report[53]
                    state_byte = report[54]
                elif report[0] == 0x31 and len(report) >= 56:
                    bat_byte = report[54]
                    state_byte = report[55]
                else:
                    return None

                raw_level = bat_byte & 0x0F
                charging_state = (bat_byte >> 4) & 0x0F
                percent = min(100, raw_level * 10 + 5) if raw_level < 10 else 100
                charging = charging_state in (0x01, 0x02) or (state_byte & 0x08) != 0
                if charging_state == 0x02:
                    percent = 100
            else:
                # DualShock 4: USB report 0x01 (byte 30), BT report 0x11 (byte 32)
                if report[0] == 0x01 and len(report) >= 31:
                    bat_byte = report[30]
                elif report[0] == 0x11 and len(report) >= 33:
                    bat_byte = report[32]
                else:
                    return None
                charging = (bat_byte & 0x10) != 0
                raw_level = bat_byte & 0x0F
                percent = min(100, raw_level * 10 + 5) if charging or raw_level < 10 else 100

            return PeripheralBattery(
                id=f"sony:{pid}:{info.get('serial_number') or path}",
                name=info.get("product_string") or default_name,
                battery_percent=percent,
                category=DeviceCategory.GAMEPAD,
                source="Sony HID",
                charging=charging,
            )
        except Exception:
            return None
        finally:
            try:
                dev.close()
            except Exception:
                pass

    def _read_logitech_hidpp(self, info: dict[str, Any]) -> list[PeripheralBattery]:
        results: list[PeripheralBattery] = []
        dev = hid.device()
        try:
            dev.open_path(info["path"])
            dev.set_nonblocking(False)
        except Exception:
            return results

        try:
            # Probe sub-device slots 1..6 (Unifying/Bolt/Lightspeed) and 0xFF (direct wireless)
            for dev_idx in (1, 2, 3, 4, 5, 6, 0xFF):
                bat_info = self._query_hidpp_battery(dev, dev_idx)
                if bat_info is None:
                    continue
                percent, charging = bat_info
                name = self._query_hidpp_name(dev, dev_idx) or (
                    info.get("product_string") or f"Logitech Device #{dev_idx}"
                )
                results.append(
                    PeripheralBattery(
                        id=f"logitech:{info['product_id']}:{dev_idx}",
                        name=name,
                        battery_percent=percent,
                        category=infer_category(name),
                        source="Logitech HID++",
                        charging=charging,
                    )
                )
        finally:
            try:
                dev.close()
            except Exception:
                pass

        return results

    def _hidpp_request(
        self, dev: hid.device, dev_idx: int, feature_idx: int, func_id: int, params: list[int] | None = None
    ) -> list[int] | None:
        payload = [0x11, dev_idx, feature_idx, (func_id << 4) | HIDPP_SW_ID]
        if params:
            payload.extend(params)
        payload.extend([0] * (HIDPP_LONG_LEN - len(payload)))
        try:
            dev.write(payload)
            for _ in range(4):
                resp = dev.read(HIDPP_LONG_LEN, timeout_ms=100)
                if not resp:
                    return None
                if len(resp) >= 5 and resp[1] == dev_idx and (resp[3] & 0x0F) == HIDPP_SW_ID:
                    if resp[2] == 0xFF:  # HID++ error response
                        return None
                    return list(resp)
        except Exception:
            return None
        return None

    def _get_feature_index(self, dev: hid.device, dev_idx: int, feature_id: int) -> int | None:
        hi = (feature_id >> 8) & 0xFF
        lo = feature_id & 0xFF
        resp = self._hidpp_request(dev, dev_idx, 0x00, 0x00, [hi, lo, 0x00])
        if resp and len(resp) >= 5 and resp[4] != 0:
            return resp[4]
        return None

    def _query_hidpp_battery(self, dev: hid.device, dev_idx: int) -> tuple[int, bool] | None:
        # Try Unified Battery (0x1004) first, then Battery Status (0x1000)
        idx_1004 = self._get_feature_index(dev, dev_idx, 0x1004)
        if idx_1004 is not None:
            resp = self._hidpp_request(dev, dev_idx, idx_1004, 0x01)
            if resp and len(resp) >= 7:
                percent = max(0, min(100, resp[4]))
                charging = resp[6] in (1, 2, 3)  # charging / full / slow-charge
                return percent, charging

        idx_1000 = self._get_feature_index(dev, dev_idx, 0x1000)
        if idx_1000 is not None:
            resp = self._hidpp_request(dev, dev_idx, idx_1000, 0x00)
            if resp and len(resp) >= 7:
                percent = max(0, min(100, resp[4]))
                charging = resp[6] in (1, 2, 3)
                return percent, charging

        return None

    def _query_hidpp_name(self, dev: hid.device, dev_idx: int) -> str | None:
        idx_name = self._get_feature_index(dev, dev_idx, 0x0005)
        if idx_name is None:
            return None
        count_resp = self._hidpp_request(dev, dev_idx, idx_name, 0x00)
        if not count_resp or len(count_resp) < 5:
            return None
        name_len = count_resp[4]
        if name_len == 0 or name_len > 64:
            return None

        chars = bytearray()
        while len(chars) < name_len:
            chunk = self._hidpp_request(dev, dev_idx, idx_name, 0x01, [len(chars)])
            if not chunk or len(chunk) < 5:
                break
            chars.extend(chunk[4 : 4 + min(16, name_len - len(chars))])

        decoded = chars[:name_len].decode("utf-8", errors="ignore").strip("\x00 ")
        return decoded or None
