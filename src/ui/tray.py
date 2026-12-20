from __future__ import annotations

from PySide6.QtCore import QObject, QThread, QTimer, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from src.models import PeripheralBattery
from src.providers import (
    BatteryAggregator,
    HidBatteryProvider,
    WindowsPnpBatteryProvider,
    XInputBatteryProvider,
)
from src.startup import is_autostart_enabled, set_autostart
from src.ui.flyout import BatteryFlyout
from src.ui.icons import create_tray_icon
from src.ui.xbox_dialog import XboxDialog


class _RefreshThread(QThread):
    finished_devices = Signal(list)

    def __init__(self, aggregator: BatteryAggregator, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._aggregator = aggregator

    def run(self) -> None:
        devices = self._aggregator.collect()
        self.finished_devices.emit(devices)


class BatteryTrayController(QObject):
    def __init__(self, app: QApplication) -> None:
        super().__init__(app)
        self._app = app
        self._aggregator = BatteryAggregator(
            [
                WindowsPnpBatteryProvider(),
                XInputBatteryProvider(),
                HidBatteryProvider(),
            ]
        )
        self._worker: _RefreshThread | None = None
        self._notified_low: set[str] = set()
        self._devices: list[PeripheralBattery] = []

        self._xbox_dialog = XboxDialog()
        self._xbox_dialog.state_changed.connect(self.refresh_now)
        self._flyout = BatteryFlyout()
        self._flyout.refresh_requested.connect(self.refresh_now)
        self._flyout.xbox_requested.connect(self._show_xbox_dialog)
        self._flyout.autostart_toggled.connect(self._on_autostart_toggled)

        self._tray = QSystemTrayIcon(create_tray_icon(None), self)
        self._tray.activated.connect(self._on_tray_activated)

        self._build_menu()
        self._sync_autostart_ui()
        self._tray.show()

        self._timer = QTimer(self)
        self._timer.setInterval(30_000)
        self._timer.timeout.connect(self.refresh_now)
        self._timer.start()

        self.refresh_now()

    def _build_menu(self) -> None:
        menu = QMenu()

        open_action = QAction("Abrir Painel", menu)
        open_action.triggered.connect(self.show_flyout)
        menu.addAction(open_action)

        refresh_action = QAction("Atualizar Agora", menu)
        refresh_action.triggered.connect(self.refresh_now)
        menu.addAction(refresh_action)

        xbox_action = QAction("Gerenciar controles Xbox", menu)
        xbox_action.triggered.connect(self._show_xbox_dialog)
        menu.addAction(xbox_action)

        menu.addSeparator()

        self._autostart_action = QAction("Iniciar com o Windows", menu)
        self._autostart_action.setCheckable(True)
        self._autostart_action.toggled.connect(self._on_autostart_toggled)
        menu.addAction(self._autostart_action)

        menu.addSeparator()

        quit_action = QAction("Sair", menu)
        quit_action.triggered.connect(self._quit)
        menu.addAction(quit_action)

        self._tray.setContextMenu(menu)

    def _sync_autostart_ui(self) -> None:
        enabled = is_autostart_enabled()
        self._autostart_action.blockSignals(True)
        self._autostart_action.setChecked(enabled)
        self._autostart_action.blockSignals(False)
        self._flyout.set_autostart_state(enabled)

    def _on_autostart_toggled(self, enabled: bool) -> None:
        set_autostart(enabled)
        self._sync_autostart_ui()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.toggle_flyout()

    def toggle_flyout(self) -> None:
        if self._flyout.isVisible():
            self._flyout.hide()
        else:
            self._flyout.show_near_tray()

    def show_flyout(self) -> None:
        self._flyout.show_near_tray()

    def _show_xbox_dialog(self) -> None:
        self._flyout.hide()
        self._xbox_dialog.show_panel()

    def refresh_now(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        self._flyout.set_loading(True)
        self._worker = _RefreshThread(self._aggregator, self)
        self._worker.finished_devices.connect(self._on_devices_loaded)
        self._worker.start()

    def _on_devices_loaded(self, devices: list[PeripheralBattery]) -> None:
        self._devices = devices
        self._flyout.update_devices(devices)

        if devices:
            lowest = min(devices, key=lambda d: d.battery_percent)
            self._tray.setIcon(create_tray_icon(lowest.battery_percent, lowest.charging))
            tooltip_lines = [f"{d.name}: {d.battery_percent}%" for d in devices[:4]]
            if len(devices) > 4:
                tooltip_lines.append(f"+{len(devices) - 4} outros")
            tooltip = "\n".join(tooltip_lines)[:127]
            self._tray.setToolTip(tooltip)
        else:
            self._tray.setIcon(create_tray_icon(None))
            self._tray.setToolTip("Bateria dos Periféricos (nenhum dispositivo)")

        self._check_low_battery_alerts(devices)

    def _check_low_battery_alerts(self, devices: list[PeripheralBattery]) -> None:
        for dev in devices:
            if dev.battery_percent > 20 or dev.charging:
                self._notified_low.discard(dev.id)
            elif dev.is_low and dev.id not in self._notified_low:
                self._notified_low.add(dev.id)
                self._tray.showMessage(
                    "Bateria baixa",
                    f"{dev.name} está com {dev.battery_percent}% de bateria.",
                    QSystemTrayIcon.MessageIcon.Warning,
                    5000,
                )

    def _quit(self) -> None:
        if self._xbox_dialog.busy:
            self._tray.showMessage("Battery Sidebar", "Aguarde a operação do controle Xbox terminar.")
            self._xbox_dialog.show_panel()
            return
        self._xbox_dialog.close()
        self._timer.stop()
        if self._worker and self._worker.isRunning():
            self._worker.wait(1000)
        self._tray.hide()
        self._app.quit()
