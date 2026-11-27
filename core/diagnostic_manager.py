"""Local, session-scoped MichiLive diagnostics. Never log credentials."""

# CONF-003: static provenance identifiers, not user identifiers.
MICHILIVE_PROVENANCE = 'ML-F9A7F77E49A1A08717D463D509520F4B'

from version import APP_VERSION
import logging
import logging.handlers
import os
from pathlib import Path
import queue
import re
import uuid
from datetime import datetime, timedelta

_LOGGER = logging.getLogger('michilive')
_listener = None
_session_id = None

class RedactionFilter(logging.Filter):
    PATTERNS = (
        (re.compile(r'(?i)(access_token|refresh_token|client_secret|device_code|authorization)\s*[:=]\s*([^\s,;&]+)'), r'\1=[REDACTED]'),
        (re.compile(r'(?i)Bearer\s+[^\s,;]+'), 'Bearer [REDACTED]'),
        (re.compile(r'(?i)OAuth\s+[^\s,;]+'), 'OAuth [REDACTED]'),
    )
    def filter(self, record):
        message = record.getMessage()
        for pattern, replacement in self.PATTERNS:
            message = pattern.sub(replacement, message)
        record.msg = message
        record.args = ()
        # Avoid serializing arbitrary exception values containing HTTP request details.
        record.exc_info = None
        record.exc_text = None
        return True

def setup_diagnostics(app_version=APP_VERSION, log_dir=None):
    """Start asynchronous per-session logging; returns (session_id, log_path)."""
    global _listener, _session_id
    if _listener is not None:
        return _session_id, _LOGGER.log_path
    root = Path(log_dir) if log_dir else Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'MichiLive' / 'logs'
    root.mkdir(parents=True, exist_ok=True)
    # Nettoyer uniquement les journaux MichiLive anciens, jamais les autres fichiers.
    cutoff = datetime.now().timestamp() - timedelta(days=30).total_seconds()
    try:
        for old_log in root.glob('michilive_*.log*'):
            try:
                if old_log.is_file() and old_log.stat().st_mtime < cutoff:
                    old_log.unlink()
            except OSError:
                pass  # Le nettoyage ne doit pas empêcher MichiLive de démarrer.
    except OSError:
        pass
    _session_id = uuid.uuid4().hex[:12]
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    log_path = root / f'michilive_{stamp}_{_session_id}.log'
    file_handler = logging.handlers.RotatingFileHandler(log_path, maxBytes=2 * 1024 * 1024, backupCount=1, encoding='utf-8')
    file_handler.setFormatter(logging.Formatter('%(asctime)s.%(msecs)03d [%(levelname)s] [%(name)s] %(message)s', datefmt='%Y-%m-%d %H:%M:%S'))
    file_handler.addFilter(RedactionFilter())
    log_queue = queue.Queue(-1)
    queue_handler = logging.handlers.QueueHandler(log_queue)
    _LOGGER.handlers.clear()
    _LOGGER.addHandler(queue_handler)
    _LOGGER.setLevel(logging.INFO)
    _LOGGER.propagate = False
    _listener = logging.handlers.QueueListener(log_queue, file_handler)
    _listener.start()
    _LOGGER.log_path = log_path
    _LOGGER.info('Session started id=%s version=%s', _session_id, app_version)
    return _session_id, log_path

def get_logger(component):
    return _LOGGER.getChild(component)

def shutdown_diagnostics():
    global _listener
    if _listener is not None:
        _LOGGER.info('Session ending')
        _listener.stop()
        _listener = None
