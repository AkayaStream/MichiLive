"""Independent, on-demand Twitch badge downloader. Never blocks EventSub."""
from queue import Queue, Empty
import requests
from PySide6.QtCore import QThread, Signal
from integrations.twitch.oauth_manager import TwitchOAuthManager

BADGE_URL = 'https://api.twitch.tv/helix/chat/badges'


class TwitchBadgeWorker(QThread):
    badge_ready = Signal(str, bytes)
    error_occurred = Signal(str)

    def __init__(self, client_id, parent=None):
        super().__init__(parent)
        self.client_id = client_id
        self._stop = False
        self._requests = Queue()
        self._queued = set()

    def request_badge(self, key):
        if not self._stop and key not in self._queued:
            self._queued.add(key)
            self._requests.put(key)

    def stop(self):
        self._stop = True
        self._requests.put(None)

    def _definitions(self, token, broadcaster_id):
        if self._stop:
            return definitions
        headers = {'Client-Id': self.client_id, 'Authorization': f'Bearer {token}'}
        definitions = {}
        # Global badges, then channel-specific versions take precedence.
        for url, params in (
            (BADGE_URL + '/global', None),
            (BADGE_URL, {'broadcaster_id': broadcaster_id}),
        ):
            try:
                response = requests.get(url, headers=headers, params=params, timeout=10)
                response.raise_for_status()
                for badge_set in response.json().get('data', []):
                    set_id = badge_set.get('set_id')
                    for version in badge_set.get('versions', []):
                        if set_id and version.get('id'):
                            definitions[f'{set_id}/{version["id"]}'] = version.get('image_url_1x')
            except (requests.RequestException, ValueError) as exc:
                self.error_occurred.emit(f'Définitions de badges indisponibles : {exc}')
        return definitions

    def run(self):
        try:
            oauth = TwitchOAuthManager(self.client_id, 'bot')
            token = oauth.get_valid_access_token()
            broadcaster = TwitchOAuthManager(self.client_id, 'broadcaster').get_identity()
            broadcaster_id = broadcaster.get('id')
            if not broadcaster_id:
                raise RuntimeError('Identité du diffuseur indisponible pour les badges.')
            definitions = self._definitions(token, str(broadcaster_id))
            if self._stop:
                return
            while not self._stop:
                try:
                    key = self._requests.get(timeout=0.5)
                except Empty:
                    continue
                if key is None or self._stop:
                    break
                url = definitions.get(key)
                if not url:
                    continue
                try:
                    response = requests.get(url, timeout=8)
                    response.raise_for_status()
                    if len(response.content) <= 100_000:
                        self.badge_ready.emit(key, response.content)
                except requests.RequestException as exc:
                    self.error_occurred.emit(f'Image du badge {key} indisponible : {exc}')
        except Exception as exc:
            if not self._stop:
                self.error_occurred.emit(str(exc))
