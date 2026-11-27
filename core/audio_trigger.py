"""Independent OBS meter subscription; no recording requests in the worker."""
import base64
import hashlib
import json
import math
import time
import threading
from queue import Queue, Empty, Full
from PySide6.QtCore import QObject, QTimer, Signal


def dbfs(value):
    return max(-100., 20 * math.log10(value)) if value > 0 else -100.


class Detector:
    def __init__(self, threshold, duration, cooldown):
        self.threshold, self.duration, self.cooldown = threshold, duration, cooldown
        self.since = self.last_sample = None
        self.last_trigger = -math.inf
        self.armed = True

    def update(self, level, now):
        if self.last_sample is not None and now - self.last_sample > .25:
            self.since = None
        self.last_sample = now
        if level < self.threshold:
            self.since = None
            if level <= self.threshold - 3:
                self.armed = True
            return False
        if self.since is None:
            self.since = now
        if self.armed and now - self.since >= self.duration and now - self.last_trigger >= self.cooldown:
            self.armed = False
            self.last_trigger = now
            return True
        return False


class MeterWorker(threading.Thread):
    def __init__(self, host, port):
        super().__init__(daemon=True)
        self.host, self.port = host, port
        self.stop_event = threading.Event()
        self.samples = Queue(maxsize=40)
        self.status = 'connecting'

    def run(self):
        import websocket
        import keyring
        while not self.stop_event.is_set():
            ws = None
            try:
                self.status = 'connecting'
                password = keyring.get_password('MichiLive-OBS', 'websocket_password') or ''
                ws = websocket.create_connection(f'ws://{self.host}:{self.port}', timeout=2)
                hello = json.loads(ws.recv())
                if hello['op'] != 0:
                    raise RuntimeError('OBS Hello')
                identify = {'rpcVersion': 1, 'eventSubscriptions': 1 << 16}
                auth = hello['d'].get('authentication')
                if auth:
                    secret = base64.b64encode(hashlib.sha256((password + auth['salt']).encode()).digest()).decode()
                    identify['authentication'] = base64.b64encode(hashlib.sha256((secret + auth['challenge']).encode()).digest()).decode()
                ws.send(json.dumps({'op': 1, 'd': identify}))
                if json.loads(ws.recv())['op'] != 2:
                    raise RuntimeError('OBS Identify')
                self.status = 'ready'
                while not self.stop_event.is_set():
                    msg = json.loads(ws.recv())
                    if msg.get('op') != 5 or msg['d'].get('eventType') != 'InputVolumeMeters':
                        continue
                    levels = {x['inputName']: dbfs(max((ch[1] for ch in x.get('inputLevelsMul', []) if len(ch) >= 2), default=0)) for x in msg['d']['eventData']['inputs']}
                    try:
                        self.samples.put_nowait((time.monotonic(), levels))
                    except Full:
                        try: self.samples.get_nowait()
                        except Empty: pass
                        self.samples.put_nowait((time.monotonic(), levels))
            except Exception:
                self.status = 'error'
            finally:
                if ws is not None:
                    try: ws.close(timeout=0.2)
                    except Exception: pass
            self.stop_event.wait(2)


class AudioTrigger(QObject):
    changed = Signal()
    meter = Signal(object)
    simulated = Signal(float)

    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager, self.config = manager, manager.config
        self.worker = None
        self.testing = False
        self.closed = False
        self.detector = None
        self.signature = None
        self.last_auto = -math.inf
        self.status = 'off'
        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.test_params = None

    def settings(self):
        c = self.config
        return (c.get('clips','audio_source'), c.get('clips','audio_threshold'), c.get('clips','audio_duration'), c.get('clips','audio_cooldown'))

    def enabled(self):
        return bool(self.config.get('clips','audio_enabled'))

    def set_enabled(self, enabled):
        self.config.set('clips','audio_enabled', bool(enabled))
        self.config.save()
        self.changed.emit()

    def begin_test(self, params):
        self.testing = True
        self.test_params = params
        self.signature = None
        self.changed.emit()

    def end_test(self):
        self.testing = False
        self.signature = None
        self.changed.emit()

    def tick(self):
        if self.closed: return
        m = self.manager
        available = bool(self.config.get('clips','enabled') and m.connected)
        wanted = available and (self.testing or (self.enabled() and m.active is True and self.settings()[0]))
        if self.worker and (not wanted or (self.worker.host, self.worker.port) != (self.config.get('obs','host') or '127.0.0.1', self.config.get('obs','port') or 4455)):
            self.worker.stop_event.set()
        if self.worker and self.worker.stop_event.is_set():
            if self.worker.is_alive():
                self.set_status('waiting' if wanted or self.enabled() else 'off'); return
            self.worker = None
            self.signature = None
        if not wanted:
            self.timer.setInterval(250) if self.timer.interval() != 250 else None
            self.signature = None
            self.set_status('waiting' if self.enabled() or self.testing else 'off')
            return
        if self.timer.interval() != 50: self.timer.setInterval(50)
        if self.worker is None:
            self.worker = MeterWorker(self.config.get('obs','host') or '127.0.0.1', self.config.get('obs','port') or 4455)
            self.worker.start()
        params = self.test_params if self.testing else self.settings()
        source, threshold, duration, cooldown = params
        sig = (self.testing, params)
        if sig != self.signature:
            self.detector = Detector(float(threshold), float(duration)/1000, float(cooldown))
            self.signature = sig
            while True:
                try: self.worker.samples.get_nowait()
                except Empty: break
        if self.worker.status != 'ready':
            self.signature = None
            self.set_status(self.worker.status)
        latest = None
        while True:
            try: stamp, levels = self.worker.samples.get_nowait()
            except Empty: break
            if time.monotonic() - stamp > .25 or self.worker.status != 'ready': continue
            latest = levels
            if source not in levels:
                self.detector.since = None
                continue
            level = levels[source]
            if self.detector.update(level, stamp):
                if self.testing:
                    self.simulated.emit(level)
                elif not m.busy and m.active is True and m.connected and stamp - self.last_auto >= cooldown:
                    self.last_auto = stamp
                    m.trigger()
        if latest is not None:
            if self.testing: self.meter.emit(latest)
            self.set_status('missing' if source and source not in latest else 'ready')

    def set_status(self, status):
        if status != self.status:
            self.status = status
            self.changed.emit()

    def shutdown(self):
        self.closed = True
        self.timer.stop()
        if self.worker:
            self.worker.stop_event.set()
