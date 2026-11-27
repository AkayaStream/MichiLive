"""Read-only Helix stream status poller; network calls stay off the GUI thread."""
import time
import requests
from PySide6.QtCore import QThread, Signal
from integrations.twitch.oauth_manager import TwitchOAuthManager
from core.diagnostic_manager import get_logger

STREAMS_URL = 'https://api.twitch.tv/helix/streams'


class TwitchStreamWorker(QThread):
    stream_updated = Signal(dict)
    error_occurred = Signal(str)

    def __init__(self, client_id, parent=None):
        super().__init__(parent)
        self.client_id = client_id
        self._stop = False
        self.log = get_logger('worker.stream')

    def stop(self):
        self._stop = True

    def run(self):
        oauth = TwitchOAuthManager(self.client_id, 'broadcaster')
        broadcaster_id = None
        self.log.info('StreamWorker demarre')
        try:
            while not self._stop:
                try:
                    if not oauth.has_saved_credentials():
                        if broadcaster_id is not None:
                            self.stream_updated.emit({'is_live': None, 'viewers': None, 'started_at': None})
                        broadcaster_id = None
                        for _ in range(30):
                            if self._stop:
                                break
                            self.msleep(100)
                        continue
                    identity = oauth.get_identity()
                    broadcaster_id = identity.get('id')
                    if not broadcaster_id:
                        raise RuntimeError('Identifiant du compte diffuseur Twitch introuvable.')
                    if self._stop:
                        break
                    token = oauth.get_valid_access_token()
                    response = requests.get(
                        STREAMS_URL,
                        headers={'Client-Id': self.client_id, 'Authorization': f'Bearer {token}'},
                        params={'user_id': broadcaster_id}, timeout=(5, 12),
                    )
                    if response.status_code == 401 and not self._stop:
                        self.log.warning('Helix streams HTTP=401, verification du token partage')
                        token = oauth.refresh_access_token(rejected_token=token)
                        if self._stop:
                            break
                        response = requests.get(
                            STREAMS_URL,
                            headers={'Client-Id': self.client_id, 'Authorization': f'Bearer {token}'},
                            params={'user_id': broadcaster_id}, timeout=(5, 12),
                        )
                    response.raise_for_status()
                    streams = response.json().get('data') or []
                    if not self._stop:
                        if streams:
                            stream = streams[0]
                            self.stream_updated.emit({
                                'is_live': True, 'viewers': stream.get('viewer_count'),
                                'started_at': stream.get('started_at'),
                            })
                        else:
                            self.stream_updated.emit({
                                'is_live': False, 'viewers': None, 'started_at': None,
                            })
                except Exception as exc:
                    if not self._stop:
                        self.log.error('Lecture statut Twitch impossible : %s', type(exc).__name__)
                        self.stream_updated.emit({'is_live': None, 'viewers': None, 'started_at': None})
                        self.error_occurred.emit(f'Informations du live Twitch : {exc}')
                for _ in range(600):
                    if self._stop:
                        break
                    self.msleep(100)
        finally:
            self.log.info('StreamWorker termine')
