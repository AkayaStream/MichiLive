"""EventSub WebSocket for bot chat only, with responsive shutdown diagnostics."""
import json
import time
import requests
from PySide6.QtCore import QThread, Signal
from integrations.twitch.oauth_manager import TwitchOAuthManager, SERVICE_NAME
import keyring
from core.diagnostic_manager import get_logger

WS_URL = 'wss://eventsub.wss.twitch.tv/ws'
SUB_URL = 'https://api.twitch.tv/helix/eventsub/subscriptions'


class TwitchChatWorker(QThread):
    message_received = Signal(dict)
    status_changed = Signal(str)
    error_occurred = Signal(str)

    def __init__(self, client_id, parent=None):
        super().__init__(parent)
        self.client_id = client_id
        self._socket = None
        self._stop = False
        self.log = get_logger('worker.chat')

    def stop(self):
        """Request a cooperative stop; do not block the GUI closing a socket."""
        self._stop = True
        self.log.info('ChatWorker demande arret (non bloquant)')

    def _close_socket(self, ws):
        if ws is None:
            return
        started = time.monotonic()
        try:
            # websocket-client's default close timeout can wait ~3 seconds.
            # During shutdown/reconnect we do not need the close handshake.
            ws.close(timeout=0)
        except Exception as exc:
            self.log.warning('Fermeture WebSocket : %s', type(exc).__name__)
        finally:
            self.log.info('Fermeture WebSocket en %.3f s', time.monotonic() - started)
            if self._socket is ws:
                self._socket = None

    def _subscribe(self, session_id, token, event_type, version, condition):
        payload = {
            'type': event_type,
            'version': version,
            'condition': condition,
            'transport': {'method': 'websocket', 'session_id': session_id},
        }
        response = requests.post(
            SUB_URL,
            headers={'Client-Id': self.client_id, 'Authorization': f'Bearer {token}'},
            json=payload,
            timeout=15,
        )
        if response.status_code != 202:
            try:
                detail = response.json().get('message', response.text)
            except ValueError:
                detail = response.text
            raise RuntimeError(
                f'{event_type} refusé (HTTP {response.status_code}) : {str(detail)[:350]}'
            )
        self.log.info('Abonnement EventSub %s : HTTP=%s', event_type, response.status_code)

    def run(self):
        started = time.monotonic()
        self.log.info('ChatWorker demarre')
        try:
            from websocket import create_connection, WebSocketTimeoutException
        except ImportError:
            self.error_occurred.emit('Bibliothèque manquante : python -m pip install websocket-client')
            self.status_changed.emit('Erreur')
            return

        delay = 2
        reconnect_url = None
        transferring = False
        try:
            while not self._stop:
                ws = None
                try:
                    # Sans les deux comptes, attendre une authentification au lieu
                    # de générer une erreur et une reconnexion en boucle.
                    bot_present = bool(keyring.get_password(SERVICE_NAME, 'bot_access_token') or
                                       keyring.get_password(SERVICE_NAME, 'bot_refresh_token'))
                    broadcaster_present = bool(keyring.get_password(SERVICE_NAME, 'broadcaster_access_token') or
                                               keyring.get_password(SERVICE_NAME, 'broadcaster_refresh_token') or
                                               keyring.get_password(SERVICE_NAME, 'access_token') or
                                               keyring.get_password(SERVICE_NAME, 'refresh_token'))
                    if not (bot_present and broadcaster_present):
                        self.status_changed.emit('Déconnecté')
                        delay = 2
                        for _ in range(30):
                            if self._stop:
                                break
                            self.msleep(100)
                        continue
                    self.status_changed.emit('Connexion...')
                    bot_oauth = TwitchOAuthManager(self.client_id, 'bot')
                    bot = bot_oauth.get_identity()
                    if self._stop:
                        break
                    broadcaster = TwitchOAuthManager(self.client_id, 'broadcaster').get_identity()
                    if self._stop:
                        break
                    if 'user:read:chat' not in bot.get('scopes', []):
                        raise RuntimeError('Le compte bot doit autoriser user:read:chat.')
                    if not bot.get('id') or not broadcaster.get('id'):
                        raise RuntimeError('Identité Twitch incomplète : reconnecte les comptes.')
                    token = bot_oauth.get_valid_access_token()
                    if self._stop:
                        break
                    ws = create_connection(reconnect_url or WS_URL, timeout=12)
                    self._socket = ws
                    ws.settimeout(0.5)
                    welcomed = False
                    transferred_this_connection = transferring
                    transferring = False
                    reconnect_url = None
                    while not self._stop:
                        try:
                            raw = ws.recv()
                        except WebSocketTimeoutException:
                            continue
                        if not raw:
                            break
                        data = json.loads(raw)
                        metadata = data.get('metadata') or {}
                        payload = data.get('payload') or {}
                        kind = metadata.get('message_type')
                        if kind == 'session_welcome':
                            session_id = (payload.get('session') or {}).get('id')
                            if not session_id:
                                raise RuntimeError('Session EventSub sans identifiant.')
                            if not transferred_this_connection:
                                condition = {
                                    'broadcaster_user_id': str(broadcaster['id']),
                                    'user_id': str(bot['id']),
                                }
                                self._subscribe(session_id, token, 'channel.chat.message', '1', condition)
                                if self._stop:
                                    break
                                self._subscribe(session_id, token, 'channel.chat.notification', '1', condition)
                                if self._stop:
                                    break
                            welcomed = True
                            delay = 2
                            self.status_changed.emit('Connecté')
                        elif kind == 'session_reconnect':
                            url = (payload.get('session') or {}).get('reconnect_url')
                            if url:
                                reconnect_url = url
                                transferring = True
                                break
                        elif kind == 'notification':
                            subscription_type = metadata.get('subscription_type')
                            event = payload.get('event') or {}
                            if subscription_type == 'channel.chat.notification':
                                if event.get('notice_type') == 'announcement':
                                    message = event.get('message') or {}
                                    announcement = event.get('announcement') or {}
                                    self.message_received.emit({
                                        'platform': 'twitch',
                                        'id': event.get('message_id', ''),
                                        'user': event.get('chatter_user_name') or event.get('chatter_user_login') or '?',
                                        'color': event.get('color') or '#BBA1F0',
                                        'text': message.get('text') or '',
                                        'timestamp': metadata.get('message_timestamp', ''),
                                        'badges': event.get('badges') or [],
                                        'message_type': 'announcement',
                                        'announcement_color': announcement.get('color') or 'PRIMARY',
                                        'fragments': message.get('fragments') or [],
                                    })
                            if subscription_type == 'channel.chat.message':
                                message = event.get('message') or {}
                                raw_text = message.get('text') or ''
                                is_action = raw_text.startswith('\x01ACTION ') and raw_text.endswith('\x01')
                                if is_action:
                                    raw_text = raw_text[len('\x01ACTION '):-1]
                                self.message_received.emit({
                                    'platform': 'twitch',
                                    'id': event.get('message_id', ''),
                                    'user': event.get('chatter_user_name') or event.get('chatter_user_login') or '?',
                                    'color': event.get('color') or '#BBA1F0',
                                    'text': raw_text,
                                    'timestamp': metadata.get('message_timestamp', ''),
                                    'badges': event.get('badges') or [],
                                    'message_type': 'action' if is_action else (event.get('message_type') or 'text'),
                                    'first_message': bool(event.get('first_message', False)),
                                    'fragments': message.get('fragments') or [],
                                })
                        elif kind == 'revocation':
                            revoked = (payload.get('subscription') or {}).get('type', '?')
                            if revoked == 'channel.chat.message':
                                raise RuntimeError('Twitch a révoqué l’abonnement au chat.')
                            self.error_occurred.emit(f'Twitch a révoqué l’abonnement {revoked}.')
                    if self._stop:
                        break
                    if reconnect_url:
                        continue
                    if not welcomed:
                        raise RuntimeError('Connexion EventSub interrompue avant confirmation.')
                    self.status_changed.emit('Reconnexion...')
                except Exception as exc:
                    if self._stop:
                        break
                    self.log.warning('ChatWorker reconnexion : %s', type(exc).__name__)
                    self.error_occurred.emit(str(exc))
                    self.status_changed.emit('Reconnexion...')
                    reconnect_url = None
                    transferring = False
                finally:
                    self._close_socket(ws)
                for _ in range(delay * 10):
                    if self._stop:
                        break
                    self.msleep(100)
                delay = min(delay * 2, 30)
        finally:
            self.status_changed.emit('Déconnecté')
            self.log.info('ChatWorker termine apres %.3f s de fonctionnement', time.monotonic() - started)
