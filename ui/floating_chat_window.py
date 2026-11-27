from i18n import tr
"""Secondary chat display with compact live indicators; no Twitch connection."""
from themes.component_colors import component_color, component_qss
import ctypes
import sys
from datetime import datetime, timezone
from ctypes import wintypes

from PySide6.QtCore import Qt, QUrl, QTimer, QPoint, QPointF, QSize, QRectF
from PySide6.QtGui import QTextCursor, QTextDocument, QPainter, QPen, QColor, QPixmap, QIcon
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTextBrowser,
    QCheckBox, QSlider, QSpinBox, QFrame, QPushButton, QSizePolicy,
)


class FloatingToggle(QCheckBox):
    """Compact painted switch; retains native checkbox signals and keyboard use."""
    def __init__(self, text):
        super().__init__(text)
        self.setMinimumHeight(30)
        self.setMouseTracking(True)
        self._hover = False
        policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 52, 30)

    def minimumSizeHint(self):
        return QSize(100, 30)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        rect = self.fontMetrics().boundingRect(0, 0, max(1, width - 52), 1000,
                                               Qt.TextWordWrap, self.text())
        return max(30, rect.height() + 8)

    def switch_rect(self):
        return QRectF(self.width() - 42, (self.height() - 22) / 2, 40, 22)

    def hitButton(self, pos):
        return self.switch_rect().contains(pos)

    def _update_hover(self, pos=None):
        hover = self.isEnabled() and pos is not None and self.hitButton(pos)
        if hover != self._hover:
            self._hover = hover
            self.setCursor(Qt.PointingHandCursor if hover else Qt.ArrowCursor)
            self.update()

    def mouseMoveEvent(self, event):
        self._update_hover(event.position().toPoint())
        super().mouseMoveEvent(event)

    def enterEvent(self, event):
        self._update_hover(event.position().toPoint())
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._update_hover()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(1.0 if self.isEnabled() else 0.45)
        r = self.switch_rect()
        p.setPen(QPen(QColor(component_color('#B48CFF' if self._hover or self.hasFocus() else '#514264')), 1.5))
        p.setBrush(QColor(component_color('#69499B' if self.isChecked() else '#17131F')))
        p.drawRoundedRect(r, 11, 11)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#FFFFFF' if self.isChecked() else component_color('#AFA4C5')))
        p.drawEllipse(QRectF(r.x() + (22 if self.isChecked() else 4), r.y() + 4, 14, 14))
        p.setPen(QColor(component_color('#E9E4F1')))
        p.drawText(self.rect().adjusted(0, 0, -52, 0), Qt.AlignVCenter | Qt.AlignLeft | Qt.TextWordWrap, self.text())
        p.end()


