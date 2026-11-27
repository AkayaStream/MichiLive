"""Moteur des commandes de chat Twitch (messages texte uniquement)."""

# CONF-003: static provenance identifiers, not user identifiers.
MICHILIVE_PROVENANCE = 'ML-F896854CE099FBFB3C60A504CF4B4C91'

import json
import queue
import time
from pathlib import Path

from PySide6.QtCore import QThread, Signal, QStandardPaths
from integrations.twitch.oauth_manager import TwitchOAuthManager
from integrations.twitch.twitch_send_service import get_twitch_send_service


class CommandSendWorker(QThread):
    identity_ready = Signal(str, str)  # bot_id, bot_login
    sent = Signal(str)
    failed = Signal(str)

    def __init__(self, client_id, parent=None):
        super().__init__(parent)
        self.client_id = client_id
        self.jobs = queue.Queue(maxsize=20)
        self.stopping = False

    def enqueue(self, trigger, message):
        if self.stopping:
            return False
        try:
            self.jobs.put_nowait((trigger, message))
            return True
        except queue.Full:
            return False

    def stop(self):
        self.stopping = True
        try:
            self.jobs.put_nowait(None)
        except queue.Full:
            pass

    def run(self):
        try:
            identity = TwitchOAuthManager(self.client_id, 'bot').get_identity()
            self.identity_ready.emit(str(identity.get('id') or ''), str(identity.get('login') or '').lower())
        except Exception as exc:
            self.failed.emit('Identification du bot impossible : ' + str(exc))
            return
        sender = get_twitch_send_service(self.client_id)
        while not self.stopping:
            try:
                job = self.jobs.get(timeout=0.3)
            except queue.Empty:
                continue
            if job is None or self.stopping:
                break
            trigger, message = job
            try:
                sender.send(message)
                self.sent.emit(trigger)
            except Exception as exc:
                self.failed.emit(f'{trigger} : {exc}')


class CommandEngine:
    """Called on the Qt UI thread; network activity lives in CommandSendWorker."""
    def __init__(self, client_id):
        self.client_id = client_id
        base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)
        self.path = Path(base) / 'commands.json'
        self.last_used = {}
        self.bot_id = None
        self.bot_login = None
        self.worker = None

    def start(self, on_error):
        if self.worker is not None:
            if self.worker.isRunning():
                return
            self.worker.deleteLater()
            self.worker = None
        self.bot_id = None
        self.bot_login = None
        self.worker = CommandSendWorker(self.client_id)
        self.worker.identity_ready.connect(self._set_identity)
        self.worker.failed.connect(on_error)
        self.worker.start()

    def _set_identity(self, bot_id, bot_login):
        self.bot_id = bot_id
        self.bot_login = bot_login

    def stop(self):
        if self.worker is not None:
            self.worker.stop()
            self.worker.wait(45000)
            if self.worker.isRunning():
                return  # don't destroy a running QThread
            self.worker = None
        self.bot_id = None
        self.bot_login = None

    def on_message(self, data):
        if self.worker is None or not self.worker.isRunning() or not self.bot_login:
            return
        if data.get('platform') != 'twitch':
            return
        chatter = str(data.get('user') or '').lower()
        chatter_id = str(data.get('user_id') or '')
        if chatter == self.bot_login or (self.bot_id and chatter_id == self.bot_id):
            return
        raw = str(data.get('text') or '').strip()
        # Exact triggers only: no accidental commands embedded in sentences.
        if not raw.startswith('!') or ' ' in raw or len(raw) > 42:
            return
        try:
            commands = json.loads(self.path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            return
        except (OSError, ValueError, TypeError):
            return
        if not isinstance(commands, list):
            return
        trigger = raw.casefold()
        for cmd in commands:
            if not isinstance(cmd, dict) or cmd.get('action') != 'message':
                continue
            if not cmd.get('enabled', True) or str(cmd.get('trigger') or '').casefold() != trigger:
                continue
            badges = data.get('badges') or []
            roles = {b.get('set_id') for b in badges if isinstance(b, dict)}
            broadcaster = 'broadcaster' in roles
            moderator = broadcaster or 'moderator' in roles
            permission = cmd.get('permission', 'everyone')
            if permission == 'broadcaster' and not broadcaster:
                return
            if permission == 'moderators' and not moderator:
                return
            if permission not in ('everyone', 'moderators', 'broadcaster'):
                return
            message = str(cmd.get('message') or '').strip()
            if not message or len(message.encode('utf-8')) > 500:
                return
            cooldown = max(0, min(86400, int(cmd.get('cooldown', 30))))
            key = str(cmd.get('id') or trigger)
            now = time.monotonic()
            if now - self.last_used.get(key, float('-inf')) < cooldown:
                return
            if self.worker.enqueue(trigger, message):
                self.last_used[key] = now
            return

    def execute_local(self, command_id):
        """Lance un raccourci local sans interpréter un message du chat.

        Le cooldown du chat n'est pas appliqué. L'envoi Twitch reste soumis
        aux limites et aux validations du service d'envoi partagé.
        """
        if self.worker is None or not self.worker.isRunning():
            return False, "Connecte d'abord le chat Twitch."
        try:
            commands = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError) as exc:
            return False, f"Impossible de lire les commandes : {exc}"
        if not isinstance(commands, list):
            return False, "Format de configuration invalide."
        for command in commands:
            if not isinstance(command, dict) or command.get("id") != command_id:
                continue
            if not command.get("enabled", True) or not command.get("show_execution", False):
                return False, "Ce raccourci est désactivé."
            if command.get("action") != "message":
                return False, "Cette action n'est pas encore disponible."
            message = str(command.get("message") or "").strip()
            if not message or len(message.encode("utf-8")) > 500:
                return False, "Le texte doit contenir entre 1 et 500 octets UTF-8."
            if not self.worker.enqueue(str(command.get("trigger") or ""), message):
                return False, "File d'envoi pleine ou moteur arrêté."
            return True, "Message ajouté à la file d'envoi."
        return False, "Commande introuvable."

    def send_automatic_message(self, trigger, message):
        """Envoie un message automatique avec le compte bot."""
        if self.worker is None or not self.worker.isRunning():
            return False

        message = str(message).strip()

        if not message or len(message.encode("utf-8")) > 500:
            return False

        return self.worker.enqueue(trigger, message)
