from __future__ import annotations

from abc import ABC, abstractmethod
import logging

from src.models import PeripheralBattery

logger = logging.getLogger(__name__)


class BatteryProvider(ABC):
    name: str = "Base"

    @abstractmethod
    def get_devices(self) -> list[PeripheralBattery]:
        """Return currently connected devices with battery readings."""


class BatteryAggregator:
    def __init__(self, providers: list[BatteryProvider]) -> None:
        self._providers = providers

    def collect(self) -> list[PeripheralBattery]:
        collected: list[PeripheralBattery] = []
        for provider in self._providers:
            try:
                devices = provider.get_devices()
                collected.extend(devices)
            except Exception as exc:
                logger.warning("Provider %s failed: %s", provider.name, exc)

        return self._deduplicate(collected)

    @staticmethod
    def _deduplicate(devices: list[PeripheralBattery]) -> list[PeripheralBattery]:
        """Merge duplicate entries across providers, keeping the most informative one."""
        by_key: dict[str, PeripheralBattery] = {}
        for dev in devices:
            key = dev.name.strip().lower()
            existing = by_key.get(key)
            if existing is None:
                by_key[key] = dev
                continue
            # Prefer exact HID / Logitech / DualSense / PnP readings over coarse XInput steps
            if existing.source == "XInput" and dev.source != "XInput":
                by_key[key] = dev
            elif dev.charging and not existing.charging:
                by_key[key] = dev

        return sorted(by_key.values(), key=lambda d: (d.battery_percent, d.name.lower()))
