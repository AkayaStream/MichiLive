from pathlib import Path
from version import APP_VERSION
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap, QPainter, QPen, QColor, QIcon, QAction
from themes.theme_manager import load_theme, THEME_ALIASES
from themes.component_colors import set_component_theme
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton,
    QStackedWidget, QTabWidget, QVBoxLayout, QWidget, QSystemTrayIcon, QMenu, QScrollArea,
)
from i18n import tr, set_language
from ui.title_bar import MichiTitleBar
from ui.settings_page import SettingsPage
from ui.chat_page import ChatPage
from ui.events_page import EventsPage
from ui.log_page import LogPage
from core.config_manager import ConfigManager
from core.twitch_service import TwitchService
from ui.dashboard_page import DashboardPage
from ui.help_dialog import HelpDialog
from ui.commands_page import CommandsPage
from ui.applications_page import ApplicationsPage
from themes.palettes import STATUS_COLORS as THEME_STATUS_COLORS, PALETTES
from core.obs_service import OBSService
from core.clip_manager import ClipManager
from core.audio_trigger import AudioTrigger
from core.global_hotkey import GlobalHotkey, HOTKEY_ID, WM_HOTKEY


class MainWindow(QMainWindow):
    STATUS_LABELS = {
        'disconnected': 'services.disconnected',
        'checking': 'services.checking',
        'connecting': 'services.connecting',
        'authorized': 'services.authorized',
        'connected': 'services.connected',
        'error': 'services.error',
    }
    STATUS_COLORS = THEME_STATUS_COLORS['purple']

    def __init__(self, config: ConfigManager):
        super().__init__()
        self.config = config
        set_language(config.get("general", "language") or "fr")
        self.active_theme = THEME_ALIASES.get(str(config.get("general", "theme") or "purple"), str(config.get("general", "theme") or "purple"))
        set_component_theme(self.active_theme)
        self.STATUS_COLORS = THEME_STATUS_COLORS.get(self.active_theme, THEME_STATUS_COLORS["purple"])
        self.twitch_client_id = 'xhwqzwjin3ofhq4s0j7suux0b2gpav'
        self.twitch_service = TwitchService(self.twitch_client_id, self)
        self.obs_service = OBSService(self.config, self)
        self.clip_manager = ClipManager(self.config, self.obs_service, self)
        self.audio_trigger = AudioTrigger(self.clip_manager, self)
        self.global_hotkey = GlobalHotkey()
        self._hotkey_editing = False
        self.setWindowTitle(f'MichiLive — V{APP_VERSION}')
        self.setWindowFlags(self.windowFlags() | Qt.FramelessWindowHint)
        self.resize(1100, 700)
        self.setMinimumSize(850, 550)
        self.pages = QStackedWidget()
        self.nav_buttons = []
        self.service_labels = {}
        self.service_states = {'twitch': 'disconnected', 'obs': 'disconnected'}
        self.chat_page = None
        self.setup_ui()
        self.setup_tray()
        self.commands_page.bind_clips(self.clip_manager)
        self.commands_page.bind_audio(self.audio_trigger)
        self.settings_page.audio_configure.clicked.connect(self.commands_page.configure_audio)
        self.settings_page.clips_changed.connect(self.commands_page.refresh_clips)
        self.settings_page.clips_changed.connect(self.clip_manager.apply_settings)
        self.settings_page.clips_changed.connect(self.refresh_floating_clips)
        self.settings_page.clips_changed.connect(self.refresh_global_hotkey)
        self.settings_page.hotkey_editing.connect(self.set_hotkey_editing)
        QApplication.instance().aboutToQuit.connect(self.global_hotkey.clear)
        QTimer.singleShot(0, self.refresh_global_hotkey)
        self.twitch_service.stream_updated.connect(self.clip_manager.update_stream)
        self.obs_service.status_changed.connect(lambda state: self.update_service_status('obs', state))
        QTimer.singleShot(0, self.obs_service.start)
        QTimer.singleShot(0, self.twitch_service.start)

    def set_hotkey_editing(self, editing):
        self._hotkey_editing = editing
        self.refresh_global_hotkey()

    def refresh_global_hotkey(self):
        if self._hotkey_editing or not self.config.get("clips", "enabled") or not self.config.get("clips", "hotkey_enabled"):
            self.global_hotkey.clear()
            status = "disabled"
        else:
            status = self.global_hotkey.register(int(self.winId()), self.config.get("clips", "hotkey"))
        self.settings_page.set_hotkey_status(status)
        self.commands_page.set_hotkey_status(status)

    def refresh_floating_clips(self):
        if self.chat_page is not None and self.chat_page.floating_window is not None:
            self.chat_page.floating_window.refresh_clip_button()

    def setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.title_bar = MichiTitleBar(self)
        self.title_bar.apply_theme(self.active_theme)
        outer.addWidget(self.title_bar)
        content = QWidget()
        layout = QHBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        outer.addWidget(content, 1)
        sidebar = QFrame()
        sidebar.setObjectName('sidebar')
        sidebar.setFixedWidth(230)
        self.sidebar = sidebar
        sidebar_outer = QVBoxLayout(sidebar)
        sidebar_outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setObjectName('sidebarScroll')
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sidebar_outer.addWidget(scroll)
        body = QWidget()
        body.setObjectName('sidebarBody')
        scroll.setWidget(body)
        sidebar_layout = QVBoxLayout(body)
        sidebar_layout.setContentsMargins(14, 16, 14, 14)
        sidebar_layout.setSpacing(5)
        # Le splash screen conserve le logo officiel ; seul celui de la sidebar varie.
        logo = QLabel()
        logo.setObjectName('michiBrandLogo')
        logo.setStyleSheet('QLabel#michiBrandLogo { background: transparent; background-color: transparent; border: none; }')
        logo.setAutoFillBackground(False)
        logo.setAlignment(Qt.AlignCenter)
        logo.setFixedSize(150, 150)
        self.brand_logo = logo
        self.update_brand_logo()
        sidebar_layout.addWidget(logo, 0, Qt.AlignHCenter)
        sidebar_layout.addSpacing(8)
        sections = [
            ('Tableau de bord', 'Bienvenue dans MichiLive'),
            ('Chat / Événements', 'Chat Twitch, événements et journal de MichiLive'),
            ('Commandes', 'Commandes et actions Twitch, OBS et VTuber'),
            ('Applications', 'Lance tes outils de streaming depuis MichiLive'),
            ('Paramètres', 'Configuration de MichiLive'),
        ]
        self.nav_sections = sections
        for index, (name, description) in enumerate(sections):
            button = QPushButton(name)
            button.setObjectName('navButton')
            button.setCheckable(True)
            button.setMinimumHeight(38)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda checked=False, i=index: self.change_page(i))
            sidebar_layout.addWidget(button)
            self.nav_buttons.append(button)
            if name == 'Tableau de bord':
                page = DashboardPage(self.twitch_client_id)
                self.dashboard_page = page
                page.help_requested.connect(self.open_help_dialog)
                page.twitch_status_changed.connect(
                    lambda state: self.update_service_status('twitch', state)
                )
            elif name == 'Chat / Événements':
                page = self.create_chat_events_page()
            elif name == 'Commandes':
                page = CommandsPage()
                self.commands_page = page
            elif name == 'Applications':
                page = ApplicationsPage(self.config)
                self.applications_page = page
            elif name == 'Paramètres':
                page = SettingsPage(self.config, self.twitch_client_id)
                self.settings_page = page
                page.theme_changed.connect(self.apply_theme)
                page.language_changed.connect(self.retranslate_ui)
            else:
                page = self.create_page(name, description)
            self.pages.addWidget(page)
        sidebar_layout.addSpacing(18)
        sidebar_layout.addStretch(1)
        self.services_card = QFrame()
        self.services_card.setObjectName('sidebarServicesCard')
        services_layout = QVBoxLayout(self.services_card)
        services_layout.setContentsMargins(10, 10, 10, 10)
        services_layout.setSpacing(7)
        sidebar_layout.addWidget(self.services_card)
        services_title = QLabel('ÉTAT DES SERVICES')
        self.services_title = services_title
        services_title.setObjectName('servicesTitle')
        services_layout.addWidget(services_title)
        self.service_labels['twitch'] = QLabel()
        self.service_labels['twitch'].setObjectName('serviceStatus')
        services_layout.addWidget(self.service_labels['twitch'])
        self.service_labels['obs'] = QLabel()
        self.service_labels['obs'].setObjectName('serviceStatus')
        services_layout.addWidget(self.service_labels['obs'])
        self.update_service_status('twitch', 'disconnected')
        self.update_service_status('obs', 'disconnected')
        self.live_status_label = QLabel()
        self.live_status_label.setObjectName('serviceStatus')
        services_layout.addWidget(self.live_status_label)
        self.twitch_service.stream_updated.connect(self.update_live_status)
        self.update_live_status(self.twitch_service.stream_data)
        sidebar_layout.addSpacing(7)
        quit_button = QPushButton('Quitter MichiLive')
        quit_button.setObjectName('quitButton')
        self.quit_button = quit_button
        self.update_quit_icon()
        quit_button.clicked.connect(self.close)
        sidebar_layout.addWidget(quit_button)
        layout.addWidget(sidebar)
        layout.addWidget(self.pages, 1)
        self.change_page(0)
        self.refresh_local_theme()
        self.retranslate_ui()
        self.commands_page.bind_event_reactions(self.twitch_service)
        self.commands_page.local_command_requested.connect(self.twitch_service.execute_local)
        self.commands_page.shoutout_requested.connect(self.twitch_service.send_shoutout)
        self.commands_page.poll_requested.connect(
            self.twitch_service.create_poll
        )
        self.commands_page.stream_edit_requested.connect(self.open_stream_dialog)
        self.commands_page.obs_scene_requested.connect(self.obs_service.change_scene)
        self.commands_page.raid_settings_changed.connect(
            self.twitch_service.set_raid_settings
        )
        self.commands_page.rewards_refresh_requested.connect(
            self.twitch_service.fetch_rewards
        )
        self.twitch_service.rewards_loaded.connect(self.commands_page.set_rewards)
        self.twitch_service.rewards_failed.connect(self.commands_page.set_rewards_error)
        self.commands_page.reward_reactions_changed.connect(
            self.twitch_service.set_reward_reactions
        )

        self.twitch_service.set_raid_settings(
            self.commands_page.raid_settings
        )
        self.obs_service.scenes_updated.connect(self.commands_page.set_obs_scenes)
        self.obs_service.inputs_updated.connect(self.commands_page.set_obs_inputs)
        self.commands_page.automation_refresh_requested.connect(self.obs_service.request_scenes)
        self.commands_page.automation_settings_changed.connect(self.obs_service.set_automation_settings)
        self.obs_service.set_automation_settings(self.commands_page.automation_settings)
        self.obs_service.status_changed.connect(self.commands_page.set_obs_status)
        self.twitch_service.status_changed.connect(self._twitch_chat_status)

    def retranslate_ui(self, language=None):
        """Met à jour la navigation et les paramètres sans recréer les pages."""
        if language is not None:
            set_language(language)
        keys = ("nav.dashboard", "nav.chat_events", "nav.commands", "nav.applications", "nav.settings")
        for button, key in zip(self.nav_buttons, keys):
            button.setText(tr(key))
        self.services_title.setText(tr("nav.services"))
        # Rafraîchit les états existants sans toucher aux connexions Twitch/OBS.
        for service, state in self.service_states.items():
            self.update_service_status(service, state)
        self.update_live_status(self.twitch_service.stream_data)
        self.quit_button.setText(tr("tray.quit"))
        if hasattr(self, "tray_show_action"):
            self.tray_show_action.setText(tr("tray.show"))
            self.tray_quit_action.setText(tr("tray.quit"))
        if hasattr(self, "settings_page"):
            self.settings_page.retranslate_ui()
        if hasattr(self, "dashboard_page"):
            self.dashboard_page.retranslate_ui()
        if hasattr(self, "commands_page"):
            self.commands_page.retranslate_ui()
        if self.chat_page is not None:
            self.chat_page.retranslate_ui()
        if hasattr(self, "events_page"):
            self.events_page.retranslate_ui()
        if hasattr(self, "log_page"):
            self.log_page.retranslate_ui()
        if hasattr(self, "applications_page"):
            self.applications_page.retranslate_ui()
        if hasattr(self, "chat_events_tabs"):
            for index, key in enumerate(("settings.chat", "nav.events", "nav.logs")):
                self.chat_events_tabs.setTabText(index, tr(key))

    def setup_tray(self):
        """Zone de notification, uniquement si elle est disponible sur ce PC."""
        self.tray_icon = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setIcon(QApplication.instance().windowIcon())
        self.tray_icon.setToolTip("MichiLive")
        menu = QMenu(self)
        show_action = QAction("Ouvrir MichiLive", self)
        self.tray_show_action = show_action
        show_action.triggered.connect(self.restore_from_tray)
        menu.addAction(show_action)
        menu.addSeparator()
        quit_action = QAction("Quitter MichiLive", self)
        self.tray_quit_action = quit_action
        quit_action.triggered.connect(self.close)
        menu.addAction(quit_action)
        self.tray_icon.setContextMenu(menu)
        self.tray_icon.activated.connect(self.on_tray_activated)
        self.tray_icon.show()

    def restore_from_tray(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            self.restore_from_tray()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == event.Type.WindowStateChange:
            if (self.isMinimized()
                    and bool(self.config.get("general", "minimize_to_tray"))
                    and self.tray_icon is not None
                    and self.tray_icon.isVisible()):
                QTimer.singleShot(0, self.hide)

    def update_brand_logo(self):
        """Met à jour uniquement le logo de la barre latérale selon le thème."""
        names = {
            'red': 'michilive_logo.png',
            'purple': 'michilive_logo_purple.png',
            'cyan': 'michilive_logo_cyan.png',
            'gold': 'michilive_logo_gold.png',
            'sakura': 'michilive_logo_sakura.png',
        }
        assets = Path(__file__).resolve().parent.parent / 'assets'
        filename = names.get(self.active_theme, 'michilive_logo.png')
        path = assets / filename
        if not path.is_file():
            path = assets / 'michilive_logo.png'
        pixmap = QPixmap(str(path))
        if not pixmap.isNull():
            self.brand_logo.setPixmap(pixmap.scaled(
                self.brand_logo.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
            ))
            self.brand_logo.setText('')
        else:
            self.brand_logo.clear()
            self.brand_logo.setText('MichiLive')

    def apply_theme(self, theme_name):
        theme_name = THEME_ALIASES.get(str(theme_name), str(theme_name))
        base_dir = Path(__file__).resolve().parent.parent
        if not load_theme(QApplication.instance(), base_dir, theme_name):
            return
        self.active_theme = theme_name
        self.title_bar.apply_theme(theme_name)
        set_component_theme(theme_name)
        self.STATUS_COLORS = THEME_STATUS_COLORS.get(theme_name, THEME_STATUS_COLORS["purple"])
        self.refresh_local_theme()

    def update_quit_icon(self):
        """Icône Power vectorielle, indépendante des glyphes de la police."""
        colors = {
            'red': '#f18b9a', 'purple': '#c5a3ff',
            'cyan': '#69dbe9', 'gold': '#e7c67c',
            'sakura': '#f5a9c8',
        }
        color = QColor(colors.get(self.active_theme, '#f18b9a'))
        pixmap = QPixmap(20, 20)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(color, 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        # Cercle ouvert et trait vertical : symbole d'alimentation standard.
        painter.drawArc(3, 3, 14, 14, 135 * 16, 270 * 16)
        painter.drawLine(10, 1, 10, 10)
        painter.end()
        self.quit_button.setIcon(QIcon(pixmap))
        self.quit_button.setIconSize(pixmap.size())

    def update_sidebar_design(self):
        c = PALETTES.get(self.active_theme, PALETTES['purple'])
        self.sidebar.setStyleSheet(f"""
            QFrame#sidebar {{ background: {c['surface']}; border-right: 1px solid {c['border']}; }}
            QScrollArea#sidebarScroll, QWidget#sidebarBody {{ background: {c['surface']}; border: none; }}
            QScrollArea#sidebarScroll > QWidget > QWidget {{ background: {c['surface']}; }}
            QFrame#sidebarServicesCard {{ background: {c['background']}; border: 1px solid {c['border']}; border-radius: 9px; }}
            QLabel#servicesTitle {{ background: transparent; color: {c['text']}; font-size: 11px; font-weight: 600; }}
            QPushButton#navButton {{ background: transparent; color: {c['text']}; border: 1px solid transparent; border-radius: 8px; padding: 7px 9px; text-align: left; font-size: 14px; }}
            QPushButton#navButton:hover {{ background: {c['background']}; border-color: {c['border']}; }}
            QPushButton#navButton:checked {{ background: {c['accent']}; color: white; font-weight: bold; }}
            QPushButton#navButton:focus {{ border-color: {c['accent_hover']}; }}
            QScrollBar:vertical {{ background: {c['surface']}; width: 6px; margin: 0; }}
            QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 3px; min-height: 20px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        """)
        self.update_navigation_icons()

    def update_navigation_icons(self):
        c = PALETTES.get(self.active_theme, PALETTES['purple'])
        for index, button in enumerate(self.nav_buttons):
            pixmap = QPixmap(36, 36)
            pixmap.setDevicePixelRatio(2)
            pixmap.fill(Qt.transparent)
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(QColor('white' if button.isChecked() else c['text']), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            if index == 0:
                for x, y in ((2, 2), (10, 2), (2, 10), (10, 10)):
                    painter.drawRoundedRect(x, y, 6, 6, 1, 1)
            elif index == 1:
                painter.drawRoundedRect(2, 2, 14, 11, 3, 3)
                painter.drawLine(5, 13, 5, 16)
                painter.drawLine(5, 16, 9, 13)
                painter.drawLine(5, 6, 13, 6)
                painter.drawLine(5, 9, 11, 9)
            elif index == 2:
                painter.drawRoundedRect(1, 5, 16, 10, 4, 4)
                painter.drawLine(4, 10, 8, 10)
                painter.drawLine(6, 8, 6, 12)
                painter.drawPoint(12, 9)
                painter.drawPoint(14, 11)
            elif index == 3:
                painter.drawRoundedRect(2, 2, 14, 14, 2, 2)
                painter.drawLine(2, 6, 16, 6)
                painter.drawLine(6, 6, 6, 16)
            else:
                painter.drawEllipse(5, 5, 8, 8)
                painter.drawEllipse(7, 7, 4, 4)
                for x1, y1, x2, y2 in ((9,1,9,5),(9,13,9,17),(1,9,5,9),(13,9,17,9),(3,3,6,6),(12,12,15,15),(3,15,6,12),(12,6,15,3)):
                    painter.drawLine(x1,y1,x2,y2)
            painter.end()
            button.setIcon(QIcon(pixmap))
            from PySide6.QtCore import QSize
            button.setIconSize(QSize(18, 18))

    def refresh_local_theme(self):
        theme = self.active_theme
        self.update_brand_logo()
        self.update_quit_icon()
        self.update_sidebar_design()
        if hasattr(self, 'dashboard_page'):
            self.dashboard_page.apply_design(theme)
        if hasattr(self, 'applications_page'):
            self.applications_page.apply_theme(theme)
        if hasattr(self, 'settings_page'):
            self.settings_page.set_theme_colors(theme)
        if hasattr(self, 'commands_page'):
            self.commands_page.apply_design(theme)
        if hasattr(self, 'events_page'):
            self.events_page.apply_theme_colors(theme)
        if hasattr(self, 'chat_page') and self.chat_page is not None:
            from themes.palettes import CHAT_COLORS
            self.chat_page.theme_colors = CHAT_COLORS.get(theme, CHAT_COLORS['purple'])
            self.chat_page.apply_design(theme)
            self.chat_page._render()
            if self.chat_page.floating_window is not None:
                self.chat_page.floating_window.apply_theme_colors()
        if hasattr(self, 'log_page'):
            self.log_page.apply_theme_colors(theme)
        if hasattr(self, 'chat_events_tabs'):
            c = PALETTES.get(theme, PALETTES['purple'])
            self.chat_events_tabs.setStyleSheet(f"""
                QTabWidget#chatEventsTabs::pane {{ border: 1px solid {c['border']}; border-radius: 8px; }}
                QTabWidget#chatEventsTabs QTabBar::tab {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; border-top-left-radius: 7px; border-top-right-radius: 7px; padding: 10px 14px; margin-right: 3px; }}
                QTabWidget#chatEventsTabs QTabBar::tab:selected {{ background: {c['accent']}; color: white; }}
                QTabWidget#chatEventsTabs QTabBar::tab:hover:!selected {{ border-color: {c['accent_hover']}; }}
            """)
        for service, state in self.service_states.items():
            self.update_service_status(service, state)
        self.update_live_status(self.twitch_service.stream_data)

    def open_help_dialog(self, section="guide"):
        dialog = HelpDialog(self.active_theme, section, self)
        dialog.exec()
        dialog.deleteLater()

    def open_stream_dialog(self):
        from ui.stream_dialog import StreamDialog
        dialog = StreamDialog(self.twitch_service, self)
        dialog.exec()
        dialog.deleteLater()

    def _twitch_chat_status(self, status):
        if status == 'Connecté':
            state = 'connected'
        elif status in ('Connexion...', 'Reconnexion...'):
            state = 'connecting'
        elif status == 'Déconnecté':
            state = 'disconnected'
        else:
            state = 'error'
        self.update_service_status('twitch', state)

    def update_service_status(self, service, status):
        if service not in self.service_labels or status not in self.STATUS_LABELS:
            return
        self.service_states[service] = status
        names = {'twitch': 'Twitch', 'obs': 'OBS'}
        name = names.get(service, service)
        label_text = tr(self.STATUS_LABELS[status])
        color = '#e7bd73' if service == 'twitch' and status == 'authorized' else self.STATUS_COLORS[status]
        label = self.service_labels[service]
        neutral = PALETTES.get(self.active_theme, PALETTES['purple'])['text']
        label.setTextFormat(Qt.RichText)
        label.setText(f'<span style="color:{color}">●</span>  {name} : {label_text}')
        label.setStyleSheet(f'color: {neutral};background-color: transparent;')

    def update_live_status(self, data):
        live = data.get('is_live')
        key = 'live' if live is True else 'offline' if live is False else 'unknown'
        color = '#FF626B' if live is True else '#A0A0AD'
        self.live_status_label.setTextFormat(Qt.RichText)
        self.live_status_label.setText(f'<span style="color:{color}">●</span>  {tr("services.stream")} : {tr("services.stream_" + key)}')
        neutral = PALETTES.get(self.active_theme, PALETTES['purple'])['text']
        self.live_status_label.setStyleSheet(f'color: {neutral};background-color: transparent;')

    def create_page(self, title, description):
        page = QWidget()
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(40, 35, 40, 35)
        page_layout.setSpacing(15)
        heading = QLabel(title)
        heading.setObjectName('pageTitle')
        subtitle = QLabel(description)
        subtitle.setObjectName('pageSubtitle')
        subtitle.setWordWrap(True)
        page_layout.addWidget(heading)
        page_layout.addWidget(subtitle)
        page_layout.addStretch()
        return page

    def create_chat_events_page(self):
        page = QWidget()
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(40, 35, 40, 35)
        page_layout.setSpacing(15)
        heading = QLabel('Chat / Événements')
        heading.setObjectName('pageTitle')
        subtitle = QLabel('Retrouve les messages, événements et activités de MichiLive.')
        subtitle.setObjectName('pageSubtitle')
        subtitle.setWordWrap(True)
        page_layout.addWidget(heading)
        self.chat_events_tabs = QTabWidget()
        self.chat_events_tabs.setObjectName('chatEventsTabs')
        self.chat_page = ChatPage(self.config, self.twitch_client_id, self.twitch_service)
        self.chat_page.clip_manager = self.clip_manager
        self.chat_page.audio_trigger = self.audio_trigger
        self.chat_events_tabs.addTab(self.chat_page, 'Chat')
        self.events_page = EventsPage(self.twitch_service)
        self.chat_events_tabs.addTab(self.events_page, 'Événements')
        self.log_page = LogPage(self.twitch_service)
        self.chat_events_tabs.addTab(self.log_page, 'Journal')
        page_layout.addWidget(self.chat_events_tabs, 1)
        return page

    def change_page(self, index):
        self.pages.setCurrentIndex(index)
        for i, button in enumerate(self.nav_buttons):
            button.setChecked(i == index)
        self.update_navigation_icons()

    def nativeEvent(self, event_type, message):
        # Conserve le redimensionnement Windows sur les huit bords/coins
        # malgré la suppression de la décoration native.
        import sys
        if sys.platform == 'win32':
            from ctypes import wintypes
            msg = wintypes.MSG.from_address(int(message))
            hotkey = getattr(self, "global_hotkey", None)
            if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                if hotkey and hotkey.pair and not self._hotkey_editing:
                    mods, key = hotkey.pair
                    if (msg.lParam & 0xF) == mods and ((msg.lParam >> 16) & 0xFFFF) == key:
                        self.clip_manager.trigger()
                return True, 0
        if sys.platform == 'win32' and not self.isMaximized():
            import ctypes
            from ctypes import wintypes
            WM_NCHITTEST = 0x0084
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_NCHITTEST:
                # Coordonnées physiques écran, indépendantes du DPI Qt.
                rect = wintypes.RECT()
                ctypes.windll.user32.GetWindowRect(int(self.winId()), ctypes.byref(rect))
                x = ctypes.c_short(msg.lParam & 0xFFFF).value
                y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                edge = 7
                left, right = x < rect.left + edge, x >= rect.right - edge
                top, bottom = y < rect.top + edge, y >= rect.bottom - edge
                hit = (13 if top and left else 14 if top and right else
                       16 if bottom and left else 17 if bottom and right else
                       12 if top else 15 if bottom else 10 if left else 11 if right else 0)
                if hit:
                    return True, hit
        return super().nativeEvent(event_type, message)

    def closeEvent(self, event):
        self.global_hotkey.clear()
        if self.chat_page is not None:
            self.chat_page.shutdown()
        self.twitch_service.shutdown()
        self.audio_trigger.shutdown()
        self.clip_manager.shutdown()
        self.obs_service.shutdown()
        if self.tray_icon is not None:
            self.tray_icon.hide()
        super().closeEvent(event)
