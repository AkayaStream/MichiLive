"""Send one Twitch message asynchronously through the shared service."""
from PySide6.QtCore import QThread, Signal
from integrations.twitch.twitch_send_service import get_twitch_send_service


class TwitchSendWorker(QThread):
    sent = Signal(str)
    failed = Signal(str)

    def __init__(self, client_id, message, parent=None):
        super().__init__(parent)
        self.client_id = client_id
        self.message = message

    def run(self):
        try:
            service = get_twitch_send_service(self.client_id)
            self.sent.emit(service.send(self.message))
        except Exception as exc:
            self.failed.emit(str(exc))