class FloatingChatTitleBar(QFrame):
    """Compact draggable title bar, independent of the main window."""

    def __init__(self, window):
        super().__init__(window)
        self.host_window = window
        self.setObjectName('floatingTitleBar')
        self.setFixedHeight(34)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._drag_origin = None
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 0, 4, 0)
        row.setSpacing(2)
        self.caption = QLabel(tr('floating.title'))
        self.caption.setObjectName('floatingTitleCaption')
        self.caption.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        row.addWidget(self.caption, 1)
        self.audio_indicator = QLabel()
        self.audio_indicator.setObjectName('floatingAudioIndicator')
        self.audio_indicator.setFixedSize(24, 26)
        self.audio_indicator.setAlignment(Qt.AlignCenter)
        self.audio_indicator.setStyleSheet('''
            QLabel#floatingAudioIndicator { background: transparent; border: none; }
            QToolTip { background-color: #25252D; color: #F4F4F6;
                border: 1px solid #666670; padding: 5px; font-size: 12px; }
        ''')
        row.addWidget(self.audio_indicator)
        self.audio_indicator.hide()
        self.clip_button = QPushButton()
        self.clip_button.setObjectName('floatingTool')
        self.clip_button.setFixedSize(28, 26)
        self.clip_button.setIconSize(QSize(18, 18))
        self.clip_button.clicked.connect(window.trigger_clip)
        row.addWidget(self.clip_button)
        self.clip_button.hide()
        self.settings_button = QPushButton('⚙')
        self.settings_button.setObjectName('floatingTool')
        self.settings_button.setFixedSize(28, 26)
        self.settings_button.clicked.connect(window.toggle_settings)
        row.addWidget(self.settings_button)
        self.minimize_button = QPushButton('−')
        self.minimize_button.setObjectName('floatingTitleMinimize')
        self.minimize_button.setToolTip(tr('floating.minimize'))
        self.minimize_button.setFixedSize(34, 28)
        self.minimize_button.clicked.connect(window.showMinimized)
        row.addWidget(self.minimize_button)
        self.close_button = QPushButton('×')
        self.close_button.setObjectName('floatingTitleClose')
        self.close_button.setToolTip(tr('floating.close'))
        self.close_button.setFixedSize(34, 28)
        self.close_button.clicked.connect(window.close)
        row.addWidget(self.close_button)
        self.apply_theme_colors()

    def retranslate_ui(self):
        self.caption.setText(tr('floating.title'))
        self.settings_button.setToolTip(tr('floating.display_settings'))
        self.minimize_button.setToolTip(tr('floating.minimize'))
        self.close_button.setToolTip(tr('floating.close'))

    def apply_theme_colors(self):
        bg = component_color('#211B2C')
        border = component_color('#3B304B')
        fg = component_color('#E9E4F1')
        hover = component_color('#342B43')
        self.setStyleSheet(f"""
            QFrame#floatingTitleBar {{ background-color: {bg}; border: none;
                border-bottom: 1px solid {border}; }}
            QLabel#floatingTitleCaption {{ background: transparent; color: {fg};
                border: none; font-size: 12px; font-weight: 600; }}
            QPushButton#floatingTitleMinimize, QPushButton#floatingTitleClose, QPushButton#floatingTool {{
                background: transparent; color: {fg}; border: none;
                border-radius: 4px; font-size: 17px; }}
            QPushButton#floatingTitleMinimize:hover, QPushButton#floatingTool:hover {{ background-color: {hover}; }}
            QPushButton#floatingTitleClose:hover {{ background-color: #A52737; color: white; }}
        """)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            handle = self.host_window.windowHandle()
            if handle and handle.startSystemMove():
                event.accept()
                return
            self._drag_origin = event.globalPosition().toPoint() - self.host_window.pos()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_origin is not None and event.buttons() & Qt.LeftButton:
            self.host_window.move(event.globalPosition().toPoint() - self._drag_origin)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_origin = None
        super().mouseReleaseEvent(event)


