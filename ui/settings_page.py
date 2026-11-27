from pathlib import Path
from PySide6.QtCore import Qt, QThread, Signal, QTimer, QUrl, QSize, QRectF
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtGui import QColor, QIcon, QPixmap, QPainter, QPen, QPainterPath
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QFormLayout, QTabWidget,
    QComboBox, QCheckBox, QLineEdit, QSpinBox,
    QPushButton, QLabel, QMessageBox, QGroupBox,
    QHBoxLayout, QGridLayout, QScrollArea, QFileDialog, QFrame, QButtonGroup, QToolButton, QSizePolicy
)
from i18n import tr, set_language
from core.config_manager import ConfigManager
from core.global_hotkey import DEFAULT_HOTKEY, parse_hotkey, hotkey_text
from themes.palettes import PALETTES
from integrations.twitch.oauth_manager import TwitchOAuthManager
import requests
import keyring
from core.obs_service import OBS_KEYRING_SERVICE, OBS_KEYRING_USER

# Couleurs standards proposées par Twitch pour les pseudos.
TWITCH_COLORS = [
    ("Bleu", "#0000FF"),
    ("Vert", "#008000"),
    ("Rouge", "#FF0000"),
    ("Bleu violet", "#8A2BE2"),
    ("Orange corail", "#FF7F50"),
    ("Vert printemps", "#00FF7F"),
    ("Jaune doré", "#DAA520"),
    ("Rose vif", "#FF69B4"),
    ("Orange rouge", "#FF4500"),
    ("Vert océan", "#2E8B57"),
    ("Brun chocolat", "#D2691E"),
    ("Bleu acier", "#5F9EA0"),
    ("Vert jaune", "#9ACD32"),
    ("Bleu royal", "#1E90FF"),
    ("Rouge brique", "#B22222"),
]

# Les couleurs standard sont envoyées sous leur nom Twitch, jamais sous leur code hex.
TWITCH_COLOR_NAMES = {
    "#0000FF": "blue", "#008000": "green", "#FF0000": "red",
    "#8A2BE2": "blue_violet", "#FF7F50": "coral", "#00FF7F": "spring_green",
    "#DAA520": "golden_rod", "#FF69B4": "hot_pink", "#FF4500": "orange_red",
    "#2E8B57": "sea_green", "#D2691E": "chocolate", "#5F9EA0": "cadet_blue",
    "#9ACD32": "yellow_green", "#1E90FF": "dodger_blue", "#B22222": "firebrick",
}


class TwitchColorWorker(QThread):
    succeeded = Signal(str, str)
    failed = Signal(str)

    def __init__(self, client_id, account, color):
        super().__init__()
        self.client_id = client_id
        self.account = account
        self.color = color

    def run(self):
        try:
            oauth = TwitchOAuthManager(self.client_id, self.account)
            identity = oauth.get_identity()
            if "user:manage:chat_color" not in identity.get("scopes", []):
                raise RuntimeError(
                    "Autorisation manquante : reconnecte ce compte depuis le tableau de bord "
                    "pour autoriser la modification de couleur."
                )
            if not identity.get("id"):
                raise RuntimeError("Identité Twitch incomplète.")
            token = oauth.get_access_token()
            if not token:
                raise RuntimeError("Token Twitch introuvable.")
            response = requests.put(
                "https://api.twitch.tv/helix/chat/color",
                headers={"Client-Id": self.client_id, "Authorization": f"Bearer {token}"},
                params={"user_id": identity["id"], "color": self.color},
                timeout=15,
            )
            if response.status_code != 204:
                if response.status_code == 401:
                    raise RuntimeError("Autorisation refusée : reconnecte ce compte Twitch.")
                if response.status_code == 400:
                    raise RuntimeError("Couleur refusée par Twitch pour ce compte.")
                if response.status_code == 403:
                    raise RuntimeError("Permission Twitch insuffisante pour modifier cette couleur.")
                response.raise_for_status()
                raise RuntimeError(f"Réponse Twitch inattendue : HTTP {response.status_code}.")
            self.succeeded.emit(self.account, self.color)
        except (requests.RequestException, RuntimeError, ValueError, KeyError) as error:
            if not self.isInterruptionRequested():
                self.failed.emit(str(error))


