from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QEvent, QPoint, Qt, Signal
from PySide6.QtGui import QCursor, QFontMetrics, QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from src.models import PeripheralBattery
from src.ui.icons import battery_color, create_category_pixmap


class DeviceCard(QFrame):
    def __init__(self, device: PeripheralBattery, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("DeviceCard")
        self.setFixedHeight(74)
        color = battery_color(device.battery_percent, device.charging).name()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 11, 14, 11)
        layout.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(10)

        # Category icon badge
        icon_lbl = QLabel()
        icon_lbl.setObjectName("DeviceIconBadge")
        icon_lbl.setPixmap(create_category_pixmap(device.category, 22))
        icon_lbl.setFixedSize(34, 34)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top.addWidget(icon_lbl)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)

        name_lbl = QLabel()
        name_lbl.setObjectName("DeviceName")
        name_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        fm = QFontMetrics(name_lbl.font())
        elided = fm.elidedText(device.name, Qt.TextElideMode.ElideRight, 210)
        name_lbl.setText(elided)
        if elided != device.name:
            name_lbl.setToolTip(device.name)
        text_col.addWidget(name_lbl)

        sub_parts = [device.source]
        if device.charging:
            sub_parts.append("Carregando")
        elif device.status_text:
            sub_parts.append(device.status_text)
        elif device.is_low:
            sub_parts.append("Bateria baixa")

        sub_lbl = QLabel(" • ".join(sub_parts))
        sub_lbl.setObjectName("DeviceSub")
        sub_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        text_col.addWidget(sub_lbl)

        top.addLayout(text_col, 1)

        pct_text = f"⚡ {device.battery_percent}%" if device.charging else f"{device.battery_percent}%"
        pct_lbl = QLabel(pct_text)
        pct_lbl.setObjectName("DevicePct")
        pct_lbl.setMinimumWidth(52)
        pct_lbl.setStyleSheet(f"color: {color};")
        pct_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(pct_lbl)

        layout.addLayout(top)

        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(device.battery_percent)
        bar.setTextVisible(False)
        bar.setFixedHeight(5)
        bar.setStyleSheet(
            f"""
            QProgressBar {{
                background-color: rgba(255, 255, 255, 0.09);
                border-radius: 2px;
                border: none;
            }}
            QProgressBar::chunk {{
                background-color: {color};
                border-radius: 2px;
            }}
            """
        )
        layout.addWidget(bar)