class FloatingChatWindow(QWidget):
    EVENT_LABELS = {
        'follow': ('Follow', component_color('#54DDA8')),
        'sub': ('Sub', '#B48CFF'),
        'raid': ('Raid', component_color('#FFB65C')),
        'gift_sub': ('Gift Sub', component_color('#65C9F4')),
    }

    def __init__(self, chat_page):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.chat_page = chat_page
        self.config = chat_page.config
        self.clip_manager = getattr(chat_page, 'clip_manager', None)
        self.audio_trigger = getattr(chat_page, 'audio_trigger', None)
        self._clip_feedback = None
        self._clip_feedback_timer = QTimer(self)
        self._clip_feedback_timer.setSingleShot(True)
        self._clip_feedback_timer.timeout.connect(self._clear_clip_feedback)
        self._preferences_timer = QTimer(self)
        self._preferences_timer.setSingleShot(True)
        self._preferences_timer.timeout.connect(self._save_preferences)
        self._event_timers = {}
        self._event_lights = {}
        self._event_captions = {}
        self._last_event = {}
        self._topmost = True
        self._stream_started_at = None
        self._stream_live = None
        self.setWindowTitle(tr('floating.window_title'))
        self.resize(430, 560)
        self.setMinimumSize(260, 200)
        self.setAttribute(Qt.WA_DeleteOnClose, False)

        layout = QVBoxLayout(self)
        # La barre occupe toute la largeur ; seules les cartes gardent une marge.
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.title_bar = FloatingChatTitleBar(self)
        layout.addWidget(self.title_bar)

        content = QWidget(self)
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(10, 10, 10, 10)
        content_layout.setSpacing(8)
        layout.addWidget(content, 1)
        self.display_panel = QFrame(content)
        self.display_panel.setObjectName("floatingDisplayPanel")
        panel_layout = QVBoxLayout(self.display_panel)
        panel_layout.setContentsMargins(10, 8, 10, 8)
        panel_layout.setSpacing(6)
        content_layout.addWidget(self.display_panel)
        controls = QHBoxLayout()
        self.pin = FloatingToggle(tr('floating.pin'))
        self.pin.setChecked(self.config.get("chat", "floating_topmost", True))
        self.pin.toggled.connect(self._set_on_top)
        panel_layout.addWidget(self.pin)
        controls.addStretch()
        self.font_label = QLabel(tr('floating.font'))
        controls.addWidget(self.font_label)
        self.font_size = QSpinBox()
        self.font_size.setRange(10, 28)
        self.font_size.setValue(self.config.get("chat", "floating_font_size", 14))
        self.font_size.setSuffix(' px')
        self.font_size.valueChanged.connect(self.refresh)
        controls.addWidget(self.font_size)
        panel_layout.addLayout(controls)

        opacity_row = QHBoxLayout()
        self.opacity_label = QLabel(tr('floating.opacity'))
        opacity_row.addWidget(self.opacity_label)
        self.opacity = QSlider(Qt.Horizontal)
        self.opacity.setRange(35, 100)
        self.opacity.setValue(self.config.get("chat", "floating_opacity", 100))
        self.opacity.valueChanged.connect(lambda value: self.setWindowOpacity(value / 100))
        opacity_row.addWidget(self.opacity, 1)
        self.opacity_value = QLabel(f'{self.opacity.value()} %')
        self.opacity.valueChanged.connect(lambda value: self.opacity_value.setText(f'{value} %'))
        opacity_row.addWidget(self.opacity_value)
        panel_layout.addLayout(opacity_row)

        self.show_indicators = FloatingToggle(tr('floating.indicators'))
        self.show_indicators.setChecked(self.config.get("chat", "floating_indicators", True))
        panel_layout.addWidget(self.show_indicators)
        self._style_display_panel()
        self.display_panel.hide()

        # Card 1: compact indicators. Object names scope the stylesheet so
        # the application's global QSS does not affect other widgets.
        self.indicators = QFrame()
        self.indicators.setObjectName('floatingIndicatorsCard')
        self.indicators.setStyleSheet(component_qss('''
            QFrame#floatingIndicatorsCard {
                background-color: #211B2C;
                border: 1px solid #3B304B;
                border-radius: 10px;
            }
            QFrame#floatingIndicatorsCard QLabel { background: transparent; border: none; }
        '''))
        indicator_layout = QVBoxLayout(self.indicators)
        indicator_layout.setContentsMargins(12, 10, 12, 10)
        indicator_layout.setSpacing(7)
        status_row = QHBoxLayout()
        self.live_status = QLabel(tr('floating.status_unknown'))
        self.live_status.setStyleSheet(component_qss('color: #AFA4C5;'))
        self.live_status.setToolTip(tr('floating.status_waiting'))
        status_row.addWidget(self.live_status)
        status_row.addStretch()
        self.stream_timer_label = QLabel('◷ 00:00:00')
        self.stream_timer_label.setStyleSheet(component_qss('color: #D9CBE9;'))
        self.stream_timer_label.setToolTip(tr('floating.timer_tip'))
        status_row.addWidget(self.stream_timer_label)
        status_row.addStretch()
        self.viewer_count = QLabel(tr('floating.viewers_unknown'))
        self.viewer_count.setToolTip(tr('floating.viewers_tip'))
        status_row.addWidget(self.viewer_count)
        indicator_layout.addLayout(status_row)

        leds = QHBoxLayout()
        leds.setSpacing(8)
        for key, (name, color) in self.EVENT_LABELS.items():
            wrapper = QWidget()
            cell = QVBoxLayout(wrapper)
            cell.setContentsMargins(0, 0, 0, 0)
            cell.setSpacing(2)
            light = QLabel('●')
            light.setAlignment(Qt.AlignCenter)
            light.setStyleSheet(component_qss('color: #4D4857; font-size: 17px;'))
            light.setToolTip(tr('floating.event_none', name=name))
            label = QLabel(tr('floating.event_' + key))
            label.setAlignment(Qt.AlignCenter)
            label.setStyleSheet(component_qss('font-size: 10px; color: #AFA4C5;'))
            cell.addWidget(light)
            cell.addWidget(label)
            self._event_captions[key] = label
            leds.addWidget(wrapper, 1)
            self._event_lights[key] = light
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(lambda event_key=key: self._clear_event(event_key))
            self._event_timers[key] = timer
        indicator_layout.addLayout(leds)
        content_layout.addWidget(self.indicators)
        self.show_indicators.toggled.connect(self.indicators.setVisible)

        # Card 2: chat. Keep the existing QTextBrowser object and rendering
        # path, so message synchronization and badge resources remain intact.
        self.chat_card = QFrame()
        self.chat_card.setObjectName('floatingChatCard')
        self.chat_card.setStyleSheet(component_qss('''
            QFrame#floatingChatCard {
                background-color: #1C1725;
                border: 1px solid #342B43;
                border-radius: 10px;
            }
            QFrame#floatingChatCard QLabel { background: transparent; border: none; }
        '''))
        chat_layout = QVBoxLayout(self.chat_card)
        chat_layout.setContentsMargins(10, 9, 10, 9)
        chat_layout.setSpacing(6)
        self.chat_heading = QLabel(tr('floating.chat_heading'))
        self.chat_heading.setStyleSheet(component_qss('color: #C9B9DC; font-size: 11px; font-weight: 600;'))
        chat_layout.addWidget(self.chat_heading)
        self.viewer = QTextBrowser()
        self.viewer.setOpenExternalLinks(False)
        self.viewer.setFrameShape(QFrame.NoFrame)
        self.viewer.setStyleSheet('QTextBrowser { background: transparent; border: none; }')
        chat_layout.addWidget(self.viewer, 1)
        content_layout.addWidget(self.chat_card, 1)

        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(1000)
        self._clock_timer.timeout.connect(self._update_stream_timer)
        self._clock_timer.start()
        self._set_on_top(self.pin.isChecked())
        self.setWindowOpacity(self.opacity.value() / 100)
        self.indicators.setVisible(self.show_indicators.isChecked())
        for signal in (self.pin.toggled, self.font_size.valueChanged,
                       self.opacity.valueChanged, self.show_indicators.toggled):
            signal.connect(self._queue_preferences)
        if self.clip_manager is not None:
            self.clip_manager.state_changed.connect(self.refresh_clip_button)
            self.clip_manager.saved.connect(self._clip_saved)
            self.clip_manager.error.connect(self._clip_error)
        if self.audio_trigger is not None:
            self.audio_trigger.changed.connect(self.refresh_audio_indicator)
        self.title_bar.retranslate_ui()
        self.refresh_clip_button()
        self.refresh()

    def _style_display_panel(self):
        self.display_panel.setStyleSheet(component_qss("""
            QFrame#floatingDisplayPanel { background: #211B2C; border: 1px solid #3B304B; border-radius: 10px; }
            QFrame#floatingDisplayPanel QLabel { background: transparent; border: none; color: #E9E4F1; }
            QFrame#floatingDisplayPanel QSpinBox { background: #17131F; color: #E9E4F1; border: 1px solid #514264; border-radius: 6px; padding: 4px; min-height: 22px; }
            QFrame#floatingDisplayPanel QSlider::groove:horizontal { height: 6px; background: #17131F; border-radius: 3px; }
            QFrame#floatingDisplayPanel QSlider::sub-page:horizontal { background: #69499B; border-radius: 3px; }
            QFrame#floatingDisplayPanel QSlider::add-page:horizontal { background: #514264; border-radius: 3px; }
            QFrame#floatingDisplayPanel QSlider::handle:horizontal { background: #B48CFF; border: 1px solid #E9E4F1; width: 14px; margin: -5px 0; border-radius: 7px; }
            QFrame#floatingDisplayPanel QSlider::handle:horizontal:hover { background: #E9E4F1; }
            QFrame#floatingDisplayPanel QSlider:focus { border: 1px solid #B48CFF; border-radius: 4px; }
        """))
        self.pin.update()
        self.show_indicators.update()

    def toggle_settings(self):
        self.display_panel.setVisible(self.display_panel.isHidden())

    def _queue_preferences(self, *_):
        for key, value in (("floating_topmost", self.pin.isChecked()),
                           ("floating_font_size", self.font_size.value()),
                           ("floating_opacity", self.opacity.value()),
                           ("floating_indicators", self.show_indicators.isChecked())):
            self.config.set("chat", key, value)
        self._preferences_timer.start(250)

    def _save_preferences(self):
        try:
            self.config.save()
        except OSError as exc:
            print(f"Floating chat preferences: {exc}")

    def trigger_clip(self):
        if self.clip_manager is not None:
            self._clip_feedback = None
            self._clip_feedback_timer.stop()
            self.clip_manager.trigger()

    def _clear_clip_feedback(self):
        self._clip_feedback = None
        self.refresh_clip_button()

    def _clip_saved(self, path):
        if self.config.get('clips', 'show_notifications'):
            self._clip_feedback = 'success'
            self._clip_feedback_timer.start(2500)
        self.refresh_clip_button()

    def _clip_error(self, message):
        if message == 'Tampon démarré hors MichiLive : arrêt refusé.':
            return
        self._clip_feedback = 'error'
        self._clip_feedback_timer.start(2500)
        self.refresh_clip_button()

    def refresh_audio_indicator(self, *_):
        audio = self.audio_trigger
        manager = self.clip_manager
        label = self.title_bar.audio_indicator
        visible = bool(audio and manager and self.config.get('clips', 'enabled'))
        label.setVisible(visible)
        if not visible:
            return
        if audio.testing:
            state = 'testing'
        elif not audio.enabled():
            state = 'off'
        elif not manager.connected or manager.active is not True or not audio.settings()[0]:
            state = 'waiting'
        else:
            state = audio.status
            if state == 'off':
                state = 'waiting'
        colors = {'off': '#A0A0AD', 'ready': '#76E4BA',
                  'waiting': '#FFB65C', 'connecting': '#FFB65C',
                  'testing': '#FFB65C', 'missing': '#EF6675', 'error': '#EF6675'}
        if state not in colors:
            state = 'waiting'
        pix = QPixmap(36, 36)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.scale(2, 2)
        painter.setPen(QPen(QColor(colors[state]), 1.7, Qt.SolidLine, Qt.RoundCap))
        for x, half_height in ((2, 2), (5.5, 5), (9, 7), (12.5, 4), (16, 2)):
            painter.drawLine(QPointF(x, 9 - half_height), QPointF(x, 9 + half_height))
        painter.end()
        pix.setDevicePixelRatio(2)
        label.setPixmap(pix)
        tip = tr('audio.title') + ' : ' + tr('audio.status.' + state)
        label.setToolTip(tip)
        label.setAccessibleName(tip)

    def refresh_clip_button(self, *_):
        self.refresh_audio_indicator()
        manager = self.clip_manager
        button = self.title_bar.clip_button
        visible = bool(manager and self.config.get('clips', 'enabled') and
                       self.config.get('clips', 'show_floating_button'))
        button.setVisible(visible)
        if not visible:
            return
        state = (manager.phase if manager.busy else 'disconnected' if not manager.connected
                 else 'active' if manager.active is True else 'stopped' if manager.active is False else 'unknown')
        feedback = None if manager.busy else self._clip_feedback
        color = ('#76E4BA' if feedback == 'success' else '#EF6675' if feedback == 'error'
                 else '#FFB65C' if manager.busy else component_color('#E9E4F1') if state == 'active'
                 else component_color('#AFA4C5'))
        pix = QPixmap(36, 36)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.scale(2, 2)
        painter.setPen(QPen(QColor(color), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if feedback == 'success':
            painter.drawLine(3, 9, 7, 13)
            painter.drawLine(7, 13, 15, 5)
        else:
            painter.drawRect(2, 8, 14, 8)
            painter.drawLine(2, 8, 15, 3)
            painter.drawLine(2, 5, 14, 1)
            painter.drawLine(6, 4, 8, 6)
            painter.drawLine(11, 2, 13, 4)
        painter.end()
        pix.setDevicePixelRatio(2)
        button.setIcon(QIcon(pix))
        button.setEnabled(state == 'active')
        tip = tr('floating.clip_' + feedback) if feedback else tr('clips.capture') if state == 'active' else tr('clips.state.' + state)
        button.setToolTip(tip)
        button.setAccessibleName(tr('clips.capture'))

    def retranslate_ui(self):
        """Update visible text only; keep chat, timers and overlay settings intact."""
        self.setWindowTitle(tr('floating.window_title'))
        self.title_bar.retranslate_ui()
        self.refresh_clip_button()
        self.pin.setText(tr('floating.pin'))
        self.font_label.setText(tr('floating.font'))
        self.opacity_label.setText(tr('floating.opacity'))
        self.show_indicators.setText(tr('floating.indicators'))
        self.live_status.setToolTip(tr('floating.status_waiting'))
        self.stream_timer_label.setToolTip(tr('floating.timer_tip'))
        self.viewer_count.setToolTip(tr('floating.viewers_tip'))
        self.chat_heading.setText(tr('floating.chat_heading'))
        if self._stream_live is False:
            self.live_status.setText(tr('floating.offline'))
        elif self._stream_live is None:
            self.live_status.setText(tr('floating.unavailable'))
        for key, label in self._event_captions.items():
            label.setText(tr('floating.event_' + key))
            light = self._event_lights[key]
            if not self._event_timers[key].isActive():
                light.setToolTip(tr('floating.event_none', name=label.text()))

    def apply_theme_colors(self):
        self.title_bar.apply_theme_colors()
        self._style_display_panel()
        self.refresh_clip_button()
        self.indicators.setStyleSheet(component_qss('''
            QFrame#floatingIndicatorsCard { background-color: #211B2C; border: 1px solid #3B304B; border-radius: 10px; }
            QFrame#floatingIndicatorsCard QLabel { background: transparent; border: none; }
        '''))
        self.chat_card.setStyleSheet(component_qss('''
            QFrame#floatingChatCard { background-color: #1C1725; border: 1px solid #342B43; border-radius: 10px; }
            QFrame#floatingChatCard QLabel { background: transparent; border: none; }
        '''))
        self.chat_heading.setStyleSheet(component_qss('color: #C9B9DC; font-size: 11px; font-weight: 600;'))
        self.stream_timer_label.setStyleSheet(component_qss('color: #D9CBE9;'))
        self.live_status.setStyleSheet(component_qss("color: #E58B91; font-weight: 600;" if self._stream_live is True else "color: #AFA4C5;"))
        for key, label in self._event_captions.items():
            label.setStyleSheet(component_qss('font-size: 10px; color: #AFA4C5;'))
        for key, light in self._event_lights.items():
            if self._event_timers[key].isActive():
                name, color = self.EVENT_LABELS[key]
                light.setStyleSheet(f'color: {component_color(color)}; font-size: 17px; font-weight: bold;')
            else:
                light.setStyleSheet(component_qss('color: #4D4857; font-size: 17px;'))
        self.refresh()

    def _set_on_top(self, enabled):
        self._topmost = bool(enabled)
        if sys.platform == 'win32':
            user32 = ctypes.WinDLL('user32', use_last_error=True)
            fn = user32.SetWindowPos
            fn.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                           ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
            fn.restype = wintypes.BOOL
            result = fn(wintypes.HWND(int(self.winId())),
                        wintypes.HWND(-1 if enabled else -2),
                        0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
            if not result:
                raise ctypes.WinError(ctypes.get_last_error())
        else:
            geometry = self.geometry()
            was_visible = self.isVisible()
            self.setWindowFlag(Qt.WindowStaysOnTopHint, enabled)
            self.setGeometry(geometry)
            if was_visible:
                self.show()

    def update_stream_data(self, data):
        """Receive cached or fresh Twitch status from the central service."""
        self.set_stream_status(data.get('is_live'), data.get('viewers'), data.get('started_at'))

    def set_stream_status(self, is_live, viewers=None, started_at=None):
        """Unknown status is distinct from an offline channel."""
        self._stream_live = is_live
        self._stream_started_at = None
        if is_live is True:
            self.live_status.setText('● LIVE')
            self.live_status.setStyleSheet(component_qss('color: #E58B91; font-weight: 600;'))
            if isinstance(started_at, str):
                try:
                    parsed = datetime.fromisoformat(started_at.replace('Z', '+00:00'))
                    if parsed.tzinfo is not None:
                        self._stream_started_at = parsed.astimezone(timezone.utc)
                except ValueError:
                    pass
        elif is_live is False:
            self.live_status.setText(tr('floating.offline'))
            self.live_status.setStyleSheet(component_qss('color: #AFA4C5;'))
        else:
            self.live_status.setText(tr('floating.unavailable'))
            self.live_status.setStyleSheet(component_qss('color: #AFA4C5;'))
        self.viewer_count.setText(
            f'♙ {viewers}' if is_live is True and isinstance(viewers, int) and viewers >= 0 else '♙ —'
        )
        self._update_stream_timer()

    def _update_stream_timer(self):
        if self._stream_live is False:
            self.stream_timer_label.setText('◷ 00:00:00')
            return
        if self._stream_live is not True or self._stream_started_at is None:
            self.stream_timer_label.setText('◷ —')
            return
        elapsed = max(0, int((datetime.now(timezone.utc) - self._stream_started_at).total_seconds()))
        hours, rem = divmod(elapsed, 3600)
        minutes, seconds = divmod(rem, 60)
        self.stream_timer_label.setText(f'◷ {hours:02d}:{minutes:02d}:{seconds:02d}')

    def notify_event(self, event_type, description=None, duration_seconds=10):
        """Light one event LED. Call from the GUI thread when an actual event arrives."""
        key = str(event_type).lower().replace('-', '_')
        if key not in self._event_lights:
            return
        name, color = self.EVENT_LABELS[key]
        light = self._event_lights[key]
        light.setStyleSheet(f'color: {color}; font-size: 17px; font-weight: bold;')
        light.setToolTip(description or tr('floating.event_latest', name=tr('floating.event_' + key)))
        self._event_timers[key].start(max(1, int(duration_seconds)) * 1000)

    def _clear_event(self, key):
        light = self._event_lights[key]
        light.setStyleSheet(component_qss('color: #4D4857; font-size: 17px;'))

    def refresh(self):
        if self.chat_page is None:
            return
        scrollbar = self.viewer.verticalScrollBar()
        at_bottom = scrollbar.value() >= scrollbar.maximum() - 25
        font_size = self.font_size.value()
        lines = '<br>'.join(self.chat_page._message_html(item) for item in self.chat_page.messages)
        self.chat_page._install_images(self.viewer.document())
        self.viewer.setHtml(
            f'<div style="font-size:{font_size}px;line-height:1.5;color:{component_color("#E9E4F1")}">{lines}</div>'
        )
        if at_bottom:
            self.viewer.moveCursor(QTextCursor.End)

    def nativeEvent(self, event_type, message):
        if sys.platform == 'win32' and event_type in ('windows_generic_MSG', 'windows_dispatcher_MSG'):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == 0x0084:  # WM_NCHITTEST
                # Let the OS handle resizing at the window perimeter.
                x = ctypes.c_short(msg.lParam & 0xFFFF).value
                y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                rect = self.frameGeometry()
                edge = 7
                left = x < rect.left() + edge
                right = x >= rect.right() - edge
                top = y < rect.top() + edge
                bottom = y >= rect.bottom() - edge
                hit = (13 if top and left else 14 if top and right else
                       16 if bottom and left else 17 if bottom and right else
                       12 if top else 15 if bottom else 10 if left else
                       11 if right else 0)
                if hit:
                    return True, hit
        return super().nativeEvent(event_type, message)

    def closeEvent(self, event):
        if self._preferences_timer.isActive():
            self._preferences_timer.stop()
            self._save_preferences()
        # Closing this window never disconnects Twitch or stops the command engine.
        event.accept()
