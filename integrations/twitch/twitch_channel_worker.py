"""One-shot Twitch channel reader/editor, never performs HTTP on the UI thread."""
import requests
from PySide6.QtCore import QThread, Signal
from integrations.twitch.oauth_manager import TwitchOAuthManager

BASE = 'https://api.twitch.tv/helix'

class TwitchChannelWorker(QThread):
    succeeded = Signal(str, object)
    failed = Signal(str, str)

    def __init__(self, client_id, operation, payload=None, parent=None):
        super().__init__(parent)
        self.client_id = client_id
        self.operation = operation
        self.payload = payload or {}

    def run(self):
        try:
            oauth = TwitchOAuthManager(self.client_id, 'broadcaster')
            identity = oauth.get_identity()
            user_id = identity.get('id')
            if not user_id:
                raise RuntimeError('Identifiant Twitch introuvable.')
            token = oauth.get_valid_access_token()
            def request(token):
                headers = {'Client-Id': self.client_id, 'Authorization': f'Bearer {token}'}
                if self.operation == 'read':
                    return requests.get(f'{BASE}/channels', headers=headers,
                                        params={'broadcaster_id': user_id}, timeout=(5, 12))
                if self.operation == 'search':
                    return requests.get(f'{BASE}/search/categories', headers=headers,
                                        params={'query': self.payload['query'], 'first': 30}, timeout=(5, 12))
                if self.operation == 'update':
                    return requests.patch(f'{BASE}/channels', headers=headers,
                                          params={'broadcaster_id': user_id}, json=self.payload, timeout=(5, 12))
                raise ValueError('Opération inconnue.')
            response = request(token)
            if response.status_code == 401:
                token = oauth.refresh_access_token(rejected_token=token)
                response = request(token)
            response.raise_for_status()
            if self.operation == 'update':
                data = {}
            else:
                data = response.json().get('data') or []
                if self.operation == 'read':
                    data = data[0] if data else {}
            self.succeeded.emit(self.operation, data)
        except Exception as exc:
            self.failed.emit(self.operation, str(exc))
