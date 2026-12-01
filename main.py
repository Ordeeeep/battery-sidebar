from __future__ import annotations

import sys

from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from src.ui.tray import BatteryTrayController

INSTANCE_KEY = "BatterySidebarSingleInstance"


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Bateria dos Periféricos")
    app.setQuitOnLastWindowClosed(False)

    # Single-instance check: if already running, ask it to show the flyout
    probe = QLocalSocket()
    probe.connectToServer(INSTANCE_KEY)
    if probe.waitForConnected(250):
        probe.write(b"show")
        probe.flush()
        probe.waitForBytesWritten(250)
        probe.disconnectFromServer()
        return 0

    QLocalServer.removeServer(INSTANCE_KEY)
    server = QLocalServer()
    server.listen(INSTANCE_KEY)

    controller = BatteryTrayController(app)

    def _on_new_connection() -> None:
        conn = server.nextPendingConnection()
        if conn:
            conn.close()
        controller.show_flyout()

    server.newConnection.connect(_on_new_connection)

    # Show the flyout right away on first launch so the user can see it immediately
    controller.show_flyout()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
