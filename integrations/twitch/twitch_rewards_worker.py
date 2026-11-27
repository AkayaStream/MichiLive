"""Récupération asynchrone des récompenses personnalisées Twitch."""
import requests
from PySide6.QtCore import QThread, Signal
from integrations.twitch.oauth_manager import TwitchOAuthManager


class TwitchRewardsWorker(QThread):
    succeeded = Signal(list)
    failed = Signal(str)

    def __init__(self, client_id, parent=None):
        super().__init__(parent)
        self.client_id = client_id

    def run(self):
        try:
            oauth = TwitchOAuthManager(self.client_id, 'broadcaster')
            identity = oauth.get_identity()
            broadcaster_id = str(identity.get('id') or '')
            if not broadcaster_id:
                raise RuntimeError('Identifiant de chaîne Twitch indisponible.')
            token = oauth.get_valid_access_token()
            response = requests.get(
                'https://api.twitch.tv/helix/channel_points/custom_rewards',
                headers={'Client-ID': self.client_id, 'Authorization': f'Bearer {token}'},
                params={'broadcaster_id': broadcaster_id, 'only_manageable_rewards': 'false'},
                timeout=20,
            )
            response.raise_for_status()
            rewards = response.json().get('data', [])
            if not isinstance(rewards, list):
                raise ValueError('Réponse Twitch inattendue.')
            self.succeeded.emit([
                {'id': str(r['id']), 'title': str(r.get('title') or ''),
                 'cost': int(r.get('cost') or 0), 'enabled': bool(r.get('is_enabled', True))}
                for r in rewards if isinstance(r, dict) and r.get('id')
            ])
        except (requests.RequestException, RuntimeError, ValueError, KeyError, TypeError) as exc:
            self.failed.emit(f'Impossible de récupérer les récompenses Twitch : {exc}')
