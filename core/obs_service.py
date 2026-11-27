"""OBS WebSocket 5.x connectivity, isolated from the Qt GUI thread."""
import time
import socket
from queue import Queue, Empty

import keyring
from PySide6.QtCore import QObject, QThread, Signal

from core.diagnostic_manager import get_logger

OBS_KEYRING_SERVICE = 'MichiLive-OBS'
OBS_KEYRING_USER = 'websocket_password'


class OBSWorker(QThread):
    status_changed = Signal(str)
    error_occurred = Signal(str)
    scenes_updated = Signal(list, str)
    scene_changed = Signal(str)
    inputs_updated = Signal(list)
    replay_status = Signal(bool)
    replay_saved = Signal(str)
    replay_error = Signal(str)

    def __init__(self, host='127.0.0.1', port=4455, parent=None):
        super().__init__(parent)
        self.host = host
        self.port = int(port)
        self._stop_requested = False
        self._actions = Queue()
        self.log = get_logger('obs')
        self._last_scene = None
        self._automation_settings = {'enabled': False, 'rules': {}}
        self._known_inputs = {}
        self._replay_events = None
        self._replay_queue = Queue()
        self._replay_pending = None
        self._replay_owned = False
        self._replay_start_until = 0
        self._replay_watch = False
        self._replay_next = 0

    def stop(self):
        self._stop_requested = True

    def enqueue(self, action, argument=None):
        self._actions.put((action, argument))

    def _sleep_interruptibly(self, seconds):
        until = time.monotonic() + seconds
        while not self._stop_requested and time.monotonic() < until:
            self.msleep(100)

    def _read_scenes(self, client):
        response = client.get_scene_list()
        names = [item['sceneName'] for item in response.scenes]
        active = client.get_current_program_scene().current_program_scene_name
        self.scenes_updated.emit(names, active)
        if active != self._last_scene:
            self._last_scene = active
            self._apply_scene_rules(client, active)

    def _read_inputs(self, client):
        inputs = []
        for item in client.get_input_list().inputs:
            name = item.get('inputName', '')
            kind = item.get('inputKind', '')
            # OBS input kinds that can produce audio or play media.
            media = kind in ('ffmpeg_source', 'vlc_source')
            audio = (media or kind in ('wasapi_input_capture', 'wasapi_output_capture',
                     'coreaudio_input_capture', 'coreaudio_output_capture',
                     'pulse_input_capture', 'pulse_output_capture', 'alsa_input_capture',
                     'jack_input_capture', 'browser_source', 'pipewire-input-capture'))
            if name and audio:
                inputs.append({'name': name, 'media': media})
        self._known_inputs = {item['name']: item for item in inputs}
        self.inputs_updated.emit(inputs)

    def _apply_scene_rules(self, client, scene):
        if not self._automation_settings.get('enabled'):
            return
        rules = self._automation_settings.get('rules', {}).get(scene, {})
        for name, action in rules.items():
            if name not in self._known_inputs:
                continue
            try:
                if action in ('mute', 'unmute'):
                    client.set_input_mute(name, action == 'mute')
                elif action == 'stop' and self._known_inputs[name]['media']:
                    client.trigger_media_input_action(name, 'OBS_WEBSOCKET_MEDIA_INPUT_ACTION_STOP')
            except Exception as exc:
                self.log.warning('Regle audio OBS echouee pour %s (%s)', name, type(exc).__name__)
                self.error_occurred.emit('Automatisation audio impossible : ' + name)

    def _observe_replay(self, active):
        # OBS can acknowledge StartReplayBuffer before output becomes active.
        if active:
            self._replay_start_until = 0
        elif not self._replay_start_until or time.monotonic() >= self._replay_start_until:
            self._replay_start_until = 0
            self._replay_owned = False
        self.replay_status.emit(active)

    def _replay_action(self, client, action):
        try:
            self._replay_watch = True
            active = client.get_replay_buffer_status().output_active
            self._observe_replay(active)
            if action == 'start' and not active:
                if self._replay_start_until:
                    return
                client.start_replay_buffer()
                self._replay_owned = True
                self._replay_start_until = time.monotonic() + 10
            elif action == 'stop':
                if self._replay_start_until and not active:
                    self.replay_error.emit('Démarrage du tampon en cours : réessayez dans un instant.')
                    return
                if self._replay_pending is not None:
                    raise RuntimeError('Sauvegarde en cours')
                if active and not self._replay_owned:
                    self.replay_error.emit('Tampon démarré hors MichiLive : arrêt refusé.')
                    return
                if active:
                    client.stop_replay_buffer()
                self._replay_owned = False
                self._replay_start_until = 0
            elif action == 'save':
                if not active or self._replay_pending is not None:
                    raise RuntimeError('Tampon indisponible ou sauvegarde en cours')
                if self._replay_events is None:
                    import obsws_python as obs
                    events = obs.EventClient(host=self.host, port=self.port,
                        password=keyring.get_password(OBS_KEYRING_SERVICE, OBS_KEYRING_USER) or '', timeout=2)
                    def on_replay_buffer_saved(data):
                        self._replay_queue.put(getattr(data, 'saved_replay_path', None))
                    events.callback.register(on_replay_buffer_saved)
                    self._replay_events = events
                while True:
                    try: self._replay_queue.get_nowait()
                    except Empty: break
                client.save_replay_buffer()
                self._replay_pending = time.monotonic() + 15
                return
            self._observe_replay(client.get_replay_buffer_status().output_active)
        except Exception as exc:
            self.replay_error.emit('Action Replay Buffer impossible (' + type(exc).__name__ + ')')

    def _poll_replay(self, client):
        if self._replay_pending is not None:
            try: path = self._replay_queue.get_nowait()
            except Empty: path = None
            if path:
                self._replay_pending = None
                self.replay_saved.emit(str(path))
            elif time.monotonic() >= self._replay_pending:
                self._replay_pending = None
                self.replay_error.emit('Sauvegarde non confirmée : vérifiez OBS.')
        if self._replay_watch and time.monotonic() >= self._replay_next:
            self._replay_next = time.monotonic() + 1
            try:
                active = client.get_replay_buffer_status().output_active
            except Exception:
                self._replay_watch = False
                self.replay_error.emit("État Replay Buffer indisponible.")
                return
            self._observe_replay(active)

    def _handle_actions(self, client):
        while not self._stop_requested:
            try:
                action, value = self._actions.get_nowait()
            except Empty:
                break
            try:
                if action == 'replay':
                    self._replay_action(client, value)
                elif action == 'refresh':
                    self._read_scenes(client)
                    self._read_inputs(client)
                elif action == 'automation_settings':
                    self._automation_settings = value
                    # Apply to the current scene when enabled, including after edits.
                    if self._last_scene:
                        self._apply_scene_rules(client, self._last_scene)
                elif action == 'change_scene':
                    # Validate against current OBS state rather than trusting a saved name.
                    names = [item['sceneName'] for item in client.get_scene_list().scenes]
                    if value not in names:
                        self.error_occurred.emit('Scène OBS introuvable : ' + str(value))
                        continue
                    client.set_current_program_scene(value)
                    self._read_scenes(client)
            except Exception as exc:
                self.log.warning('Action OBS echouee (%s)', type(exc).__name__)
                self.error_occurred.emit('Action OBS impossible (' + type(exc).__name__ + ')')

    def run(self):
        try:
            import obsws_python as obs
        except ImportError:
            self.error_occurred.emit('Dépendance manquante : pip install obsws-python')
            self.status_changed.emit('error')
            return

        last_state = None
        while not self._stop_requested:
            client = None
            try:
                if last_state != 'connecting':
                    self.status_changed.emit('connecting')
                    last_state = 'connecting'
                # A short TCP probe prevents obsws_python from printing a full
                # traceback every time OBS is closed or its WebSocket is offline.
                # This runs in OBSWorker's thread, never in the GUI thread.
                try:
                    with socket.create_connection((self.host, self.port), timeout=0.75):
                        pass
                except OSError:
                    raise ConnectionError('OBS WebSocket port unavailable') from None
                password = keyring.get_password(OBS_KEYRING_SERVICE, OBS_KEYRING_USER) or ''
                # ReqClient performs its network operations in this QThread.
                client = obs.ReqClient(
                    host=self.host, port=self.port, password=password, timeout=2
                )
                client.get_version()  # Check that authentication and requests work.
                self.log.info('OBS WebSocket connecte host=%s port=%s', self.host, self.port)
                self.status_changed.emit('connected')
                last_state = 'connected'
                self._last_scene = None
                self._read_inputs(client)
                self._read_scenes(client)
                next_heartbeat = time.monotonic() + 3
                next_refresh = time.monotonic() + 1
                while not self._stop_requested:
                    self._handle_actions(client)
                    self._poll_replay(client)
                    now = time.monotonic()
                    if now >= next_refresh:
                        self._read_scenes(client)
                        next_refresh = now + 1
                    if now < next_heartbeat:
                        self._sleep_interruptibly(0.15)
                        continue
                    next_heartbeat = now + 3
                    if self._stop_requested:
                        break
                    client.get_version()  # Heartbeat: detects OBS closing/restarting.
            except Exception as exc:
                if not self._stop_requested:
                    # Do not log exception text: some libraries may include credentials.
                    kind = type(exc).__name__
                    self.log.warning('OBS indisponible ou connexion perdue (%s)', kind)
                    if last_state != 'disconnected':
                        self.status_changed.emit('disconnected')
                        self.scenes_updated.emit([], '')
                        self.inputs_updated.emit([])
                        self._last_scene = None
                        last_state = 'disconnected'
            finally:
                self._replay_pending = None
                self._replay_owned = False
                self._replay_start_until = 0
                self._replay_watch = False
                if self._replay_events is not None:
                    try: self._replay_events.disconnect()
                    except Exception: pass
                    self._replay_events = None
                if client is not None:
                    try:
                        client.base_client.ws.close()
                    except Exception:
                        pass
            if not self._stop_requested:
                self._sleep_interruptibly(4)
        self.status_changed.emit('disconnected')
        self.log.info('OBSWorker termine')