class HotkeyField(QLineEdit):
    editing = Signal(bool)

    def __init__(self):
        super().__init__()
        self.setReadOnly(True)
        self.value = DEFAULT_HOTKEY
        self.set_value(self.value)

    def set_value(self, value):
        self.value = DEFAULT_HOTKEY if value == "" else value
        self.setText(hotkey_text(self.value))

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.editing.emit(True)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.editing.emit(False)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            return super().keyPressEvent(event)
        if event.key() == Qt.Key.Key_Escape:
            self.clearFocus()
            return
        mods = sum(flag for qt, flag in ((Qt.KeyboardModifier.ControlModifier, 2), (Qt.KeyboardModifier.ShiftModifier, 4), (Qt.KeyboardModifier.AltModifier, 1), (Qt.KeyboardModifier.MetaModifier, 8)) if event.modifiers() & qt)
        key = event.nativeVirtualKey()
        value = f"{mods}:{key}"
        if parse_hotkey(value):
            self.set_value(value)
            self.clearFocus()
        event.accept()


class ToggleSwitch(QCheckBox):
    """Native checkbox semantics with a painted switch indicator."""
    def __init__(self, text=""):
        super().__init__(text)
        self.colors = PALETTES["purple"]
        self.setMouseTracking(True)
        self._switch_hover = False
        self.setMinimumHeight(32)
        policy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 58, 34)

    def minimumSizeHint(self):
        return QSize(150, 34)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        rect = self.fontMetrics().boundingRect(0, 0, max(1, width - 58), 1000, Qt.TextWordWrap, self.text())
        return max(34, rect.height() + 12)

    def switch_rect(self):
        return QRectF(self.width() - 44, (self.height() - 22) / 2, 42, 22)

    def hitButton(self, pos):
        return self.switch_rect().contains(pos)

    def _update_hover(self, pos=None):
        hover = self.isEnabled() and pos is not None and self.hitButton(pos)
        if hover != self._switch_hover:
            self._switch_hover = hover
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
        c = self.colors
        y = (self.height() - 22) / 2
        x = self.width() - 44
        p.setPen(QPen(QColor(c["accent_hover"] if self._switch_hover or self.hasFocus() else c["border"]), 1.5))
        p.setBrush(QColor(c["accent"] if self.isChecked() else c["background"]))
        p.drawRoundedRect(QRectF(x, y, 42, 22), 11, 11)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFFFFF" if self.isChecked() else c["text"]))
        p.drawEllipse(QRectF(x + (23 if self.isChecked() else 4), y + 4, 14, 14))
        p.setPen(QColor(c["text"]))
        p.drawText(self.rect().adjusted(0, 0, -54, 0), Qt.AlignVCenter | Qt.AlignLeft | Qt.TextWordWrap, self.text())
        p.end()


class ChoiceButtons(QWidget):
    """Exclusive choices with the subset of the existing combo API used here."""
    def __init__(self, previews=False):
        super().__init__()
        self.previews = previews
        self.values = []
        self.buttons = []
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(6)

    def addItem(self, text, value):
        b = QToolButton(self)
        b.setText(text)
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon if self.previews else Qt.ToolButtonTextOnly)
        b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        b.setMinimumHeight(82 if self.previews else 34)
        self.group.addButton(b, len(self.values))
        self.values.append(value)
        self.buttons.append(b)
        self.row.addWidget(b, 1)
        if self.previews:
            c = PALETTES[value]
            pix = QPixmap(76, 44)
            pix.fill(Qt.transparent)
            p = QPainter(pix)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor(c["border"]), 1))
            p.setBrush(QColor(c["background"]))
            p.drawRoundedRect(1, 1, 74, 42, 5, 5)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c["surface"]))
            p.drawRoundedRect(5, 5, 17, 34, 3, 3)
            p.drawRoundedRect(27, 14, 43, 18, 3, 3)
            p.setBrush(QColor(c["accent"]))
            p.drawRoundedRect(8, 17, 11, 5, 2, 2)
            p.drawRoundedRect(27, 5, 43, 5, 2, 2)
            p.drawRoundedRect(27, 35, 43, 4, 2, 2)
            p.end()
            b.setIcon(QIcon(pix))
            b.setIconSize(QSize(76, 44))
        if len(self.values) == 1:
            b.setChecked(True)

    def findData(self, value):
        return self.values.index(value) if value in self.values else -1

    def setCurrentIndex(self, index):
        self.buttons[index].setChecked(True)

    def currentData(self):
        return self.values[max(0, self.group.checkedId())]

    def setItemText(self, index, text):
        b = self.buttons[index]
        b.setText(text)
        b.setToolTip(text)
        b.setAccessibleName(text)

    def apply_colors(self, c):
        for b in self.buttons:
            b.setStyleSheet(f"""QToolButton {{ background: {c['background']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 4px; font-size: 12px; }}
                QToolButton:checked {{ border: 2px solid {c['accent_hover']}; background: {c['surface']}; font-weight: bold; }}
                QToolButton:hover, QToolButton:focus {{ border: 2px solid {c['accent_hover']}; }}""")


