"""Painel de conexão dos controles Xbox Bluetooth."""
from __future__ import annotations

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QVBoxLayout,
)

from src.xbox_connection import XboxDevice, change_device_state, list_xbox_devices


class _XboxWorker(QThread):
    result = Signal(object, str, bool)  # devices, message, error

    def __init__(self, parent, instance_id: str | None = None, enable: bool = False):
        super().__init__(parent)
        self._instance_id = instance_id
        self._enable = enable

    def run(self) -> None:
        message = ""
        error = False
        devices = None
        if self._instance_id is not None:
            try:
                message = change_device_state(self._instance_id, self._enable)
            except Exception as exc:
                message = str(exc) or "Não foi possível alterar o controle."
                error = True
        try:
            devices = list_xbox_devices()
        except Exception as exc:
            message = f"{message}\n{exc}".strip()
            error = True
        self.result.emit(devices, message, error)


class XboxDialog(QDialog):
    state_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Gerenciar controles Xbox")
        self.resize(560, 390)
        self.setMinimumSize(460, 340)
        self._worker: _XboxWorker | None = None
        self._devices: list[XboxDevice] = []
        self._selected_id: str | None = None
        self._pending_change = False
        self._inventory_valid = False

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        title = QLabel("Controles Xbox Bluetooth")
        title.setObjectName("Title")
        layout.addWidget(title)
        info = QLabel(
            "Desative ou reative somente o controle selecionado, sem remover o pareamento. "
            "O Windows poderá solicitar autorização de administrador."
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        self._list = QListWidget()
        self._list.currentRowChanged.connect(self._on_selection)
        layout.addWidget(self._list, 1)

        self._status = QLabel("Clique em Atualizar para detectar os controles.")
        self._status.setWordWrap(True)
        self._status.setMinimumHeight(36)
        layout.addWidget(self._status)

        actions = QHBoxLayout()
        self._refresh = QPushButton("Atualizar")
        self._refresh.clicked.connect(self.refresh)
        self._disable = QPushButton("Desconectar (desativar)")
        self._disable.clicked.connect(lambda: self._request_change(False))
        self._enable = QPushButton("Reconectar (reativar)")
        self._enable.clicked.connect(lambda: self._request_change(True))
        self._enable.setObjectName("Primary")
        for button in (self._refresh, self._disable, self._enable):
            actions.addWidget(button)
        layout.addLayout(actions)

        note = QLabel(
            "O estado mostrado é o do dispositivo no Windows, não o estado do rádio. "
            "O controle pode continuar ligado; para voltar a jogar, reative-o e ligue-o se necessário."
        )
        note.setObjectName("Note")
        note.setWordWrap(True)
        layout.addWidget(note)

        self.setStyleSheet("""
            QDialog { background: #1C1C21; }
            QLabel { color: #E5E7EB; font-size: 12px; }
            #Title { font-size: 17px; font-weight: 600; color: #F9FAFB; }
            #Note { color: #B4B8C0; font-size: 11px; }
            QListWidget {
                background: #27272E; color: #F3F4F6; border: 1px solid #41414B;
                border-radius: 8px; padding: 4px;
            }
            QListWidget::item { padding: 9px 6px; border-radius: 5px; }
            QListWidget::item:selected { background: #31516B; color: white; }
            QPushButton {
                background: #303039; color: #F3F4F6; border: 1px solid #484852;
                border-radius: 6px; padding: 8px; font-size: 11px;
            }
            QPushButton:hover { background: #41414B; }
            QPushButton#Primary { background: #245C86; border-color: #3C7BA6; }
            QPushButton:disabled { color: #81818B; background: #26262C; border-color: #36363D; }
        """)
        self._sync_buttons()

    @property
    def busy(self) -> bool:
        return self._worker is not None

    def show_panel(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        if not self.busy:
            self.refresh()

    def refresh(self) -> None:
        if not self.busy:
            self._start_worker()

    def _selected(self) -> XboxDevice | None:
        row = self._list.currentRow()
        if 0 <= row < len(self._devices):
            return self._devices[row]
        return None

    def _on_selection(self, _row: int) -> None:
        device = self._selected()
        if device is not None:
            self._selected_id = device.instance_id
        self._sync_buttons()

    def _sync_buttons(self) -> None:
        device = self._selected()
        available = not self.busy and self._inventory_valid
        self._refresh.setEnabled(not self.busy)
        self._list.setEnabled(not self.busy)
        self._disable.setEnabled(bool(available and device and device.can_disable))
        self._enable.setEnabled(bool(available and device and device.can_enable))

    def _request_change(self, enable: bool) -> None:
        device = self._selected()
        if self.busy or not self._inventory_valid or device is None:
            return
        if not (device.can_enable if enable else device.can_disable):
            return
        if not enable:
            question = QMessageBox.question(
                self, "Desativar controle",
                f"Desativar {device.name}?\n\n"
                "O controle deixará de ficar disponível para jogos no Windows até ser reativado. "
                "O pareamento Bluetooth não será removido. O rádio do controle pode continuar ligado.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if question != QMessageBox.StandardButton.Yes:
                return
        self._start_worker(device.instance_id, enable)

    def _start_worker(self, instance_id: str | None = None, enable: bool = False) -> None:
        self._pending_change = instance_id is not None
        self._inventory_valid = False
        self._status.setText(
            "Aguardando a autorização do Windows e verificando o dispositivo..."
            if self._pending_change else "Procurando controles Xbox Bluetooth..."
        )
        self._status.setStyleSheet("color: #B4B8C0;")
        worker = _XboxWorker(self, instance_id, enable)
        self._worker = worker
        worker.result.connect(self._on_result)
        worker.finished.connect(self._on_finished)
        self._sync_buttons()
        worker.start()

    def _on_result(self, devices: list[XboxDevice] | None, message: str, error: bool) -> None:
        if devices is not None:
            self._inventory_valid = True
            previous_id = self._selected_id
            self._list.blockSignals(True)
            self._list.clear()
            self._devices = devices
            index = 0
            for i, device in enumerate(devices):
                item = QListWidgetItem(f"{device.label}\n{device.status}")
                item.setToolTip(device.instance_id)
                self._list.addItem(item)
                if device.instance_id == previous_id:
                    index = i
            self._list.setCurrentRow(index if devices else -1)
            self._list.blockSignals(False)
            self._on_selection(self._list.currentRow())
        else:
            self._inventory_valid = False
            self._list.clear()
            self._devices = []
        if not message:
            message = (
                "Selecione o controle que deseja gerenciar."
                if devices else "Nenhum controle Xbox Bluetooth compatível foi encontrado. "
                "Conecte-o, verifique o pareamento e atualize a lista."
            )
        self._status.setText(message)
        self._status.setStyleSheet("color: #FCA5A5;" if error else "color: #B4B8C0;")

    def _on_finished(self) -> None:
        if self._worker is not None:
            self._worker.deleteLater()
        self._worker = None
        self._sync_buttons()
        if self._pending_change:
            self._pending_change = False
            self.state_changed.emit()

    def closeEvent(self, event) -> None:
        if self.busy:
            event.ignore()
        else:
            super().closeEvent(event)

    def reject(self) -> None:
        if not self.busy:
            super().reject()
