"""Shared Twitch chat sender for manual messages and future commands.

Network calls must run outside the Qt GUI thread.
"""
from threading import RLock
import requests

from integrations.twitch.oauth_manager import TwitchOAuthManager

SEND_URL = "https://api.twitch.tv/helix/chat/messages"


class TwitchSendService:
    def __init__(self, client_id):
        self.client_id = client_id
        self._lock = RLock()
        self._bot_oauth = TwitchOAuthManager(client_id, "bot")
        self._broadcaster_oauth = TwitchOAuthManager(client_id, "broadcaster")
        self._bot_id = None
        self._broadcaster_id = None
        self._token = None

    def invalidate(self):
        """Call after reconnecting/changing either Twitch account."""
        with self._lock:
            self._bot_id = None
            self._broadcaster_id = None
            self._token = None

    def _initialize(self):
        if self._bot_id and self._broadcaster_id and self._token:
            return
        bot = self._bot_oauth.get_identity()
        broadcaster = self._broadcaster_oauth.get_identity()
        if "user:write:chat" not in bot.get("scopes", []):
            raise RuntimeError("Le compte bot doit autoriser user:write:chat.")
        if not bot.get("id") or not broadcaster.get("id"):
            raise RuntimeError("Identité Twitch incomplète : reconnecte les deux comptes.")
        self._bot_id = str(bot["id"])
        self._broadcaster_id = str(broadcaster["id"])
        self._token = self._bot_oauth.get_access_token()
        if not self._token:
            self._token = self._bot_oauth.get_valid_access_token()

    def _post(self, message):
        return requests.post(
            SEND_URL,
            headers={
                "Client-Id": self.client_id,
                "Authorization": f"Bearer {self._token}",
            },
            json={
                "broadcaster_id": self._broadcaster_id,
                "sender_id": self._bot_id,
                "message": message,
            },
            timeout=(5, 10),
        )

    def send(self, message):
        message = str(message).strip()
        if not message:
            raise ValueError("Le message est vide.")
        if len(message.encode("utf-8")) > 500:
            raise ValueError("Le message dépasse 500 octets UTF-8.")

        # Serialize sends and refreshes: shared credentials remain consistent.
        with self._lock:
            self._initialize()
            response = self._post(message)
            if response.status_code == 401:
                # Refresh only when Twitch rejects the cached token.
                self._token = self._bot_oauth.refresh_access_token()
                response = self._post(message)
            if response.status_code != 200:
                try:
                    detail = response.json().get("message", response.text)
                except ValueError:
                    detail = response.text
                raise RuntimeError(
                    f"Envoi Twitch refusé (HTTP {response.status_code}) : {str(detail)[:250]}"
                )
            data = response.json().get("data") or []
            if not data or not data[0].get("is_sent", False):
                reason = (data[0].get("drop_reason") or {}) if data else {}
                raise RuntimeError(
                    str(reason.get("message") or reason.get("code") or "Message non envoyé.")
                )
            return message


_services = {}
_services_lock = RLock()


def get_twitch_send_service(client_id):
    """Return the same sender to the chat UI and future command handlers."""
    with _services_lock:
        if client_id not in _services:
            _services[client_id] = TwitchSendService(client_id)
        return _services[client_id]
