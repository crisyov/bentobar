"""Windows session guard. The OS releases the byte lock even on crash."""
import ctypes
import hashlib
import msvcrt
import os
from pathlib import Path
import time

from PySide6.QtCore import QObject, Signal, QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket


class Instance(QObject):
    requested = Signal(bytes)

    def __init__(self, namespace="BentoBar"):
        super().__init__()
        sid = ctypes.c_uint()
        if not ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(sid)):
            raise ctypes.WinError()
        home = Path(os.environ["LOCALAPPDATA"])
        user = hashlib.sha256(str(home).casefold().encode()).hexdigest()[:24]
        self.name = f"{namespace}-{user}-{sid.value}"
        self.lock = (home / (self.name + ".lock")).open("a+b")
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.server.newConnection.connect(self.accept)

    def enter(self, lab):
        self.lock.seek(0)
        try:
            msvcrt.locking(self.lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            self.forward(b"L" if lab else b"F")
            return False
        if not self.server.listen(self.name):
            raise OSError(self.server.errorString())
        return True

    def forward(self, action):
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            peer = QLocalSocket()
            peer.connectToServer(self.name)
            if peer.waitForConnected(300):
                peer.write(action)
                peer.flush()
                if (peer.bytesAvailable() or peer.waitForReadyRead(5000)) and bytes(peer.readAll()) == b"K":
                    return
                break
            time.sleep(.05)
        raise OSError("No se recibió confirmación de la primera instancia.")

    def accept(self):
        peer = self.server.nextPendingConnection()
        if peer is None:
            return
        peer.setReadBufferSize(2)
        peer.disconnected.connect(peer.deleteLater)
        QTimer.singleShot(3000, peer, peer.abort)

        def receive():
            action = bytes(peer.readAll())
            peer.readyRead.disconnect(receive)
            if action in (b"L", b"F"):
                self.requested.emit(action)
                peer.write(b"K")
            peer.disconnectFromServer()

        peer.readyRead.connect(receive)
        if peer.bytesAvailable():
            receive()
