from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from .constants import APP_DISPLAY_NAME

DEFAULT_SERVER_NAME = f"{APP_DISPLAY_NAME}-single-instance"


class SingleInstanceGuard(QObject):
    """Own a local IPC endpoint and notify the existing instance on relaunch."""

    activation_requested = Signal()

    def __init__(self, server_name: str = DEFAULT_SERVER_NAME, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.server_name = server_name
        self.server = QLocalServer(self)
        self.server.newConnection.connect(self._accept_connections)
        self._owns_server = False

    def acquire(self, *, timeout_ms: int = 350) -> bool:
        if self._notify_existing(timeout_ms=timeout_ms):
            return False

        # A crashed Unix process can leave a stale socket. This is harmless on
        # Windows and lets contributors run the same code on other platforms.
        QLocalServer.removeServer(self.server_name)
        self._owns_server = self.server.listen(self.server_name)
        return self._owns_server

    def _notify_existing(self, *, timeout_ms: int) -> bool:
        socket = QLocalSocket()
        socket.connectToServer(self.server_name)
        if not socket.waitForConnected(timeout_ms):
            return False
        socket.write(b"activate\n")
        socket.flush()
        socket.waitForBytesWritten(timeout_ms)
        socket.disconnectFromServer()
        return True

    def _accept_connections(self) -> None:
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            if socket is None:
                continue
            socket.waitForReadyRead(100)
            socket.readAll()
            socket.disconnectFromServer()
            socket.deleteLater()
            self.activation_requested.emit()

    def close(self) -> None:
        if not self._owns_server:
            return
        self.server.close()
        QLocalServer.removeServer(self.server_name)
        self._owns_server = False