class BatteryFlyout(QWidget):
    refresh_requested = Signal()
    autostart_toggled = Signal(bool)
    xbox_requested = Signal()

    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(430)

        self._autostart_enabled = False
        self._build_ui()
        self._apply_styles()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)

        self._container = QFrame(self)
        self._container.setObjectName("FlyoutContainer")
        outer.addWidget(self._container)

        root = QVBoxLayout(self._container)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        # Header
        header = QHBoxLayout()
        header.setSpacing(8)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)

        title = QLabel("Bateria dos Periféricos")
        title.setObjectName("HeaderTitle")
        title_col.addWidget(title)

        self._subtitle = QLabel("Buscando dispositivos...")
        self._subtitle.setObjectName("HeaderSub")
        title_col.addWidget(self._subtitle)
        header.addLayout(title_col, 1)

        self._xbox_btn = QPushButton("Xbox")
        self._xbox_btn.setObjectName("IconButton")
        self._xbox_btn.setStyleSheet("font-size: 11px; font-weight: 600;")
        self._xbox_btn.setToolTip("Gerenciar conexão de controles Xbox Bluetooth")
        self._xbox_btn.setFixedSize(46, 32)
        self._xbox_btn.clicked.connect(self.xbox_requested.emit)
        header.addWidget(self._xbox_btn)

        self._refresh_btn = QPushButton("↻")
        self._refresh_btn.setObjectName("IconButton")
        self._refresh_btn.setToolTip("Atualizar agora")
        self._refresh_btn.setFixedSize(32, 32)
        self._refresh_btn.clicked.connect(self.refresh_requested.emit)
        header.addWidget(self._refresh_btn)

        self._startup_btn = QPushButton("★")
        self._startup_btn.setObjectName("IconButton")
        self._startup_btn.setCheckable(True)
        self._startup_btn.setToolTip("Iniciar com o Windows")
        self._startup_btn.setFixedSize(32, 32)
        self._startup_btn.toggled.connect(self.autostart_toggled.emit)
        header.addWidget(self._startup_btn)

        root.addLayout(header)

        # Scrollable device list
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._list_host = QWidget()
        self._list_host.setObjectName("ListHost")
        self._list_layout = QVBoxLayout(self._list_host)
        self._list_layout.setContentsMargins(0, 0, 0, 0)
        self._list_layout.setSpacing(8)
        self._list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self._scroll.setWidget(self._list_host)
        root.addWidget(self._scroll, 1)

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            #FlyoutContainer {
                background-color: rgba(28, 28, 33, 248);
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 12px;
            }
            #HeaderTitle {
                color: #F9FAFB;
                font-family: "Segoe UI Variable", "Segoe UI";
                font-size: 15px;
                font-weight: 600;
            }
            #HeaderSub {
                color: #9CA3AF;
                font-family: "Segoe UI";
                font-size: 11px;
            }
            #IconButton {
                background-color: rgba(255, 255, 255, 0.06);
                color: #E5E7EB;
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 8px;
                font-size: 15px;
            }
            #IconButton:hover {
                background-color: rgba(255, 255, 255, 0.13);
            }
            #IconButton:checked {
                background-color: rgba(96, 205, 255, 0.20);
                border-color: rgba(96, 205, 255, 0.65);
                color: #60CDFF;
            }
            QScrollArea, #ListHost {
                background: transparent;
            }
            #DeviceCard {
                background-color: rgba(255, 255, 255, 0.055);
                border: 1px solid rgba(255, 255, 255, 0.07);
                border-radius: 10px;
            }
            #DeviceCard:hover {
                background-color: rgba(255, 255, 255, 0.09);
            }
            #DeviceIconBadge {
                background-color: rgba(255, 255, 255, 0.06);
                border-radius: 8px;
            }
            #DeviceName {
                color: #F3F4F6;
                font-family: "Segoe UI";
                font-size: 13px;
                font-weight: 600;
            }
            #DeviceSub {
                color: #9CA3AF;
                font-family: "Segoe UI";
                font-size: 11px;
            }
            #DevicePct {
                font-family: "Segoe UI Variable", "Segoe UI";
                font-size: 14px;
                font-weight: 700;
            }
            #EmptyLabel {
                color: #9CA3AF;
                font-family: "Segoe UI";
                font-size: 12px;
                padding: 24px 8px;
            }
            QScrollBar:vertical {
                width: 6px;
                background: transparent;
                margin: 2px 0 2px 2px;
            }
            QScrollBar::handle:vertical {
                background: rgba(255, 255, 255, 0.22);
                border-radius: 3px;
                min-height: 24px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
                background: none;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: none;
            }
            """
        )

    def set_autostart_state(self, enabled: bool) -> None:
        self._autostart_enabled = enabled
        self._startup_btn.blockSignals(True)
        self._startup_btn.setChecked(enabled)
        self._startup_btn.setToolTip(
            "Iniciar com o Windows (ativado)" if enabled else "Iniciar com o Windows (desativado)"
        )
        self._startup_btn.blockSignals(False)

    def set_loading(self, loading: bool) -> None:
        self._refresh_btn.setEnabled(not loading)
        if loading:
            self._subtitle.setText("Atualizando dispositivos...")

    def update_devices(self, devices: list[PeripheralBattery]) -> None:
        while self._list_layout.count() > 0:
            item = self._list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        now_str = datetime.now().strftime("%H:%M:%S")
        count = len(devices)
        if count == 0:
            self._subtitle.setText(f"Nenhum periférico detectado • {now_str}")
            empty = QLabel(
                "Nenhum periférico com bateria foi encontrado.\n"
                "Verifique se o Bluetooth ou receptor USB está conectado."
            )
            empty.setObjectName("EmptyLabel")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setWordWrap(True)
            self._list_layout.addWidget(empty)
            self._list_layout.setContentsMargins(0, 0, 0, 0)
            self.setFixedHeight(200)
        else:
            plural = "dispositivo" if count == 1 else "dispositivos"
            self._subtitle.setText(f"{count} {plural} • atualizado às {now_str}")

            needs_scroll = count > 6
            self._list_layout.setContentsMargins(0, 0, 6 if needs_scroll else 0, 0)

            for dev in devices:
                self._list_layout.addWidget(DeviceCard(dev))

            visible_cards = min(count, 6)
            # outer margins (12) + container margins (28) + header (~38) + spacing (12) + cards
            cards_h = visible_cards * 74 + max(0, visible_cards - 1) * 8
            self.setFixedHeight(92 + cards_h)

        self._refresh_btn.setEnabled(True)
        if self.isVisible():
            self._reposition_near_tray()

    def show_near_tray(self) -> None:
        self._reposition_near_tray()
        self.show()
        self.raise_()
        self.activateWindow()

    def _reposition_near_tray(self) -> None:
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        avail = screen.availableGeometry()
        margin = 10
        x = avail.right() - self.width() - margin
        y = avail.bottom() - self.height() - margin
        self.move(QPoint(x, y))

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            self.hide()
        super().changeEvent(event)
