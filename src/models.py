from dataclasses import dataclass
from enum import Enum
import re


class DeviceCategory(str, Enum):
    HEADPHONES = "headphones"
    GAMEPAD = "gamepad"
    MOUSE = "mouse"
    KEYBOARD = "keyboard"
    SPEAKER = "speaker"
    OTHER = "other"


@dataclass(slots=True)
class PeripheralBattery:
    id: str
    name: str
    battery_percent: int
    category: DeviceCategory
    source: str
    charging: bool = False
    status_text: str | None = None

    @property
    def is_low(self) -> bool:
        return not self.charging and self.battery_percent <= 15


_CLEANUP_PATTERNS = [
    r"\s+Hands-Free AG$",
    r"\s+Hands-Free$",
    r"\s+Avrcp Transport$",
    r"\s+Stereo$",
    r"\s+LE$",
]


def clean_device_name(raw_name: str) -> str:
    name = raw_name.strip()
    for pattern in _CLEANUP_PATTERNS:
        name = re.sub(pattern, "", name, flags=re.IGNORECASE).strip()
    return name or raw_name.strip()


def infer_category(name: str, device_class: str = "") -> DeviceCategory:
    text = f"{name} {device_class}".lower()

    if any(k in text for k in ("xbox", "dualsense", "dualshock", "controller", "gamepad", "controle", "joystick")):
        return DeviceCategory.GAMEPAD
    if any(k in text for k in ("mouse", "mx master", "mx anywhere", "g pro", "deathadder", "viper", "basilisk")):
        return DeviceCategory.MOUSE
    if any(k in text for k in ("keyboard", "teclado", "keychron", "mx keys", "k380", "blackwidow", "huntsman")):
        return DeviceCategory.KEYBOARD
    if any(k in text for k in ("buds", "airpods", "headset", "headphone", "fone", "earbuds", "wh-1000", "wf-1000", "cloud", "arctis", "kraken", "barracuda")):
        return DeviceCategory.HEADPHONES
    if any(k in text for k in ("speaker", "charge", "flip", "boom", "jbl", "soundbar", "mini")):
        return DeviceCategory.SPEAKER

    return DeviceCategory.OTHER
