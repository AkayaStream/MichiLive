"""Service Twitch indépendant des fenêtres : réception EventSub et commandes."""
import time
import json
from pathlib import Path
from PySide6.QtCore import QStandardPaths
from PySide6.QtCore import QObject, Signal
from core.command_engine import CommandEngine
from core.event_reactions import EventReactions
from core.diagnostic_manager import get_logger
from integrations.twitch.twitch_chat_worker import TwitchChatWorker
from integrations.twitch.twitch_event_worker import TwitchEventWorker
from integrations.twitch.twitch_stream_worker import TwitchStreamWorker
from integrations.twitch.twitch_action_worker import TwitchShoutoutWorker
from integrations.twitch.twitch_poll_worker import TwitchPollWorker
from integrations.twitch.twitch_rewards_worker import TwitchRewardsWorker
from integrations.twitch.twitch_channel_worker import TwitchChannelWorker


class TwitchService(QObject):
    message_received = Signal(dict)
    event_received = Signal(dict)
    status_changed = Signal(str)
    error_occurred = Signal(str)
    command_error = Signal(str)
    stream_updated = Signal(dict)
    log_received = Signal(dict)
    rewards_loaded = Signal(list)
    rewards_failed = Signal(str)
    channel_loaded = Signal(dict)
    channel_categories = Signal(str, list)
    channel_saved = Signal()
    channel_failed = Signal(str, str)

    def __init__(self, client_id, parent=None):
        super().__init__(parent)
        self.client_id = client_id
        self.command_engine = CommandEngine(client_id)
        self.worker = None
        self.event_worker = None
        self.stream_worker = None
        self.poll_worker = None
        self.rewards_worker = None
        self.channel_worker = None
        self._channel_pending = None
        self.stream_data = {'is_live': None, 'viewers': None, 'started_at': None}
        self.closing = False
        self._restart_pending = False
        self.status = 'Déconnecté'
        self.shutdown_log = get_logger('shutdown')
        self.error_occurred.connect(lambda msg: self.log('ERROR', 'Twitch', msg))
        self.command_error.connect(lambda msg: self.log('ERROR', 'Commande', msg))
        self.status_changed.connect(self._log_status)
        self.shoutout_worker = None
        self.raid_settings = {
            "enabled": False,
            "minimum": 1,
            "welcome_enabled": False,
            "welcome_text": "",
        }
        self.recent_raids = {}
        self.reward_reactions_path = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)) / "reward_reactions.json"
        self.reward_reactions = self.load_reward_reactions()
        self.recent_redemptions = {}
        self.event_reactions = EventReactions(self.reward_reactions_path.with_name("event_reactions.json"), self.log)
        

    def log(self, level, source, message):
        self.log_received.emit({'level': level, 'source': source, 'message': str(message)})

    def _log_status(self, status):
        level = 'WARNING' if status in ('Reconnexion...', 'Erreur') else 'INFO'
        self.log(level, 'Chat Twitch', status)

    def start(self):
        if self.closing:
            return
        if self.stream_worker is None:
            self.stream_worker = TwitchStreamWorker(self.client_id)
            self.stream_worker.stream_updated.connect(self._on_stream_updated)
            self.stream_worker.error_occurred.connect(self.error_occurred.emit)
            self.stream_worker.start()
        if self.event_worker is None:
            event_worker = TwitchEventWorker(self.client_id)
            self.event_worker = event_worker
            event_worker.event_received.connect(self.event_received.emit)
            event_worker.event_received.connect(self.handle_raid_event)
            event_worker.event_received.connect(self.handle_reward_event)
            event_worker.event_received.connect(self.handle_event_reaction)
            event_worker.error_occurred.connect(self.error_occurred.emit)
            event_worker.finished.connect(self._on_event_finished)
            event_worker.start()
        if self.worker is not None:
            return
        worker = TwitchChatWorker(self.client_id)
        self.worker = worker
        worker.message_received.connect(self.message_received.emit)
        worker.message_received.connect(self.command_engine.on_message)
        worker.status_changed.connect(self._on_status)
        worker.error_occurred.connect(self.error_occurred.emit)
        worker.finished.connect(self._on_finished)
        worker.start()

    def set_raid_settings(self, settings):
        """Met à jour les préférences de raid."""
        self.raid_settings = dict(settings)


    def handle_raid_event(self, event):
        """Traite les raids Twitch éligibles."""
        if self.closing or event.get("type") != "raid":
            return

        settings = self.raid_settings

        if not settings.get("enabled", False):
            return

        username = str(event.get("user") or "").strip()
        viewers = event.get("count")

        if not username or type(viewers) is not int:
            return

        if viewers < settings.get("minimum", 1):
            return

        # Protection contre les événements en double.
        now = time.monotonic()
        key = str(event.get("user_id") or username).lower()

        self.recent_raids = {
            user: timestamp
            for user, timestamp in self.recent_raids.items()
            if now - timestamp < 300
        }

        if key in self.recent_raids:
            self.log(
                "INFO", "Raid",
                f"Raid déjà traité : {username}"
            )
            return

        self.recent_raids[key] = now

        self.log(
            "INFO", "Raid",
            f"Raid éligible : {username} ({viewers} viewers)"
        )

        # Shoutout officiel par Akaya.
        self.send_shoutout(username)

        # Message indépendant envoyé par Maya.
        if settings.get("welcome_enabled", False):
            template = settings.get("welcome_text", "")

            message = (
                template.replace("{user}", username)
                        .replace("{viewers}", str(viewers))
            )

            self.command_engine.send_automatic_message(
                "raid_welcome", message
            )    

    def load_reward_reactions(self):
        """Read locally configured reactions; no network requests."""
        try:
            data = json.loads(self.reward_reactions_path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as exc:
            self.log('WARNING', 'Récompenses', f'Configuration illisible : {exc}')
            return {}
        if not isinstance(data, dict):
            return {}
        return {
            reward_id: {'enabled': item.get('enabled') is True,
                        'message': item.get('message', '')}
            for reward_id, item in data.items()
            if isinstance(reward_id, str) and isinstance(item, dict)
            and isinstance(item.get('message', ''), str)
        }

    def set_reward_reactions(self, reactions):
        """Update in-memory configuration after the UI has saved it."""
        if isinstance(reactions, dict):
            self.reward_reactions = reactions.copy()

    def handle_reward_event(self, event):
        """Send Maya's configured chat reaction on a redemption event."""
        if self.closing or event.get('type') != 'channel_points_redemption':
            return
        reward_id = str(event.get('reward_id') or '')
        rule = self.reward_reactions.get(reward_id)
        if not isinstance(rule, dict) or rule.get('enabled') is not True:
            return
        template = rule.get('message', '')
        if not isinstance(template, str) or not template.strip():
            return
        redemption_id = str(event.get('redemption_id') or '')
        now = time.monotonic()
        self.recent_redemptions = {
            key: timestamp for key, timestamp in self.recent_redemptions.items()
            if now - timestamp < 600
        }
        if redemption_id and redemption_id in self.recent_redemptions:
            return
        user = str(event.get('user') or 'Viewer')
        title = str(event.get('reward_title') or 'Récompense')
        cost = str(event.get('reward_cost') or 0)
        message = (template.replace('{user}', user)
                           .replace('{reward}', title)
                           .replace('{cost}', cost))
        if not message.strip() or len(message.encode('utf-8')) > 500:
            self.log('WARNING', 'Récompenses', 'Message vide ou supérieur à 500 octets UTF-8.')
            return
        if self.command_engine.send_automatic_message(f'reward:{reward_id}', message):
            if redemption_id:
                self.recent_redemptions[redemption_id] = now
            self.log('INFO', 'Récompenses', f'Réaction mise en file : {title}')
        else:
            self.log('WARNING', 'Récompenses', 'Impossible de mettre la réaction en file.')

    def set_event_reactions(self, reactions):
        self.event_reactions.save(reactions)

    def handle_event_reaction(self, event):
        if not self.closing:
            self.event_reactions.handle(event, self.status == "Connecté",
                                        self.command_engine.send_automatic_message)

    def fetch_rewards(self):
        if self.closing or self.rewards_worker is not None:
            return
        worker = TwitchRewardsWorker(self.client_id, self)
        self.rewards_worker = worker
        worker.succeeded.connect(self.rewards_loaded.emit)
        worker.failed.connect(self.rewards_failed.emit)
        worker.failed.connect(lambda error: self.log('ERROR', 'Récompenses', error))
        worker.finished.connect(self._on_rewards_finished)
        worker.start()

    def _on_rewards_finished(self):
        worker = self.rewards_worker
        self.rewards_worker = None
        if worker is not None:
            worker.deleteLater()

    def fetch_channel(self):
        self._channel_request('read')

    def search_channel_categories(self, query):
        self._channel_request('search', {'query': query})

    def update_channel(self, payload):
        self._channel_request('update', payload)

    def _channel_request(self, operation, payload=None):
        if self.closing:
            return
        # Search requests may be replaced; updates must never be discarded.
        if self.channel_worker is not None:
            if operation == 'search':
                self._channel_pending = (operation, payload)
            elif operation == 'update':
                self._channel_pending = (operation, payload)
            return
        if operation == 'search':
            self._channel_search_query = payload['query']
        worker = TwitchChannelWorker(self.client_id, operation, payload, self)
        self.channel_worker = worker
        worker.succeeded.connect(self._on_channel_success)
        worker.failed.connect(self._on_channel_failure)
        worker.finished.connect(self._on_channel_finished)
        worker.start()

    def _on_channel_success(self, operation, data):
        if operation == 'read':
            self.channel_loaded.emit(data)
        elif operation == 'search':
            self.channel_categories.emit(self._channel_search_query, data)
        elif operation == 'update':
            self.log('INFO', 'Chaîne Twitch', 'Titre et catégorie mis à jour.')
            self.channel_saved.emit()

    def _on_channel_failure(self, operation, message):
        self.log('ERROR', 'Chaîne Twitch', message)
        self.channel_failed.emit(operation, message)

    def _on_channel_finished(self):
        worker = self.channel_worker
        self.channel_worker = None
        if worker is not None:
            worker.deleteLater()
        pending = self._channel_pending
        self._channel_pending = None
        if pending and not self.closing:
            self._channel_request(*pending)

    def create_poll(self, question, choices, duration):
        """Crée un sondage Twitch sans bloquer l'interface."""
        if self.closing:
            return

        if self.poll_worker is not None:
            self.log('WARNING', 'Sondage', 'Une création de sondage est déjà en cours.')
            return

        worker = TwitchPollWorker(self.client_id, question, choices, duration, self)
        self.poll_worker = worker

        worker.succeeded.connect(
            lambda result: self.log(
                'INFO', 'Sondage',
                f"Sondage créé : {result.get('title', question)}"
            )
        )
        worker.failed.connect(
            lambda error: self.log('ERROR', 'Sondage', error)
        )
        worker.finished.connect(self._on_poll_finished)
        worker.start()


    def _on_poll_finished(self):
        worker = self.poll_worker
        self.poll_worker = None
        if worker is not None:
            worker.deleteLater()

    def send_shoutout(self, username):
        if self.closing:
            return

        if self.shoutout_worker is not None:
            self.log('WARNING', 'Shoutout', 'Une action est déjà en cours.')
            return

        worker = TwitchShoutoutWorker(self.client_id, username, self)
        self.shoutout_worker = worker

        worker.succeeded.connect(
            lambda name: self.log('INFO', 'Shoutout', f'Shoutout envoyé à {name}.')
        )
        worker.failed.connect(
            lambda error: self.log('ERROR', 'Shoutout', error)
        )
        worker.finished.connect(self._on_shoutout_finished)
        worker.start()


    def _on_shoutout_finished(self):
        worker = self.shoutout_worker
        self.shoutout_worker = None
        if worker is not None:
            worker.deleteLater()   

    def _on_event_finished(self):
        old = self.event_worker
        self.event_worker = None
        if old is not None:
            old.deleteLater()

    def _on_stream_updated(self, data):
        self.stream_data = dict(data)
        self.stream_updated.emit(self.stream_data)

    def _on_status(self, status):
        if status == 'Connecté':
            self.command_engine.start(self.command_error.emit)
        if self.status != status:
            self.status = status
            self.status_changed.emit(status)

    def reconnect(self):
        if self.closing:
            return
        if self.worker is None:
            self.start()
        else:
            self._restart_pending = True
            self._on_status('Reconnexion...')
            self.worker.stop()

    def _on_finished(self):
        old = self.worker
        self.worker = None
        if old is not None:
            old.deleteLater()
        if self._restart_pending and not self.closing:
            self._restart_pending = False
            self.start()
        elif not self.closing:
            self._on_status('Déconnecté')

    def execute_local(self, command_id):
        if self.closing:
            self.command_error.emit('MichiLive est en cours de fermeture.')
            return
        if self.status == 'Connecté':
            self.command_engine.start(self.command_error.emit)
        ok, detail = self.command_engine.execute_local(command_id)
        if not ok:
            self.command_error.emit(detail)

    def shutdown(self):
        if self.closing:
            return
        self.closing = True
        self._restart_pending = False
        if self.channel_worker is not None:
            self.channel_worker.wait(20000)
        if self.rewards_worker is not None:
            self.rewards_worker.wait(25000)
        if self.shoutout_worker is not None:
            self.shoutout_worker.wait(20000)
        if self.poll_worker is not None:
            self.poll_worker.wait(20000)
        start = time.monotonic()
        self.shutdown_log.info('TwitchService.shutdown debut')
        workers = [
            ('ChatWorker', self.worker, 35000),
            ('EventWorker', self.event_worker, 35000),
            ('StreamWorker', self.stream_worker, 20000),
        ]
        # Stop requests first, then wait: avoid accumulating stop latency.
        for name, worker, _ in workers:
            if worker is not None:
                self.shutdown_log.info('%s demande arret', name)
                try:
                    worker.stop()
                except Exception as exc:
                    self.shutdown_log.error('%s stop erreur type=%s', name, type(exc).__name__)
        for name, worker, timeout in workers:
            if worker is None:
                continue
            started = time.monotonic()
            done = worker.wait(timeout)
            elapsed = time.monotonic() - started
            if done:
                self.shutdown_log.info('%s termine (attente %.3f s)', name, elapsed)
            else:
                self.shutdown_log.error('%s toujours actif apres %.3f s', name, elapsed)
        started = time.monotonic()
        self.command_engine.stop()
        self.shutdown_log.info('CommandEngine arret appele en %.3f s', time.monotonic() - started)
        self.shutdown_log.info('TwitchService.shutdown fin en %.3f s', time.monotonic() - start)
