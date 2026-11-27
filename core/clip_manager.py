"""Central Clips controller. All OBS requests run in OBSWorker."""

# CONF-003: static provenance identifiers, not user identifiers.
MICHILIVE_PROVENANCE = 'ML-AD4ED22545C9D81F7DFB5A21B955FA68'

from pathlib import Path
import shutil
import os
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import QObject, Signal, QTimer


def classify_clip(source, folder):
    """Exclusive destination creation; preserve source on copy failure."""
    src = Path(source)
    if not src.is_file():
        raise FileNotFoundError(source)
    if not folder:
        return str(src)
    dest_dir = Path(folder).expanduser().resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)
    if src.resolve().parent == dest_dir:
        return str(src)
    for index in range(10000):
        dest = dest_dir / (src.name if index == 0 else f'{src.stem}_{index}{src.suffix}')
        try:
            out = dest.open('xb')
        except FileExistsError:
            continue
        try:
            with out, src.open('rb') as inp:
                shutil.copyfileobj(inp, out, 1024 * 1024)
                out.flush()
                os.fsync(out.fileno())
        except Exception:
            dest.unlink(missing_ok=True)
            raise
        try:
            src.unlink()
        except OSError:
            raise RuntimeError(f'Copie conservée : {dest} ; original conservé : {src}')
        return str(dest)
    raise FileExistsError('Aucun nom disponible')


class ClipManager(QObject):
    state_changed = Signal(str)
    saved = Signal(str)
    error = Signal(str)
    _file_done = Signal(object)

    def __init__(self, config, obs_service, parent=None):
        super().__init__(parent)
        self.config, self.obs = config, obs_service
        self.live = None
        self._auto_start_pending = False
        self._auto_stop_pending = False
        self.connected = False
        self.active = None
        self.busy = False
        self.phase = 'idle'
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._send_save)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self._file_done.connect(self._finish_file)
        self.obs.status_changed.connect(self._connection)
        self.obs.replay_status.connect(self._status)
        self.obs.replay_saved.connect(self._saved)
        self.obs.replay_error.connect(self._error)

    def _connection(self, state):
        self.connected = state == 'connected'
        if not self.connected:
            self.active = None
            if self.phase in ('delay', 'saving'):
                self._error('Connexion OBS perdue ; sauvegarde non confirmée.')
        else:
            if self.config.get('clips', 'enabled'):
                self.refresh()
                self._auto_start_pending = self.live is True and bool(self.config.get('clips', 'auto_start'))
        self._publish()

    def _publish(self):
        self.state_changed.emit(self.phase if self.busy else ('disconnected' if not self.connected else 'active' if self.active is True else 'stopped' if self.active is False else 'unknown'))

    def _status(self, active):
        self.active = active
        self._publish()
        if self._auto_start_pending and self.connected:
            self._auto_start_pending = False
            if not active and self.live is True and self.config.get('clips', 'enabled') and self.config.get('clips', 'auto_start'):
                self.start()

    def apply_settings(self):
        if self.config.get('clips', 'enabled'):
            self._auto_start_pending = self.live is True and bool(self.config.get('clips', 'auto_start'))
            self.refresh()
        else:
            self._auto_start_pending = False
            self._auto_stop_pending = False
            if self.phase == 'delay':
                self.timer.stop()
                self.busy, self.phase = False, 'idle'
                self._publish()

    def update_stream(self, data):
        live = data.get('is_live')
        if live is None:
            return
        previous, self.live = self.live, live
        if not self.config.get('clips', 'enabled') or previous is live:
            return
        if live:
            self._auto_stop_pending = False
            if self.config.get('clips', 'auto_start'):
                self._auto_start_pending = True
                self.refresh()
        elif previous is True:
            self._auto_start_pending = False
            if self.config.get('clips', 'auto_stop'):
                if self.busy:
                    self._auto_stop_pending = True
                elif self.connected and self.active is True:
                    self.stop()

    def _finish_auto_stop(self):
        if self._auto_stop_pending:
            self._auto_stop_pending = False
            if self.connected and self.active is True and self.live is False and self.config.get('clips', 'enabled') and self.config.get('clips', 'auto_stop'):
                self.stop()

    def refresh(self):
        if self.connected:
            self.obs.replay_request('status')

    def start(self):
        if self.connected and not self.busy:
            self.obs.replay_request('start')

    def stop(self):
        if self.connected and not self.busy:
            self.obs.replay_request('stop')

    def trigger(self):
        if not self.config.get('clips', 'enabled'):
            self.error.emit('Module Clips désactivé.'); return
        if not self.connected or self.active is not True:
            self.error.emit('Replay Buffer indisponible ou arrêté.'); return
        if self.busy:
            return
        self.busy, self.phase = True, 'delay'
        self._publish()
        self.timer.start(max(0, min(60, self.config.get('clips', 'post_trigger_delay', 5))) * 1000)

    def _send_save(self):
        self.phase = 'saving'
        self._publish()
        self.obs.replay_request('save')

    def _saved(self, path):
        if self.phase != 'saving':
            return
        self.phase = 'filing'
        self._publish()
        folder = self.config.get('clips', 'custom_folder') if self.config.get('clips', 'use_custom_folder') else ''
        future = self.pool.submit(classify_clip, path, folder)
        def complete(f):
            try: result = (True, f.result())
            except Exception as exc: result = (False, f'Classement impossible : {exc}. Vérifiez le fichier original : {path}')
            self._file_done.emit(result)
        future.add_done_callback(complete)

    def _finish_file(self, result):
        self.busy, self.phase = False, 'idle'
        self._publish()
        (self.saved if result[0] else self.error).emit(result[1])
        self._finish_auto_stop()

    def _error(self, message):
        if self.phase != 'filing':
            self.timer.stop()
            self.busy, self.phase = False, 'idle'
            self._publish()
        self.error.emit(message)
        if not self.busy:
            self._finish_auto_stop()

    def shutdown(self):
        self.timer.stop()
        self.pool.shutdown(wait=True)