class OBSService(QObject):
    status_changed = Signal(str)
    error_occurred = Signal(str)
    scenes_updated = Signal(list, str)
    inputs_updated = Signal(list)
    replay_status = Signal(bool)
    replay_saved = Signal(str)
    replay_error = Signal(str)

    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        self.worker = None
        self.closing = False
        self.log = get_logger('obs.service')
        self._automation_settings = {'enabled': False, 'rules': {}}

    def start(self):
        if self.closing or not self.config.get('obs', 'enabled'):
            return
        if self.worker is not None and self.worker.isRunning():
            return
        host = self.config.get('obs', 'host') or '127.0.0.1'
        port = self.config.get('obs', 'port') or 4455
        self.worker = OBSWorker(host, port, self)
        self.worker.status_changed.connect(self.status_changed.emit)
        self.worker.error_occurred.connect(self.error_occurred.emit)
        self.worker.scenes_updated.connect(self.scenes_updated.emit)
        self.worker.inputs_updated.connect(self.inputs_updated.emit)
        self.worker.replay_status.connect(self.replay_status.emit)
        self.worker.replay_saved.connect(self.replay_saved.emit)
        self.worker.replay_error.connect(self.replay_error.emit)
        self.worker.enqueue('automation_settings', self._automation_settings)
        self.worker.start()

    def replay_request(self, action):
        if self.worker is not None and self.worker.isRunning():
            self.worker.enqueue('replay', action)
        else:
            self.replay_error.emit('Service OBS indisponible.')

    def request_scenes(self):
        if self.worker is not None and self.worker.isRunning():
            self.worker.enqueue('refresh')

    def set_automation_settings(self, settings):
        self._automation_settings = settings
        if self.worker is not None and self.worker.isRunning():
            self.worker.enqueue('automation_settings', settings)

    def change_scene(self, name):
        if self.worker is not None and self.worker.isRunning() and name:
            self.worker.enqueue('change_scene', name)

    def shutdown(self):
        self.closing = True
        if self.worker is not None:
            self.worker.stop()
            if not self.worker.wait(7000):
                self.log.warning('OBSWorker non termine apres 7 secondes')
                # Do not destroy a QThread while it is still running.
                return False
            self.worker = None
        return True
