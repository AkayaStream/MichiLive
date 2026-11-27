"""Actions Helix Twitch exécutées hors du thread de l'interface."""
import requests
from PySide6.QtCore import QThread, Signal
from integrations.twitch.oauth_manager import TwitchOAuthManager


class TwitchShoutoutWorker(QThread):
    succeeded = Signal(str)
    failed = Signal(str)

    def __init__(self, client_id, username, parent=None):
        super().__init__(parent)
        self.client_id = client_id
        self.username = username

    def run(self):
        try:
            oauth = TwitchOAuthManager(self.client_id, 'broadcaster')
            identity = oauth.get_identity()
            broadcaster_id = str(identity.get('id') or '')
            if not broadcaster_id:
                raise RuntimeError('Compte diffuseur non identifié.')
            if 'moderator:manage:shoutouts' not in (identity.get('scopes') or []):
                raise RuntimeError('Autorisation moderator:manage:shoutouts absente. Reconnecte Akaya.')
            token = oauth.get_valid_access_token()
            headers = {'Client-Id': self.client_id, 'Authorization': f'Bearer {token}'}
            response = requests.get(
                'https://api.twitch.tv/helix/users',
                headers=headers, params={'login': self.username}, timeout=15,
            )
            self._check(response, 'Recherche du streamer')
            users = response.json().get('data') or []
            if not users:
                raise RuntimeError(f'Compte Twitch introuvable : {self.username}')
            target = users[0]
            if str(target['id']) == broadcaster_id:
                raise RuntimeError('Impossible de faire un shoutout à sa propre chaîne.')
            response = requests.post(
                'https://api.twitch.tv/helix/chat/shoutouts',
                headers=headers,
                params={
                    'from_broadcaster_id': broadcaster_id,
                    'to_broadcaster_id': str(target['id']),
                    'moderator_id': broadcaster_id,
                }, timeout=15,
            )
            self._check(response, 'Shoutout')
            self.succeeded.emit(str(target.get('display_name') or self.username))
        except Exception as exc:
            self.failed.emit(str(exc))

    @staticmethod
    def _check(response, action):
        if 200 <= response.status_code < 300:
            return
        try:
            detail = response.json().get('message') or response.text
        except ValueError:
            detail = response.text
        raise RuntimeError(f'{action} refusé (HTTP {response.status_code}) : {str(detail)[:300]}')
