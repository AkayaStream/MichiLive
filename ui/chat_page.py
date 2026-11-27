from i18n import tr
"""Twitch chat with official badges, highlighted messages and bot sending."""
from collections import deque
from datetime import datetime
from html import escape
from PySide6.QtCore import QUrl, QByteArray, QBuffer, QIODevice
from PySide6.QtGui import QTextCursor, QTextDocument, QImage, QMovie
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QTextBrowser, QPushButton,
    QHBoxLayout, QLineEdit, QFrame,
)
from core.config_manager import ConfigManager
from integrations.twitch.twitch_badge_worker import TwitchBadgeWorker
from integrations.twitch.twitch_emote_worker import TwitchEmoteWorker
from integrations.twitch.twitch_send_worker import TwitchSendWorker
from ui.floating_chat_window import FloatingChatWindow
from themes.palettes import CHAT_COLORS, PALETTES
from ui.chat_design import button_style, scroll_style


class ChatPage(QWidget):
    def __init__(self, config: ConfigManager, client_id: str, twitch_service, parent=None):
        super().__init__(parent)
        self.config = config
        self.client_id = client_id
        self.badge_worker = None
        self.emote_worker = None
        self.emote_images = {}
        self._emote_movies = {}
        self._emote_buffers = {}
        self._emotes_pending = set()
        self._emotes_failed = set()
        self.send_worker = None
        self.messages = deque()
        self.badge_images = {}
        self.chat_connected = False
        self.closing = False
        self.twitch_service = twitch_service
        self.floating_window = None
        self.theme_colors = CHAT_COLORS["purple"]

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        self.card = QFrame()
        self.card.setObjectName('chatCard')
        layout.addWidget(self.card, 1)
        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.status_dot = QLabel()
        self.status_dot.setFixedSize(10, 10)
        top.addWidget(self.status_dot)
        self.status = QLabel(tr('chat.status', status=tr('chat.disconnected')))
        self.connect_button = QPushButton(tr('chat.reconnect').removeprefix('↻').lstrip())
        self.connect_button.clicked.connect(self.twitch_service.reconnect)
        top.addWidget(self.status)
        top.addStretch()
        top.addWidget(self.connect_button)
        self.float_button = QPushButton(tr('chat.float').removeprefix('▣').lstrip())
        self.float_button.clicked.connect(self.toggle_floating_chat)
        top.addWidget(self.float_button)
        layout.addLayout(top)

        self.viewer = QTextBrowser()
        self.viewer.setOpenExternalLinks(False)
        self.viewer.setObjectName('chatViewer')
        self.viewer.document().setDocumentMargin(10)
        self.viewer.clear()
        layout.addWidget(self.viewer, 1)

        bottom = QHBoxLayout()
        self.message_input = QLineEdit()
        self.message_input.setPlaceholderText(tr('chat.placeholder'))
        self.message_input.setMaxLength(500)
        self.message_input.returnPressed.connect(self.send_message)
        self.message_input.textChanged.connect(self._update_send_controls)
        self.send_button = QPushButton(tr('chat.send'))
        self.send_button.clicked.connect(self.send_message)
        bottom.addWidget(self.message_input, 1)
        bottom.addWidget(self.send_button)
        layout.addLayout(bottom)
        self.apply_design('purple')
        self.twitch_service.message_received.connect(self.add_message)
        self.twitch_service.status_changed.connect(self._status_changed)
        self.twitch_service.error_occurred.connect(self.show_error)
        self.twitch_service.command_error.connect(self._command_error)
        self.twitch_service.stream_updated.connect(self._on_stream_updated)
        self.twitch_service.event_received.connect(self._on_event_received)
        self._status_changed(self.twitch_service.status)
        self._start_emotes()
        self._update_send_controls()

    def apply_design(self, theme):
        c = PALETTES.get(theme, PALETTES['purple'])
        self.card.setStyleSheet(f"""
            QFrame#chatCard {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 12px; }}
            QFrame#chatCard QLabel {{ background: transparent; border: none; color: {c['text']}; }}
            QTextBrowser#chatViewer {{ background: {c['background']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 8px; }}
            QLineEdit {{ background: {c['background']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 7px; padding: 7px 9px; min-height: 20px; }}
            QLineEdit:focus {{ border-color: {c['accent_hover']}; }}
        """ + scroll_style(c))
        button_style(self.connect_button, c, 'refresh')
        button_style(self.float_button, c, 'float')
        button_style(self.send_button, c, 'send', primary=True)
        self._update_status_dot(self.twitch_service.status)

    def _update_status_dot(self, status):
        color = '#77D5AD' if status == 'Connecté' else '#EF8C98' if str(status).lower() == 'déconnecté' else '#A0A0AD'
        self.status_dot.setStyleSheet(f'background: {color}; border: none; border-radius: 5px;')

    def retranslate_ui(self):
        self.connect_button.setText(tr('chat.reconnect').removeprefix('↻').lstrip())
        self.float_button.setText(tr('chat.float').removeprefix('▣').lstrip())
        self.message_input.setPlaceholderText(tr('chat.placeholder'))
        self.send_button.setText(tr('chat.send'))
        self._status_changed(self.twitch_service.status)
        if self.floating_window is not None:
            self.floating_window.retranslate_ui()

    def _on_stream_updated(self, data):
        if self.floating_window is not None:
            self.floating_window.update_stream_data(data)

    def _on_event_received(self, data):
        if self.floating_window is not None:
            self.floating_window.notify_event(
                data.get('type', ''), data.get('description'), duration_seconds=10
            )

    def toggle_floating_chat(self):
        if self.floating_window is None:
            self.floating_window = FloatingChatWindow(self)
            self.floating_window.update_stream_data(self.twitch_service.stream_data)
        if self.floating_window.isVisible():
            self.floating_window.hide()
        else:
            self.floating_window.refresh()
            self.floating_window.show()
            self.floating_window.raise_()
            self.floating_window.activateWindow()

    def _start_badges(self):
        if self.badge_worker is not None:
            return
        self.badge_worker = TwitchBadgeWorker(self.client_id)
        self.badge_worker.badge_ready.connect(self.set_badge_asset)
        self.badge_worker.error_occurred.connect(self._badge_error)
        self.badge_worker.finished.connect(self._badge_worker_finished)
        self.badge_worker.start()

    def _start_emotes(self):
        if self.emote_worker is not None:
            return
        self.emote_worker = TwitchEmoteWorker()
        self.emote_worker.emote_ready.connect(self._emote_ready)
        self.emote_worker.emote_failed.connect(self._emote_failed)
        self.emote_worker.start()

    def _emote_ready(self, emote_id, raw, animated):
        self._emotes_pending.discard(emote_id)
        if self.closing:
            return
        if animated:
            # QMovie requires its backing QBuffer to stay alive.
            buffer = QBuffer(self)
            buffer.setData(QByteArray(raw))
            buffer.open(QIODevice.ReadOnly)
            movie = QMovie(buffer, b'gif', self)
            movie.setCacheMode(QMovie.CacheAll)
            if movie.isValid():
                self._emote_buffers[emote_id] = buffer
                self._emote_movies[emote_id] = movie
                movie.frameChanged.connect(lambda _frame, key=emote_id: self._emote_frame(key))
                movie.start()
                self._emote_frame(emote_id)
                self._render()
                return
            movie.deleteLater()
            buffer.close()
            buffer.deleteLater()
        image = QImage()
        if image.loadFromData(raw):
            self.emote_images[emote_id] = image
            self._render()
        else:
            self._emotes_failed.add(emote_id)

    def _emote_frame(self, emote_id):
        if self.closing:
            return
        movie = self._emote_movies.get(emote_id)
        if movie is None:
            return
        image = movie.currentImage()
        if image.isNull():
            return
        self.emote_images[emote_id] = image
        from urllib.parse import quote
        url = QUrl('emote://' + quote(emote_id, safe=''))
        viewers = [self.viewer]
        if self.floating_window is not None:
            viewers.append(self.floating_window.viewer)
        for viewer in viewers:
            document = viewer.document()
            document.addResource(QTextDocument.ImageResource, url, image)
            # Invalidate layout without replacing HTML or resetting scroll.
            document.markContentsDirty(0, document.characterCount())

    def _emote_failed(self, emote_id):
        self._emotes_pending.discard(emote_id)
        self._emotes_failed.add(emote_id)

    def _queue_emotes(self, data):
        if self.emote_worker is None:
            return
        for fragment in data.get('fragments') or []:
            if not isinstance(fragment, dict) or fragment.get('type') != 'emote':
                continue
            emote = fragment.get('emote') or {}
            emote_id = str(emote.get('id') or '') if isinstance(emote, dict) else ''
            if (emote_id and emote_id not in self.emote_images
                    and emote_id not in self._emotes_pending
                    and emote_id not in self._emotes_failed):
                self._emotes_pending.add(emote_id)
                self.emote_worker.request_emote(emote_id)

    def _content_html(self, data):
        fragments = data.get('fragments') or []
        if not fragments:
            return escape(str(data.get('text') or ''))
        parts = []
        for fragment in fragments:
            if not isinstance(fragment, dict):
                continue
            text = str(fragment.get('text') or '')
            emote = fragment.get('emote') or {}
            emote_id = str(emote.get('id') or '') if isinstance(emote, dict) else ''
            if fragment.get('type') == 'emote' and emote_id in self.emote_images:
                # Use a safe local resource key, not an external URL in QTextBrowser.
                from urllib.parse import quote
                src = 'emote://' + quote(emote_id, safe='')
                parts.append(f'<img src="{escape(src, quote=True)}" width="28" height="28" />')
            else:
                parts.append(escape(text))
        return ''.join(parts)

    def _install_images(self, document):
        from urllib.parse import quote
        for key, image in self.badge_images.items():
            document.addResource(QTextDocument.ImageResource, QUrl('badge://' + key), image)
        for emote_id, image in self.emote_images.items():
            document.addResource(QTextDocument.ImageResource,
                                 QUrl('emote://' + quote(emote_id, safe='')), image)

    def _update_send_controls(self):
        enabled = self.send_worker is None and not self.closing
        self.message_input.setEnabled(enabled)
        self.send_button.setEnabled(enabled and bool(self.message_input.text().strip()))

    def execute_local_command(self, command_id):
        self.twitch_service.execute_local(command_id)

    def _command_error(self, error):
        self.status.setToolTip(f"Commande : {error}")
        # Déjà journalisé par TwitchService.command_error.

    def _status_changed(self, status):
        self.status.setText(tr('chat.status', status=(tr('chat.connected') if status == 'Connecté' else tr('chat.disconnected') if status in ('Déconnecté', 'déconnecté') else status)))
        self._update_status_dot(status)
        self.chat_connected = status == 'Connecté'
        if self.chat_connected and not self.closing:
            self._start_badges()
        self._update_send_controls()

    def _badge_worker_finished(self):
        if self.badge_worker is not None:
            self.badge_worker.deleteLater()
            self.badge_worker = None

    def send_message(self):
        text = self.message_input.text().strip()
        if not text or self.send_worker is not None or self.closing:
            return
        self.send_worker = TwitchSendWorker(self.client_id, text)
        self.send_worker.sent.connect(self._message_sent)
        self.send_worker.failed.connect(self._message_send_failed)
        self.send_worker.finished.connect(self._send_worker_finished)
        self._update_send_controls()
        self.send_worker.start()

    def _message_sent(self, text):
        # EventSub supplies the actual chat message: do not insert a duplicate here.
        if self.message_input.text() == text:
            self.message_input.clear()

    def _message_send_failed(self, error):
        self.status.setToolTip(f'Envoi : {error}')
        self.twitch_service.log('ERROR', 'Envoi chat', error)

    def _send_worker_finished(self):
        if self.send_worker is not None:
            self.send_worker.deleteLater()
            self.send_worker = None
        self._update_send_controls()
        if not self.closing:
            self.message_input.setFocus()

    def set_badge_asset(self, key, raw):
        image = QImage()
        if image.loadFromData(raw):
            self.badge_images[key] = image
            self._render()

    def _badge_error(self, message):
        self.status.setToolTip(f'Badges : {message}')
        self.twitch_service.log('WARNING', 'Badges', message)

    def show_error(self, message):
        self.status.setToolTip(message)
        # Déjà journalisé par TwitchService.error_occurred.

    def add_message(self, data):
        self.messages.append(dict(data))
        limit = max(10, int(self.config.get('chat', 'max_messages') or 100))
        while len(self.messages) > limit:
            self.messages.popleft()
        if self.badge_worker is not None:
            for badge in data.get('badges') or []:
                if isinstance(badge, dict) and badge.get('set_id') and badge.get('id'):
                    key = f'{badge["set_id"]}/{badge["id"]}'
                    if key not in self.badge_images:
                        self.badge_worker.request_badge(key)
        self._queue_emotes(data)
        self._render()

    def _append_html(self, line):
        self.messages.append({'_html': line})
        limit = max(10, int(self.config.get('chat', 'max_messages') or 100))
        while len(self.messages) > limit:
            self.messages.popleft()
        self._render()

    def _message_html(self, data):
        if '_html' in data:
            return data['_html']
        stamp = data.get('timestamp', '')
        try:
            local_time = datetime.fromisoformat(stamp.replace('Z', '+00:00')).astimezone().strftime('%H:%M')
        except (ValueError, TypeError, AttributeError):
            local_time = datetime.now().strftime('%H:%M')
        color = data.get('color') or self.theme_colors['default_user']
        if not (isinstance(color, str) and len(color) == 7 and color.startswith('#') and
                all(c in '0123456789abcdefABCDEF' for c in color[1:])):
            color = self.theme_colors['default_user']
        user = escape(str(data.get('user') or '?'))
        content = self._content_html(data)
        prefix = f'<span style="color:{self.theme_colors["timestamp"]}">{local_time}</span> ' if self.config.get('chat', 'show_timestamps') else ''
        badge_html = ''
        for badge in data.get('badges') or []:
            if not isinstance(badge, dict):
                continue
            key = f'{badge.get("set_id", "")}/{badge.get("id", "")}'
            if key in self.badge_images:
                badge_html += f'<img src="badge://{escape(key, quote=True)}" width="18" height="18" /> '
            else:
                badge_html += f'<span style="color:{self.theme_colors["badge"]}">[{escape(str(badge.get("set_id", "badge")))}]</span> '
        line = f'{prefix}{badge_html}<span style="color:{color};font-weight:600">{user}</span>: {content}'
        kind = data.get('message_type') or 'text'
        if kind == 'action':
            line = f'<i>{line}</i>'
        if kind == 'channel_points_highlighted':
            return '<table width="100%" cellspacing="0" cellpadding="6" style="background-color:#302617;border:1px solid #B38C43"><tr><td><span style="color:#EFC977">★ Message mis en avant</span><br>' + line + '</td></tr></table>'
        if kind == 'user_intro':
            return '<table width="100%" cellspacing="0" cellpadding="6" style="background-color:#1B2C27;border:1px solid #4D9E81"><tr><td><span style="color:#8ED9B9">✦ Présentation</span><br>' + line + '</td></tr></table>'
        if data.get('first_message'):
            return f'<table width="100%" cellspacing="0" cellpadding="6" style="background-color:{self.theme_colors["first_bg"]};border:1px solid {self.theme_colors["first_border"]}"><tr><td><span style="color:{self.theme_colors["first_text"]}">✦ Premier message sur la chaîne</span><br>' + line + '</td></tr></table>'
        if kind == 'announcement':
            announcement_color = str(
                data.get('announcement_color') or 'PRIMARY'
            ).upper()

            colors = {
                'PRIMARY': '#9146FF',
                'BLUE': '#3B82F6',
                'GREEN': '#22C55E',
                'ORANGE': '#F59E0B',
                'PURPLE': '#A855F7',
            }

            border_color = colors.get(announcement_color, '#9146FF')

            return (
                '<table width="100%" cellspacing="0" cellpadding="7" '
                f'style="background-color:{self.theme_colors["announcement_bg"]}; border:2px solid {border_color};">'
                '<tr><td>'
                f'<span style="color:{border_color};font-weight:700">'
                '📢 Annonce'
                '</span><br>'
                f'{line}'
                '</td></tr></table>'
            )
        return line

    def _render(self):
        scrollbar = self.viewer.verticalScrollBar()
        follow = scrollbar.value() >= scrollbar.maximum() - 25
        html = f'<div style="font-size:14px;line-height:1.5;color:{self.theme_colors["text"]}">' + '<br>'.join(
            self._message_html(item) for item in self.messages
        ) + '</div>'
        self._install_images(self.viewer.document())
        self.viewer.setHtml(html)
        if follow:
            self.viewer.moveCursor(QTextCursor.End)
        else:
            scrollbar.setValue(min(scrollbar.maximum(), scrollbar.value()))
        if self.floating_window is not None and self.floating_window.isVisible():
            self.floating_window.refresh()

    def shutdown(self):
        if self.floating_window is not None:
            self.floating_window.hide()
            self.floating_window.close()
            self.floating_window.chat_page = None
            self.floating_window.deleteLater()
            self.floating_window = None
        self.closing = True
        for movie in self._emote_movies.values():
            movie.stop()
        self._emote_movies.clear()
        for buffer in self._emote_buffers.values():
            buffer.close()
        self._emote_buffers.clear()
        self.chat_connected = False
        if self.badge_worker is not None:
            self.badge_worker.stop()
        if self.emote_worker is not None:
            self.emote_worker.stop()
        if self.badge_worker is not None:
            self.badge_worker.wait(35000)
        if self.emote_worker is not None:
            self.emote_worker.wait(8000)
        if self.send_worker is not None:
            self.send_worker.wait(20000)
