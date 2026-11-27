"""Dedicated broadcaster EventSub WebSocket for channel indicators."""
from collections import OrderedDict
import json
import time
from datetime import datetime
import requests
from PySide6.QtCore import QThread, Signal
from core.diagnostic_manager import get_logger
from integrations.twitch.oauth_manager import TwitchOAuthManager
from integrations.twitch.twitch_chat_worker import WS_URL, SUB_URL


class TwitchEventWorker(QThread):
    event_received = Signal(dict)
    status_changed = Signal(str)
    error_occurred = Signal(str)

    def __init__(self, client_id, parent=None):
        super().__init__(parent)
        self.client_id = client_id
        self._socket = None
        self._stop = False
        self._seen_notifications = OrderedDict()
        self.log = get_logger('worker.event')

    def stop(self):
        self._stop = True
        self.log.info('EventWorker demande arret (non bloquant)')
        ws = self._socket
        if ws is not None:
            try:
                ws.abort()  # Interrupt a blocking recv without waiting for close handshake.
            except Exception as exc:
                self.log.warning('Interruption WebSocket impossible : %s', type(exc).__name__)

    def _subscribe(self, session_id, token, event_type, version, condition):
        response = requests.post(
            SUB_URL,
            headers={'Client-Id': self.client_id, 'Authorization': f'Bearer {token}'},
            json={
                'type': event_type, 'version': version, 'condition': condition,
                'transport': {'method': 'websocket', 'session_id': session_id},
            },
            timeout=15,
        )
        if response.status_code != 202:
            try:
                detail = response.json().get('message', response.text)
            except ValueError:
                detail = response.text
            raise RuntimeError(f'{event_type} refusé (HTTP {response.status_code}) : {str(detail)[:350]}')

    def _subscribe_indicators(self, session_id, broadcaster_oauth, broadcaster):
        scopes = set(broadcaster.get('scopes') or [])
        broadcaster_id = str(broadcaster['id'])
        specs = [
            ('channel.follow', '2',
             {'broadcaster_user_id': broadcaster_id, 'moderator_user_id': broadcaster_id},
             'moderator:read:followers'),
            ('channel.subscribe', '1',
             {'broadcaster_user_id': broadcaster_id},
             'channel:read:subscriptions'),
            ('channel.subscription.gift', '1',
             {'broadcaster_user_id': broadcaster_id},
             'channel:read:subscriptions'),
            ('channel.subscription.message', '1',
             {'broadcaster_user_id': broadcaster_id},
             'channel:read:subscriptions'),
            ('channel.cheer', '1',
             {'broadcaster_user_id': broadcaster_id}, 'bits:read'),
            ('channel.raid', '1',
             {'to_broadcaster_user_id': broadcaster_id}, None),
            ('channel.channel_points_custom_reward_redemption.add', '1',
             {'broadcaster_user_id': broadcaster_id},
             'channel:read:redemptions'),
        ]
        token = broadcaster_oauth.get_valid_access_token()
        for event_type, version, condition, required_scope in specs:
            if self._stop:
                return
            if required_scope and required_scope not in scopes and not (
                required_scope == 'channel:read:redemptions'
                and 'channel:manage:redemptions' in scopes
            ):
                self.error_occurred.emit(
                    f'Indicateur {event_type} inactif : autorisation '
                    f'{required_scope} manquante sur le compte diffuseur. '
                    'Reconnecte le compte diffuseur dans les paramètres Twitch.'
                )
                continue
            try:
                self._subscribe(session_id, token, event_type, version, condition)
                self.log.info('Abonnement EventSub %s : HTTP=202', event_type)
            except Exception as exc:
                self.error_occurred.emit(f'Indicateur {event_type} : {exc}')

    def _accept_notification(self, message_id):
        if not message_id:
            return True
        if message_id in self._seen_notifications:
            return False
        self._seen_notifications[message_id] = None
        if len(self._seen_notifications) > 2048:
            self._seen_notifications.popitem(last=False)
        return True

    def _handle_indicator(self, event_type, event, metadata=None):
        metadata = metadata or {}
        mapping = {
            'channel.follow': 'follow',
            'channel.subscribe': 'sub',
            'channel.subscription.gift': 'gift_sub',
            'channel.raid': 'raid',
            'channel.subscription.message': 'resub',
            'channel.cheer': 'bits',
        }
        indicator = mapping.get(event_type)
        if indicator is None:
            return
        if event_type == 'channel.subscribe' and event.get('is_gift'):
            return
        user = (event.get('user_name') or event.get('from_broadcaster_user_name')
                or event.get('user_login') or 'Anonyme')
        if event.get('is_anonymous'):
            user = 'Anonyme'
        if event_type == 'channel.subscription.gift':
            user = 'Anonyme' if event.get('is_anonymous') else user
            total = event.get('total')
            description = f'Gift Sub : {user}' + (f' ({total} cadeau(x))' if total is not None else '')
        elif indicator == 'bits':
            description = f'Bits : {user} ({event.get("bits", 0)})'
        elif indicator == 'resub':
            description = f'Renouvellement : {user}'
        elif event_type == 'channel.raid':
            count = event.get('viewers')
            description = f'Raid de {user}' + (f' ({count} viewers)' if count is not None else '')
        elif event_type == 'channel.follow':
            description = f'Nouveau follow : {user}'
        else:
            description = f'Abonnement : {user}'
        if indicator in ('follow', 'sub', 'gift_sub', 'resub', 'bits'):
            self.log.info('Evenement Twitch recu : %s', indicator)
        self.event_received.emit({
            'type': indicator,
            'event_id': metadata.get('message_id'),
            'is_anonymous': bool(event.get('is_anonymous')),
            'bits': event.get('bits') if indicator == 'bits' else None,
            'months': event.get('cumulative_months') if indicator == 'resub' else None,
            'description': description,
            'user': user,
            'count': (event.get('total') if indicator == 'gift_sub'
                      else event.get('viewers') if indicator == 'raid' else event.get('user_id')),
            'tier': event.get('tier') if indicator in ('sub', 'resub', 'gift_sub') else None,
            'timestamp': datetime.now().astimezone().isoformat(),
            'user_id': (
                event.get('from_broadcaster_user_id')
                if indicator == 'raid' else None
            ),
        })

    def _handle_redemption(self, event):
        reward = event.get('reward') or {}
        self.log.info('Recompense EventSub recue : reward_id=%s redemption_id=%s',
                      reward.get('id'), event.get('id'))
        self.event_received.emit({
            'type': 'channel_points_redemption',
            'description': f"Récompense : {reward.get('title', 'Inconnue')}",
            'user': event.get('user_name') or event.get('user_login') or 'Anonyme',
            'user_id': event.get('user_id'),
            'reward_id': reward.get('id'),
            'reward_title': reward.get('title'),
            'reward_cost': reward.get('cost'),
            'redemption_id': event.get('id'),
            'user_input': event.get('user_input') or '',
            'status': event.get('status'),
            'timestamp': event.get('redeemed_at') or datetime.now().astimezone().isoformat(),
        })

    def run(self):
        try:
            from websocket import create_connection, WebSocketTimeoutException
        except ImportError:
            self.error_occurred.emit('Bibliothèque manquante : python -m pip install websocket-client')
            self.status_changed.emit('Erreur')
            return

        self.log.info('EventWorker demarre')
        delay = 2
        reconnect_url = None
        transferring = False
        try:
            while not self._stop:
                try:
                    broadcaster_oauth = TwitchOAuthManager(self.client_id, 'broadcaster')
                    if not broadcaster_oauth.has_saved_credentials():
                        for _ in range(30):
                            if self._stop:
                                break
                            self.msleep(100)
                        continue
                    self.status_changed.emit('Connexion...')
                    broadcaster = broadcaster_oauth.get_identity()
                    if self._stop:
                        break
                    if not broadcaster.get('id'):
                        raise RuntimeError('Identité du diffuseur incomplète.')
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
                                self._subscribe_indicators(session_id, broadcaster_oauth, broadcaster)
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
                            if not self._accept_notification(metadata.get('message_id')):
                                continue
                            subscription_type = metadata.get('subscription_type')
                            event = payload.get('event') or {}
                            if subscription_type == 'channel.channel_points_custom_reward_redemption.add':
                                self._handle_redemption(event)
                            else:
                                self._handle_indicator(subscription_type, event, metadata)
                        elif kind == 'revocation':
                            revoked = (payload.get('subscription') or {}).get('type', '?')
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
                    self.error_occurred.emit(str(exc))
                    self.status_changed.emit('Reconnexion...')
                    reconnect_url = None
                    transferring = False
                finally:
                    ws = self._socket
                    self._socket = None
                    if ws is not None:
                        started = time.monotonic()
                        try:
                            ws.close(timeout=0)
                        except Exception:
                            pass
                        self.log.info('Fermeture WebSocket en %.3f s', time.monotonic() - started)
                for _ in range(delay * 10):
                    if self._stop:
                        break
                    self.msleep(100)
                delay = min(delay * 2, 30)
        finally:
            self.status_changed.emit('Déconnecté')
            self.log.info('EventWorker termine')
