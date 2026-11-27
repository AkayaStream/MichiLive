"""Création de sondages Twitch Helix hors du thread de l'interface."""
import requests
from PySide6.QtCore import QThread, Signal
from integrations.twitch.oauth_manager import TwitchOAuthManager


class TwitchPollWorker(QThread):
    succeeded = Signal(dict)
    failed = Signal(str)

    def __init__(self, client_id, question, choices, duration, parent=None):
        super().__init__(parent)
        self.client_id = client_id
        self.question = str(question).strip()
        self.choices = [str(choice).strip() for choice in choices]
        self.duration = duration

    def run(self):
        try:
            self._validate_input()
            oauth = TwitchOAuthManager(self.client_id, 'broadcaster')
            identity = oauth.get_identity()
            broadcaster_id = str(identity.get('id') or '')
            if not broadcaster_id:
                raise RuntimeError('Compte diffuseur non identifié.')
            if 'channel:manage:polls' not in (identity.get('scopes') or []):
                raise RuntimeError('Autorisation channel:manage:polls absente. Reconnecte Akaya.')

            token = oauth.get_valid_access_token()
            response = requests.post(
                'https://api.twitch.tv/helix/polls',
                headers={
                    'Client-Id': self.client_id,
                    'Authorization': f'Bearer {token}',
                    'Content-Type': 'application/json',
                },
                json={
                    'broadcaster_id': broadcaster_id,
                    'title': self.question,
                    'choices': [{'title': choice} for choice in self.choices],
                    'duration': self.duration,
                },
                timeout=15,
            )
            self._check(response)
            polls = response.json().get('data') or []
            if not polls:
                raise RuntimeError('Twitch a répondu sans données de sondage.')
            self.succeeded.emit(polls[0])
        except Exception as exc:
            self.failed.emit(str(exc))

    def _validate_input(self):
        if not 1 <= len(self.question) <= 60:
            raise ValueError('La question doit contenir entre 1 et 60 caractères.')
        if not 2 <= len(self.choices) <= 5:
            raise ValueError('Un sondage doit proposer entre 2 et 5 réponses.')
        if any(not 1 <= len(choice) <= 25 for choice in self.choices):
            raise ValueError('Chaque réponse doit contenir entre 1 et 25 caractères.')
        if type(self.duration) is not int or not 15 <= self.duration <= 1800:
            raise ValueError('La durée doit être comprise entre 15 et 1 800 secondes.')

    @staticmethod
    def _check(response):
        if 200 <= response.status_code < 300:
            return
        try:
            detail = response.json().get('message') or response.text
        except ValueError:
            detail = response.text
        raise RuntimeError(f'Sondage refusé (HTTP {response.status_code}) : {str(detail)[:300]}')
