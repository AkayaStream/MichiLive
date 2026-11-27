"""Background download of Twitch's official emote images (animated GIF with static fallback)."""
from collections import deque
from threading import Condition
from urllib.parse import quote

import requests
from PySide6.QtCore import QThread, Signal


class TwitchEmoteWorker(QThread):
    emote_ready = Signal(str, bytes, bool)
    emote_failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._condition = Condition()
        self._queue = deque()
        self._stop_requested = False

    def request_emote(self, emote_id):
        if not isinstance(emote_id, str) or not emote_id or len(emote_id) > 256:
            return
        with self._condition:
            if not self._stop_requested:
                self._queue.append(emote_id)
                self._condition.notify()

    def stop(self):
        with self._condition:
            self._stop_requested = True
            self._queue.clear()
            self._condition.notify_all()

    def run(self):
        with requests.Session() as session:
            while True:
                with self._condition:
                    while not self._queue and not self._stop_requested:
                        self._condition.wait()
                    if self._stop_requested:
                        return
                    emote_id = self._queue.popleft()
                base_url = ('https://static-cdn.jtvnw.net/emoticons/v2/'
                            + quote(emote_id, safe=''))
                try:
                    # Twitch returns an error for emotes without an animated variant.
                    # Use their static image as a transparent fallback.
                    result = None
                    for variant, animated in (('animated/dark/2.0', True),
                                              ('static/dark/2.0', False)):
                        if self._stop_requested:
                            return
                        try:
                            response = session.get(base_url + '/' + variant, timeout=(3, 5))
                            response.raise_for_status()
                            if len(response.content) > 2_000_000:
                                raise ValueError('Image trop volumineuse')
                            result = (response.content, animated)
                            break
                        except (requests.RequestException, ValueError):
                            continue
                    if result is None:
                        raise ValueError('Aucune variante disponible')
                    if not self._stop_requested:
                        self.emote_ready.emit(emote_id, *result)
                except (requests.RequestException, ValueError):
                    if not self._stop_requested:
                        self.emote_failed.emit(emote_id)
