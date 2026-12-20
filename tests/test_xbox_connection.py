import json
import unittest
from unittest.mock import patch

from src import xbox_connection as xbox


BLE_ID = r"BTHLE\DEV_AABBCCDDEEFF\8&ABC&0&AABBCCDDEEFF"
CLASSIC_ID = r"BTHENUM\DEV_001122334455\7&DEF&0&001122334455"
NAME = "Xbox Wireless Controller"


class XboxConnectionTests(unittest.TestCase):
    def test_only_individual_xbox_bluetooth_roots_are_eligible(self):
        for target in [BLE_ID, CLASSIC_ID, BLE_ID.lower()]:
            self.assertTrue(xbox.is_supported(target, NAME))
        for target, name in [
            (BLE_ID, "Bluetooth Keyboard"),
            (BLE_ID, "Xbox Audio Service"),
            (r"USB\VID_045E&PID_0B13\1", NAME),
            (r"BTHLEDEVICE\DEV_AABBCCDDEEFF\1", NAME),
            (r"BTH\MS_BTHBRB\1", NAME),
            (BLE_ID + '" /force', NAME),
            (BLE_ID + "*", NAME),
            (r"BTHENUM\DEV_AABBCCDDEEFF\7&ABC&0\extra", NAME),
        ]:
            self.assertFalse(xbox.is_supported(target, name), (target, name))

    def test_disabled_and_unknown_controls_stay_visible(self):
        rows = [
            {"InstanceId": BLE_ID, "FriendlyName": NAME, "ProblemCode": 22},
            {"InstanceId": CLASSIC_ID, "FriendlyName": NAME, "ProblemCode": None},
            {"InstanceId": BLE_ID, "FriendlyName": "Headphones", "ProblemCode": 0},
            {"InstanceId": "USB\\ABC\\1", "FriendlyName": NAME, "ProblemCode": 0},
        ]
        devices = {d.instance_id: d for d in xbox.parse_devices(json.dumps(rows))}
        self.assertEqual(set(devices), {BLE_ID, CLASSIC_ID})
        self.assertTrue(devices[BLE_ID].can_enable)
        self.assertFalse(devices[BLE_ID].can_disable)
        self.assertFalse(devices[CLASSIC_ID].can_enable)
        self.assertFalse(devices[CLASSIC_ID].can_disable)

    def test_empty_and_malformed_inventory(self):
        self.assertEqual(xbox.parse_devices("[]"), [])
        for content in ("", "invalid", "{}"):
            with self.assertRaises(xbox.XboxConnectionError):
                xbox.parse_devices(content)

    def test_disable_verifies_target_and_postcondition(self):
        enabled = xbox.XboxDevice(BLE_ID, NAME, 0)
        disabled = xbox.XboxDevice(BLE_ID, NAME, 22)
        other = xbox.XboxDevice(CLASSIC_ID, NAME, 0)
        with patch.object(xbox, "list_xbox_devices", side_effect=[[enabled, other], [disabled, other]]), \
             patch.object(xbox, "_pnp_action", return_value=0) as action:
            self.assertIn("desabilitado", xbox.change_device_state(BLE_ID, False))
            action.assert_called_once_with(BLE_ID, False)

    def test_enable_verifies_target_and_postcondition(self):
        enabled = xbox.XboxDevice(BLE_ID, NAME, 0)
        disabled = xbox.XboxDevice(BLE_ID, NAME, 22)
        with patch.object(xbox, "list_xbox_devices", side_effect=[[disabled], [enabled]]), \
             patch.object(xbox, "_pnp_action", return_value=0) as action:
            self.assertIn("reabilitado", xbox.change_device_state(BLE_ID, True))
            action.assert_called_once_with(BLE_ID, True)

    def test_invalid_target_or_state_does_not_request_elevation(self):
        for inventory, enable in [
            ([], False),
            ([xbox.XboxDevice(BLE_ID, "Mouse", 0)], False),
            ([xbox.XboxDevice(BLE_ID, NAME, 22)], False),
            ([xbox.XboxDevice(BLE_ID, NAME, 0)], True),
            ([xbox.XboxDevice(BLE_ID, NAME, None)], True),
        ]:
            with patch.object(xbox, "list_xbox_devices", return_value=inventory), \
                 patch.object(xbox, "_pnp_action") as action:
                with self.assertRaises(xbox.XboxConnectionError):
                    xbox.change_device_state(BLE_ID, enable)
                action.assert_not_called()

    def test_failure_never_reports_success(self):
        enabled = xbox.XboxDevice(BLE_ID, NAME, 0)
        for code in (1, 3010):
            with patch.object(xbox, "list_xbox_devices", return_value=[enabled]), \
                 patch.object(xbox, "_pnp_action", return_value=code):
                with self.assertRaises(xbox.XboxConnectionError):
                    xbox.change_device_state(BLE_ID, False)
        with patch.object(xbox, "list_xbox_devices", return_value=[enabled]), \
             patch.object(xbox, "_pnp_action", return_value=0), \
             patch.object(xbox.time, "sleep"):
            with self.assertRaisesRegex(xbox.XboxConnectionError, "não pôde ser confirmado"):
                xbox.change_device_state(BLE_ID, False)

    def test_pnp_action_limits_command_to_exact_id(self):
        with patch.object(xbox, "_run_powershell", return_value="0") as process:
            self.assertEqual(xbox._pnp_action(BLE_ID, False), 0)
            script = process.call_args.args[0]
            self.assertIn(BLE_ID, script)
            self.assertIn("/disable-device", script)
            self.assertIn("-Verb RunAs", script)
            self.assertNotIn("/force", script)
            self.assertNotIn("/remove-device", script)
            self.assertNotIn("/reboot", script)
        with patch.object(xbox, "_run_powershell") as process:
            with self.assertRaises(xbox.XboxConnectionError):
                xbox._pnp_action(BLE_ID + '"', True)
            process.assert_not_called()


if __name__ == "__main__":
    unittest.main()