class SettingsPage(QWidget):
    clips_changed = Signal()
    hotkey_editing = Signal(bool)
    theme_changed = Signal(str)
    language_changed = Signal(str)
    def __init__(self, config: ConfigManager, client_id=None):
        super().__init__()
        self.config = config
        self.client_id = client_id
        self.color_worker = None
        self.color_buttons = {}
        # Le theme violet reste le seul theme activable pour le moment.
        self.palette_theme = PALETTES["purple"]["color_picker"]
        self.selected_colors = {"broadcaster": "", "bot": ""}
        self.notification_sound = QSoundEffect(self)
        sound_path = Path(__file__).resolve().parent.parent / "assets" / "sounds" / "notification.wav"
        if sound_path.is_file():
            self.notification_sound.setSource(QUrl.fromLocalFile(str(sound_path)))
        self.notification_sound.setVolume(0.22)
        self.notification_timer = QTimer(self)
        self.notification_timer.setSingleShot(True)
        self.notification_timer.timeout.connect(self.hide_save_notification)
        self.setup_ui()
        self.load_settings()
        self.retranslate_ui()

    def settings_card(self, parent_layout, form=False):
        frame = QFrame()
        frame.setObjectName("generalCard")
        inner = QFormLayout(frame) if form else QVBoxLayout(frame)
        inner.setContentsMargins(14, 12, 14, 12)
        inner.setSpacing(10)
        if form:
            inner.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            inner.setRowWrapPolicy(QFormLayout.WrapLongRows)
        parent_layout.addWidget(frame)
        self.general_cards.append(frame)
        return inner

    def settings_scroll(self, page):
        scroll = QScrollArea()
        scroll.setObjectName("settingsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(page)
        return scroll

    def settings_column(self, page):
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        return layout

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 35, 40, 35)
        layout.setSpacing(15)
        title = QLabel("Paramètres")
        self.page_title = title
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        subtitle = QLabel("Personnalise le fonctionnement de MichiLive.")
        self.page_subtitle = subtitle
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(subtitle)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("settingsTabs")
        layout.addWidget(self.tabs)

        general = QWidget()
        general_layout = QVBoxLayout(general)
        general_layout.setContentsMargins(12, 12, 12, 12)
        general_layout.setSpacing(10)
        self.general_cards = []
        def card():
            frame = QFrame()
            frame.setObjectName("generalCard")
            inner = QVBoxLayout(frame)
            inner.setContentsMargins(14, 10, 14, 10)
            inner.setSpacing(8)
            general_layout.addWidget(frame)
            self.general_cards.append(frame)
            return inner
        appearance = card()
        self.language_label = QLabel()
        self.language_label.setObjectName("generalHeading")
        language_row = QHBoxLayout()
        language_row.addWidget(self.language_label, 1)
        self.language = ChoiceButtons()
        self.language.addItem("Français", "fr")
        self.language.addItem("English", "en")
        self.language.setMaximumWidth(260)
        language_row.addWidget(self.language)
        appearance.addLayout(language_row)
        self.theme_label = QLabel()
        self.theme_label.setObjectName("generalHeading")
        appearance.addWidget(self.theme_label)
        self.theme = ChoiceButtons(previews=True)
        for name, value in (("Violet", "purple"), ("Noir et rouge", "red"), ("Noir et cyan", "cyan"), ("Noir et or", "gold"), ("Rose Sakura", "sakura")):
            self.theme.addItem(name, value)
        appearance.addWidget(self.theme)
        behavior = card()
        self.start_minimized = ToggleSwitch("Démarrer réduit")
        self.minimize_to_tray = ToggleSwitch("Réduire dans la zone de notification")
        behavior.addWidget(self.start_minimized)
        behavior.addWidget(self.minimize_to_tray)
        general_layout.addStretch()
        scroll_general = self.settings_scroll(general)
        self.tabs.addTab(scroll_general, "Général")

        twitch = QWidget()
        twitch_layout = self.settings_column(twitch)
        twitch_form = self.settings_card(twitch_layout, form=True)
        self.twitch_enabled = ToggleSwitch("Activer Twitch")
        self.use_separate_bot = ToggleSwitch("Utiliser un compte bot distinct")
        self.auto_connect = ToggleSwitch("Connecter le chat Twitch automatiquement au démarrage")
        self.twitch_form = twitch_form
        twitch_form.addRow(self.twitch_enabled)
        twitch_form.addRow(self.use_separate_bot)
        twitch_form.addRow(self.auto_connect)
        note = QLabel("Les comptes Twitch sont connectés et modifiés depuis le tableau de bord.")
        self.twitch_note = note
        note.setObjectName("pageSubtitle")
        note.setWordWrap(True)
        twitch_form.addRow(note)

        color_layout = self.settings_card(twitch_layout)
        self.color_group = QLabel("Couleur du pseudo Twitch")
        self.color_group.setObjectName("generalHeading")
        color_layout.addWidget(self.color_group)
        color_note = QLabel("Choisis une couleur pour chaque compte. Enregistre tes préférences localement, puis clique sur Appliquer sur Twitch pour modifier le compte sélectionné.")
        self.color_note = color_note
        color_note.setWordWrap(True)
        color_layout.addWidget(color_note)
        self.color_account = QComboBox()
        self.color_account.addItem("Compte diffuseur", "broadcaster")
        self.color_account.addItem("Compte bot", "bot")
        self.color_account.currentIndexChanged.connect(self.refresh_color_selection)
        color_layout.addWidget(self.color_account)
        grid = QGridLayout()
        grid.setSpacing(8)
        for index, (name, color) in enumerate(TWITCH_COLORS):
            button = QPushButton("")
            button.setFixedSize(34, 34)
            button.setCursor(Qt.PointingHandCursor)
            button.setToolTip(name)
            button.setProperty("hex_color", color)
            button.clicked.connect(lambda checked=False, c=color: self.choose_color(c))
            grid.addWidget(button, index // 8, index % 8)
            self.color_buttons[color] = button
        color_layout.addLayout(grid)
        self.color_preview = QLabel("Aucune couleur sélectionnée")
        color_layout.addWidget(self.color_preview)
        self.apply_color_button = QPushButton("Appliquer sur Twitch")
        self.apply_color_button.setObjectName("connectionButton")
        self.apply_color_button.clicked.connect(self.apply_twitch_color)
        color_layout.addWidget(self.apply_color_button)
        twitch_layout.addStretch()
        scroll = self.settings_scroll(twitch)

        self.tabs.addTab(scroll, "Twitch")

        obs = QWidget()
        obs_column = self.settings_column(obs)
        obs_layout = self.settings_card(obs_column, form=True)
        self.obs_enabled = ToggleSwitch("Activer OBS")
        self.obs_host = QLineEdit()
        self.obs_port = QSpinBox()
        self.obs_port.setRange(1, 65535)
        self.obs_password = QLineEdit()
        self.obs_password.setEchoMode(QLineEdit.Password)
        self.obs_password.setPlaceholderText('Laisser vide pour conserver le mot de passe enregistre')
        self.obs_layout = obs_layout
        obs_layout.addRow(self.obs_enabled)
        obs_layout.addRow("Adresse :", self.obs_host)
        obs_layout.addRow("Port :", self.obs_port)
        obs_layout.addRow('Mot de passe :', self.obs_password)
        obs_column.addStretch()
        self.tabs.addTab(self.settings_scroll(obs), "OBS Studio")

        chat = QWidget()
        chat_column = self.settings_column(chat)
        chat_layout = self.settings_card(chat_column, form=True)
        self.timestamps = ToggleSwitch("Afficher l'heure des messages")
        self.max_messages = QSpinBox()
        self.max_messages.setRange(10, 10000)
        self.chat_layout = chat_layout
        chat_layout.addRow(self.timestamps)
        chat_layout.addRow("Historique :", self.max_messages)
        chat_column.addStretch()
        self.tabs.addTab(self.settings_scroll(chat), "Chat")

        clips = QWidget()
        clips_column = self.settings_column(clips)
        self.clips_layout = self.settings_card(clips_column, form=True)
        self.clips_enabled = ToggleSwitch()
        self.clips_auto_start = ToggleSwitch()
        self.clips_auto_stop = ToggleSwitch()
        self.clips_delay = QSpinBox()
        self.clips_delay.setRange(0, 60)
        self.clips_custom = ToggleSwitch()
        self.clips_folder = QLineEdit()
        self.clips_browse = QPushButton()
        self.clips_browse.clicked.connect(self.choose_clips_folder)
        folder_row = QHBoxLayout()
        folder_row.addWidget(self.clips_folder, 1)
        folder_row.addWidget(self.clips_browse)
        self.clips_notifications = ToggleSwitch()
        self.clips_floating = ToggleSwitch()
        self.hotkey_enabled = ToggleSwitch()
        self.hotkey_field = HotkeyField()
        self.hotkey_field.editing.connect(self.hotkey_editing.emit)
        self.hotkey_clear = QPushButton()
        self.hotkey_reset = QPushButton()
        for button in (self.clips_browse, self.hotkey_clear, self.hotkey_reset):
            button.setObjectName("settingsSecondaryButton")
            button.setMinimumHeight(36)
            button.setCursor(Qt.PointingHandCursor)
            button.setIconSize(QSize(16, 16))
        self.hotkey_clear.clicked.connect(lambda: self.hotkey_field.set_value("none"))
        self.hotkey_reset.clicked.connect(lambda: self.hotkey_field.set_value(DEFAULT_HOTKEY))
        self.hotkey_status = QLabel()
        self.hotkey_status.setWordWrap(True)
        self.hotkey_status_key = "disabled"
        self.hotkey_note = QLabel()
        self.hotkey_note.setWordWrap(True)
        self.clips_note = QLabel()
        self.clips_note.setWordWrap(True)
        for widget in (self.clips_enabled, self.clips_auto_start, self.clips_auto_stop):
            self.clips_layout.addRow(widget)
        self.clips_layout.addRow("Delay", self.clips_delay)
        files_card = self.settings_card(clips_column, form=True)
        files_card.addRow(self.clips_custom)
        files_card.addRow(folder_row)
        files_card.addRow(self.clips_notifications)
        files_card.addRow(self.clips_floating)
        hotkey_card = self.settings_card(clips_column, form=True)
        hotkey_card.addRow(self.hotkey_enabled)
        hotkey_row = QHBoxLayout()
        hotkey_row.addWidget(self.hotkey_field, 1)
        hotkey_row.addWidget(self.hotkey_clear)
        hotkey_row.addWidget(self.hotkey_reset)
        hotkey_card.addRow(hotkey_row)
        hotkey_card.addRow(self.hotkey_note)
        hotkey_card.addRow(self.hotkey_status)
        self.audio_configure = QPushButton()
        self.audio_configure.setObjectName("commandActionButton")
        self.audio_configure.setMinimumHeight(42)
        audio_card = self.settings_card(clips_column, form=True)
        audio_card.addRow(self.audio_configure)
        audio_card.addRow(self.clips_note)
        self.clips_custom.toggled.connect(self.clips_folder.setEnabled)
        self.clips_custom.toggled.connect(self.clips_browse.setEnabled)
        clips_column.addStretch()
        self.tabs.addTab(self.settings_scroll(clips), "Clips")

        # Confirmation non modale : aucun son système Windows.
        self.save_notification = QLabel("✓ Paramètres enregistrés !")
        self.save_notification.setObjectName("saveNotification")
        self.save_notification.setAlignment(Qt.AlignCenter)
        self.save_notification.setStyleSheet(
            "QLabel#saveNotification { color: #76E4BA; background: transparent; "
            "border: none; font-weight: 600; padding: 4px; }"
        )
        self.save_notification.hide()
        layout.addWidget(self.save_notification)

        self.save_button = QPushButton("Enregistrer")
        self.save_button.setObjectName("saveButton")
        self.save_button.clicked.connect(self.save_settings)
        layout.addWidget(self.save_button)

    def retranslate_ui(self):
        """Actualise les textes sans reconstruire les widgets ni perdre leur état."""
        self.page_title.setText(tr("page.settings.title"))
        self.page_subtitle.setText(tr("page.settings.subtitle"))
        for index, key in enumerate(("settings.general", "settings.twitch", "settings.obs", "settings.chat", "clips.title")):
            self.tabs.setTabText(index, tr(key))
        self.language_label.setText(tr("settings.language") + " :")
        self.theme_label.setText(tr("settings.theme") + " :")
        self.start_minimized.setText(tr("settings.start_minimized"))
        self.minimize_to_tray.setText(tr("settings.minimize_to_tray"))
        for i, key in enumerate(("theme.purple", "theme.red", "theme.cyan", "theme.gold", "theme.sakura")):
            self.theme.setItemText(i, tr(key))
            self.theme.buttons[i].setText(tr(key).replace("Noir et ", "").replace("Black and ", "").replace("Rose Sakura", "Sakura").replace("Sakura pink", "Sakura").capitalize())
        self.twitch_enabled.setText(tr("settings.twitch_enabled"))
        self.use_separate_bot.setText(tr("settings.separate_bot"))
        self.auto_connect.setText(tr("settings.auto_connect"))
        self.twitch_note.setText(tr("settings.twitch_note"))
        self.color_group.setText(tr("settings.color_group"))
        self.color_note.setText(tr("settings.color_note"))
        for combo in (self.color_account,):
            for i in range(combo.count()):
                combo.setItemText(i, tr("settings.account_bot" if combo.itemData(i) == "bot" else "settings.account_broadcaster"))
        self.apply_color_button.setText(tr("settings.apply_twitch"))
        self.obs_enabled.setText(tr("settings.obs_enabled"))
        self.obs_layout.labelForField(self.obs_password).setText(tr("settings.password") + " :")
        self.obs_layout.labelForField(self.obs_host).setText(tr("settings.address") + " :")
        self.obs_password.setPlaceholderText(tr("settings.password_hint"))
        self.timestamps.setText(tr("settings.timestamps"))
        self.chat_layout.labelForField(self.max_messages).setText(tr("settings.history") + " :")
        for widget, key in ((self.clips_enabled, "enabled"), (self.clips_auto_start, "auto_start"),
                            (self.clips_auto_stop, "auto_stop"), (self.clips_custom, "custom"),
                            (self.clips_floating, "floating_button"), (self.clips_notifications, "notifications"), (self.clips_browse, "browse"),
                            (self.clips_note, "note")):
            widget.setText(tr("clips." + key))
        self.clips_layout.labelForField(self.clips_delay).setText(tr("clips.delay"))
        self.audio_configure.setText(tr("audio.configure"))
        self.hotkey_enabled.setText(tr("clips.hotkey_enabled"))
        self.hotkey_field.setPlaceholderText(tr("clips.hotkey_unset"))
        self.hotkey_clear.setText(tr("clips.hotkey_clear"))
        self.hotkey_reset.setText(tr("clips.hotkey_reset"))
        self.hotkey_note.setText(tr("clips.hotkey_note"))
        self.set_hotkey_status(self.hotkey_status_key)
        self.save_notification.setText(tr("settings.saved"))
        self.save_button.setText(tr("common.save"))

    def set_hotkey_status(self, status):
        self.hotkey_status_key = status
        self.hotkey_status.setText(tr("clips.hotkey_status." + status))

    def choose_clips_folder(self):
        folder = QFileDialog.getExistingDirectory(self, tr("clips.browse"), self.clips_folder.text())
        if folder:
            self.clips_folder.setText(folder)

    def choose_color(self, color):
        account = self.color_account.currentData()
        self.selected_colors[account] = color
        self.refresh_color_selection()

    def refresh_color_selection(self, *args):
        account = self.color_account.currentData()
        selected = self.selected_colors.get(account, "")
        border_color = self.palette_theme["border"]
        selected_color = self.palette_theme["selected"]
        hover_color = self.palette_theme["hover"]

        for color, button in self.color_buttons.items():
            active = color.lower() == selected.lower()
            border_width = 3 if active else 1
            border = selected_color if active else border_color
            # A contrasting ring remains visible on both dark and light themes.
            button.setStyleSheet(f"""
                QPushButton {{
                    background-color: {color};
                    border: {border_width}px solid {border};
                    border-radius: 7px;
                }}
                QPushButton:hover {{
                    border: 3px solid {hover_color};
                }}
                QPushButton:focus {{
                    border: 3px solid {selected_color};
                }}
            """)
            button.setText("✓" if active else "")
            if active:
                luminance = QColor(color).lightnessF()
                button.setStyleSheet(button.styleSheet() + (
                    "QPushButton { color: #111111; font-weight: bold; }"
                    if luminance > 0.55 else
                    "QPushButton { color: #FFFFFF; font-weight: bold; }"
                ))
            button.setAccessibleName(
                f"{button.toolTip()}{' (sélectionnée)' if active else ''}"
            )

        if selected:
            color_name = next(
                (name for name, code in TWITCH_COLORS if code.lower() == selected.lower()),
                selected
            )
            self.color_preview.setText(
                f"Couleur sélectionnée : {color_name} ({selected})"
            )
            # The label stays readable regardless of the chosen swatch color.
            self.color_preview.setStyleSheet("")
        else:
            self.color_preview.setText("Aucune couleur sélectionnée")
            self.color_preview.setStyleSheet("")

    def load_settings(self):
        cfg = self.config
        def select(combo, value):
            index = combo.findData(value)
            combo.setCurrentIndex(index if index >= 0 else 0)
        select(self.language, cfg.get("general", "language"))
        select(self.theme, cfg.get("general", "theme"))
        self.start_minimized.setChecked(bool(cfg.get("general", "start_minimized")))
        self.minimize_to_tray.setChecked(bool(cfg.get("general", "minimize_to_tray")))
        self.twitch_enabled.setChecked(bool(cfg.get("twitch", "enabled")))
        self.use_separate_bot.setChecked(bool(cfg.get("twitch", "use_separate_bot")))
        self.auto_connect.setChecked(bool(cfg.get("twitch", "auto_connect")))
        self.obs_enabled.setChecked(bool(cfg.get("obs", "enabled")))
        self.obs_host.setText(cfg.get("obs", "host") or "")
        self.obs_port.setValue(int(cfg.get("obs", "port") or 4455))
        self.timestamps.setChecked(bool(cfg.get("chat", "show_timestamps")))
        self.max_messages.setValue(int(cfg.get("chat", "max_messages") or 100))
        for account in ("broadcaster", "bot"):
            try:
                self.selected_colors[account] = cfg.get("twitch", f"{account}_chat_color") or ""
            except (KeyError, TypeError):
                self.selected_colors[account] = ""
        for widget, key in ((self.clips_enabled, "enabled"), (self.clips_auto_start, "auto_start"),
                            (self.clips_auto_stop, "auto_stop"), (self.clips_custom, "use_custom_folder"),
                            (self.clips_floating, "show_floating_button"), (self.clips_notifications, "show_notifications")):
            widget.setChecked(bool(cfg.get("clips", key)))
        self.hotkey_enabled.setChecked(bool(cfg.get("clips", "hotkey_enabled", True)))
        self.hotkey_field.set_value(cfg.get("clips", "hotkey", DEFAULT_HOTKEY))
        self.clips_delay.setValue(int(cfg.get("clips", "post_trigger_delay", 5)))
        self.clips_folder.setText(cfg.get("clips", "custom_folder") or "")
        self.clips_folder.setEnabled(self.clips_custom.isChecked())
        self.clips_browse.setEnabled(self.clips_custom.isChecked())
        self.set_theme_colors(self.theme.currentData())

    @staticmethod
    def secondary_icon(kind, color):
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.scale(2, 2)
        painter.setPen(QPen(QColor(color), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        path = QPainterPath()
        if kind == "folder":
            path.moveTo(1.5, 13); path.lineTo(1.5, 3.5); path.lineTo(6, 3.5)
            path.lineTo(8, 5.5); path.lineTo(14, 5.5); path.lineTo(14, 7)
            path.moveTo(1.5, 13); path.lineTo(4, 7); path.lineTo(15, 7)
            path.lineTo(12.5, 13); path.closeSubpath()
        elif kind == "erase":
            path.moveTo(2, 9); path.lineTo(9, 2); path.lineTo(14, 7)
            path.lineTo(7, 14); path.lineTo(2, 9); path.moveTo(5.5, 5.5)
            path.lineTo(10.5, 10.5); path.moveTo(7, 14); path.lineTo(14, 14)
        else:
            painter.drawArc(QRectF(3, 3, 11, 11), 45 * 16, -290 * 16)
            path.moveTo(2, 2); path.lineTo(2, 7); path.lineTo(7, 7)
        painter.drawPath(path)
        painter.end()
        pixmap.setDevicePixelRatio(2)
        return QIcon(pixmap)

    def set_theme_colors(self, theme_name):
        self.palette_theme = PALETTES.get(theme_name, PALETTES["purple"])["color_picker"]
        self.refresh_color_selection()
        c = PALETTES.get(theme_name, PALETTES["purple"])
        for button, kind in ((self.clips_browse, "folder"), (self.hotkey_clear, "erase"), (self.hotkey_reset, "reset")):
            button.setIcon(self.secondary_icon(kind, c['accent_hover']))
            button.setStyleSheet(f"""
                QPushButton#settingsSecondaryButton {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['accent']}; border-radius: 7px; padding: 6px 10px; }}
                QPushButton#settingsSecondaryButton:hover, QPushButton#settingsSecondaryButton:focus {{ border-color: {c['accent_hover']}; background: {c['background']}; }}
                QPushButton#settingsSecondaryButton:pressed {{ background: {c['accent']}; color: white; }}
                QPushButton#settingsSecondaryButton:disabled {{ background: {c['background']}; color: {c['border']}; border-color: {c['border']}; }}
            """)
        self.tabs.setStyleSheet(f"""
            QTabWidget#settingsTabs::pane {{ border: 1px solid {c['border']}; border-radius: 8px; }}
            QTabWidget#settingsTabs QTabBar::tab {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; border-top-left-radius: 7px; border-top-right-radius: 7px; padding: 10px 14px; margin-right: 3px; }}
            QTabWidget#settingsTabs QTabBar::tab:selected {{ background: {c['accent']}; color: white; }}
            QTabWidget#settingsTabs QTabBar::tab:hover:!selected {{ border-color: {c['accent_hover']}; }}
            QScrollArea#settingsScroll {{ border: none; background: {c['background']}; }}
            QScrollBar:vertical {{ background: {c['background']}; width: 10px; margin: 0; border: none; }}
            QScrollBar:horizontal {{ background: {c['background']}; height: 10px; margin: 0; border: none; }}
            QScrollBar::handle {{ background: {c['border']}; border-radius: 4px; min-height: 28px; min-width: 28px; }}
            QScrollBar::handle:hover {{ background: {c['accent_hover']}; }}
            QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; }}
            QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
            QComboBox, QLineEdit, QSpinBox {{ background: {c['background']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 7px; padding: 7px 9px; min-height: 20px; }}
            QComboBox:hover, QLineEdit:hover, QSpinBox:hover, QComboBox:focus, QLineEdit:focus, QSpinBox:focus {{ border-color: {c['accent_hover']}; }}
            QComboBox:disabled, QLineEdit:disabled, QSpinBox:disabled {{ color: {c['border']}; }}
        """)
        for frame in self.general_cards:
            frame.setStyleSheet(f"QFrame#generalCard {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 12px; }} QFrame#generalCard QLabel {{ background: transparent; border: none; }} QLabel#generalHeading {{ font-weight: bold; }}")
        for choice in (self.language, self.theme):
            choice.apply_colors(c)
            choice.setAttribute(Qt.WA_StyledBackground, False)
            choice.setStyleSheet("background: transparent;")
        for switch in self.findChildren(ToggleSwitch):
            switch.colors = c
            switch.update()

    def apply_twitch_color(self):
        if self.color_worker is not None:
            return
        account = self.color_account.currentData()
        chosen = self.selected_colors.get(account, "").upper()
        color = TWITCH_COLOR_NAMES.get(chosen)
        if not color:
            QMessageBox.warning(self, "Couleur Twitch", "Choisis une couleur standard Twitch avant de l'appliquer.")
            return
        if not self.client_id:
            QMessageBox.warning(self, "Twitch", "Client ID Twitch indisponible.")
            return
        self.apply_color_button.setEnabled(False)
        self.apply_color_button.setText("Application en cours...")
        worker = TwitchColorWorker(self.client_id, account, color)
        self.color_worker = worker
        worker.succeeded.connect(self.on_color_applied)
        worker.failed.connect(self.on_color_failed)
        worker.finished.connect(self.on_color_worker_finished)
        worker.start()

    def on_color_applied(self, account, color):
        name = "diffuseur" if account == "broadcaster" else "bot"
        QMessageBox.information(self, "Twitch", f"Couleur du compte {name} appliquée sur Twitch !")

    def on_color_failed(self, message):
        QMessageBox.warning(self, "Couleur Twitch", message)

    def on_color_worker_finished(self):
        self.color_worker = None
        self.apply_color_button.setEnabled(True)
        self.apply_color_button.setText("Appliquer sur Twitch")

    def hide_save_notification(self):
        self.save_notification.hide()

    def show_save_notification(self):
        self.save_notification.show()
        self.notification_timer.start(2600)
        if self.notification_sound.source().isValid():
            self.notification_sound.stop()
            self.notification_sound.play()

    def save_settings(self):
        cfg = self.config
        if self.clips_custom.isChecked() and not self.clips_folder.text().strip():
            QMessageBox.warning(self, tr("clips.title"), tr("clips.folder_required"))
            return
        cfg.set("general", "language", self.language.currentData())
        cfg.set("general", "theme", self.theme.currentData())
        cfg.set("general", "start_minimized", self.start_minimized.isChecked())
        cfg.set("general", "minimize_to_tray", self.minimize_to_tray.isChecked())
        cfg.set("twitch", "enabled", self.twitch_enabled.isChecked())
        cfg.set("twitch", "use_separate_bot", self.use_separate_bot.isChecked())
        cfg.set("twitch", "auto_connect", self.auto_connect.isChecked())
        cfg.set("twitch", "broadcaster_chat_color", self.selected_colors["broadcaster"])
        cfg.set("twitch", "bot_chat_color", self.selected_colors["bot"])
        cfg.set("obs", "enabled", self.obs_enabled.isChecked())
        cfg.set("obs", "host", self.obs_host.text().strip())
        cfg.set("obs", "port", self.obs_port.value())
        cfg.set("chat", "show_timestamps", self.timestamps.isChecked())
        cfg.set("chat", "max_messages", self.max_messages.value())
        for widget, key in ((self.clips_enabled, "enabled"), (self.clips_auto_start, "auto_start"),
                            (self.clips_auto_stop, "auto_stop"), (self.clips_custom, "use_custom_folder"),
                            (self.clips_floating, "show_floating_button"), (self.clips_notifications, "show_notifications")):
            cfg.set("clips", key, widget.isChecked())
        cfg.set("clips", "hotkey_enabled", self.hotkey_enabled.isChecked())
        cfg.set("clips", "hotkey", self.hotkey_field.value)
        cfg.set("clips", "post_trigger_delay", self.clips_delay.value())
        cfg.set("clips", "custom_folder", self.clips_folder.text().strip())
        try:
            cfg.save()
        except OSError as error:
            QMessageBox.critical(self, "Erreur", f"Sauvegarde impossible : {error}")
            return
        if self.obs_password.text():
            keyring.set_password(OBS_KEYRING_SERVICE, OBS_KEYRING_USER, self.obs_password.text())
            self.obs_password.clear()

        selected_language = self.language.currentData()
        set_language(selected_language)
        self.retranslate_ui()
        self.language_changed.emit(selected_language)
        self.theme_changed.emit(self.theme.currentData())
        self.clips_changed.emit()
        self.show_save_notification()
