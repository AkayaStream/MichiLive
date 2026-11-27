from i18n import tr

from PySide6.QtGui import QPixmap, QPainter, QPainterPath, QColor, QPen, QIcon
from PySide6.QtCore import Qt, QTimer, Signal, QUrl, QSize, QRectF
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QFrame,
)

from themes.palettes import PALETTES
from ui.chat_design import button_style
from ui.twitch_auth_dialog import TwitchAuthDialog
from ui.twitch_auth_worker import TwitchAuthWorker
from ui.twitch_profile_worker import TwitchProfileWorker


class AccountStatus(QLabel):
    """Keep translated status text intact; color only its presentation."""
    def setText(self, text):
        super().setText(text)
        self.refresh_color()

    def refresh_color(self):
        text = self.text()
        groups = ((('#77d5ad'), (20,)), ('#e7bd73', (17, 25, 27, 31)),
                  ('#ed929b', (16, 22, 24, 26, 28)))
        color = '#a7a9b5'
        for candidate, numbers in groups:
            if any(text == tr(f'dashboard.{n:02d}') or text == ENGLISH_DASHBOARD_TEXT[f'dashboard.{n:02d}'] or DASHBOARD_TRANSLATIONS.get(text) == f'dashboard.{n:02d}' for n in numbers):
                color = candidate
                break
        self.setStyleSheet(f'color: {color}; background: transparent; border: none;')


class DashboardPage(QWidget):
    twitch_status_changed = Signal(str)
    help_requested = Signal(str)
    def __init__(self, client_id):
        super().__init__()

        self.client_id = client_id

        self.auth_worker = None
        self.auth_dialog = None
        self.profile_worker = None

        self.broadcaster_authorized = False
        self.broadcaster_user_id = None
        self.bot_authorized = False
        self.bot_user_id = None
        self.bot_auth_worker = None
        self.bot_auth_dialog = None
        self.bot_profile_worker = None

        self.broadcaster_auth_cancelled = False
        self.bot_auth_cancelled = False

        self.setup_ui()
        self.apply_design("purple")

        # Lance la vérification une fois l'interface créée.
        QTimer.singleShot(0, self.restore_broadcaster)
        QTimer.singleShot(0, self.restore_bot)

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 35, 40, 35)
        layout.setSpacing(15)

        title = QLabel(tr('dashboard.01'))
        self.dashboard_title = title
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        subtitle = QLabel(
            tr('dashboard.02')
        )
        self.dashboard_subtitle = subtitle
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(subtitle)

        layout.addSpacing(20)

        twitch_title = QLabel(tr('dashboard.03'))
        self.twitch_title = twitch_title
        twitch_title.setObjectName("sectionTitle")
        layout.addLayout(self._heading(twitch_title, "link"))

        (
            self.broadcaster_card,
            self.broadcaster_status,
            self.broadcaster_button,
            self.broadcaster_avatar,
            self.broadcaster_name,
            self.broadcaster_profile_status,
        ) = self.create_twitch_card(
            tr('dashboard.04'),
            tr('dashboard.05'),
            tr('dashboard.06'),
        )

        self.broadcaster_button.clicked.connect(
            self.connect_broadcaster
        )

        layout.addWidget(self.broadcaster_card)

        (
            self.bot_card,
            self.bot_status,
            self.bot_button,
            self.bot_avatar,
            self.bot_name,
            self.bot_profile_status,
        ) = self.create_twitch_card(
            tr('dashboard.07'),
            tr('dashboard.08'),
            tr('dashboard.09'),
        )

        self.bot_button.clicked.connect(self.connect_bot)
        layout.addWidget(self.bot_card)

        layout.addSpacing(12)
        help_title = QLabel(tr('dashboard.10'))
        self.help_title = help_title
        help_title.setObjectName("sectionTitle")
        layout.addLayout(self._heading(help_title, "book"))

        help_card = QFrame()
        help_card.setObjectName("connectionCard")
        help_layout = QVBoxLayout(help_card)
        help_layout.setContentsMargins(20, 16, 20, 16)
        help_layout.setSpacing(12)
        help_desc = QLabel(tr('dashboard.11'))
        self.help_desc = help_desc
        help_desc.setObjectName("connectionDescription")
        help_desc.setWordWrap(True)
        help_layout.addWidget(help_desc)
        self.help_buttons = {}
        actions = QHBoxLayout()
        actions.setSpacing(12)
        for label, target in ((tr('dashboard.12'), "guide"), ("Discord", "discord"), (tr("dashboard.support"), "support")):
            button = QPushButton(label)
            self.help_buttons[target] = button
            button.setObjectName("connectionButton")
            button.setMinimumHeight(38)
            button.clicked.connect(lambda checked=False, t=target: self.open_help_action(t))
            actions.addWidget(button)
        help_layout.addLayout(actions)
        layout.addWidget(help_card)
        layout.addStretch()

    
    def _heading(self, label, kind):
        row = QHBoxLayout()
        row.setSpacing(8)
        glyph = QLabel()
        glyph.setFixedSize(18, 18)
        glyph.setProperty('dashboardIcon', kind)
        row.addWidget(glyph)
        row.addWidget(label)
        row.addStretch()
        return row

    @staticmethod
    def _icon(kind, color):
        pix = QPixmap(36, 36)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(2, 2)
        p.setPen(QPen(QColor(color), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if kind == 'user':
            p.drawEllipse(6, 2, 6, 6)
            p.drawRoundedRect(3, 10, 12, 6, 3, 3)
        elif kind == 'bot':
            p.drawRoundedRect(3, 5, 12, 10, 2, 2)
            p.drawLine(9, 2, 9, 5)
            p.drawPoint(6, 9); p.drawPoint(12, 9)
            p.drawLine(7, 12, 11, 12)
        elif kind == 'book':
            p.drawRoundedRect(2, 3, 14, 12, 2, 2)
            p.drawLine(9, 3, 9, 15)
        elif kind == 'chat':
            p.drawRoundedRect(2, 2, 14, 11, 3, 3)
            p.drawLine(5, 13, 5, 16); p.drawLine(5, 16, 9, 13)
            p.drawLine(5, 6, 13, 6); p.drawLine(5, 9, 11, 9)
        elif kind == 'coffee':
            p.drawRoundedRect(3, 5, 10, 9, 2, 2)
            p.drawArc(11, 6, 5, 6, -90 * 16, 180 * 16)
            p.drawLine(2, 16, 15, 16)
            p.drawLine(6, 1, 6, 3)
            p.drawLine(10, 1, 10, 3)
        elif kind == 'link':
            p.drawRoundedRect(2, 5, 8, 8, 3, 3)
            p.drawRoundedRect(8, 5, 8, 8, 3, 3)
            p.drawLine(6, 9, 12, 9)
        p.end()
        pix.setDevicePixelRatio(2)
        return QIcon(pix)

    def apply_design(self, theme):
        c = PALETTES.get(theme, PALETTES['purple'])
        self.setStyleSheet(f"""
            QFrame#connectionCard {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 12px; }}
            QFrame#twitchProfileCard {{ background: {c['background']}; border: 1px solid {c['border']}; border-radius: 9px; }}
        """)
        for label in self.findChildren(QLabel):
            kind = label.property('dashboardIcon')
            if kind:
                label.setPixmap(self._icon(kind, c['accent_hover']).pixmap(QSize(18, 18)))
                label.setStyleSheet('background: transparent; border: none;')
        for button in (self.broadcaster_button, self.bot_button):
            button_style(button, c, 'refresh', True)
        for target, button in self.help_buttons.items():
            primary = target == 'guide'
            button_style(button, c, 'refresh', primary)
            kind = {'guide': 'book', 'discord': 'chat', 'support': 'coffee'}[target]
            button.setIcon(self._icon(kind, 'white' if primary else c['accent_hover']))
        for status in (self.broadcaster_status, self.bot_status):
            status.refresh_color()

    def open_help_action(self, target):
        if target == "discord":
            QDesktopServices.openUrl(QUrl("https://discord.gg/yFCkteEnJv"))
        elif target == "support":
            QDesktopServices.openUrl(QUrl("https://ko-fi.com/michilive"))
        else:
            self.help_requested.emit(target)

    def create_twitch_card(self, name, description, button_text):
        card = QFrame()
        card.setObjectName("connectionCard")

        # Conteneur principal : deux colonnes indépendantes
        card_layout = QHBoxLayout(card)
        card_layout.setContentsMargins(20, 18, 20, 18)
        card_layout.setSpacing(20)

        # -----------------------------------------
        # COLONNE GAUCHE
        # -----------------------------------------

        left_layout = QVBoxLayout()
        left_layout.setSpacing(10)

        name_label = QLabel(name)
        name_label.setObjectName("connectionName")

        description_label = QLabel(description)
        description_label.setObjectName("connectionDescription")
        description_label.setWordWrap(True)

        button = QPushButton(button_text)
        button.setObjectName("connectionButton")
        button.setMinimumWidth(185)
        button.setMinimumHeight(36)

        left_layout.addLayout(self._heading(name_label, "user" if not getattr(self, "_card_labels", []) else "bot"))
        left_layout.addWidget(description_label)
        left_layout.addWidget(
            button,
            alignment=Qt.AlignmentFlag.AlignLeft,
        )

        # -----------------------------------------
        # COLONNE DROITE
        # -----------------------------------------

        right_layout = QVBoxLayout()
        right_layout.setSpacing(10)

        status = AccountStatus()
        status.setText(tr('dashboard.13'))
        status.setObjectName("connectionStatus")
        status.setAlignment(
            Qt.AlignmentFlag.AlignRight
            | Qt.AlignmentFlag.AlignVCenter
        )

        profile_frame = QFrame()
        profile_frame.setObjectName("twitchProfileCard")
        profile_frame.setFixedWidth(290)

        profile_layout = QHBoxLayout(profile_frame)
        profile_layout.setContentsMargins(14, 12, 14, 12)
        profile_layout.setSpacing(12)

        avatar = QLabel()
        avatar.setObjectName("twitchAvatar")
        avatar.setFixedSize(54, 54)
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar.setText("👤")

        profile_layout.addWidget(avatar)

        profile_info = QVBoxLayout()
        profile_info.setSpacing(5)

        profile_name = QLabel(tr('dashboard.14'))
        profile_name.setObjectName("twitchProfileName")

        profile_status = QLabel(tr('dashboard.15'))
        profile_status.setObjectName("twitchProfileStatus")

        profile_info.addWidget(profile_name)
        profile_info.addWidget(profile_status)

        profile_layout.addLayout(profile_info)
        profile_layout.addStretch()

        right_layout.addWidget(
            status,
            alignment=Qt.AlignmentFlag.AlignRight,
        )

        right_layout.addWidget(
            profile_frame,
            alignment=Qt.AlignmentFlag.AlignRight,
        )

        # -----------------------------------------
        # ASSEMBLAGE
        # -----------------------------------------

        card_layout.addLayout(left_layout, 3)
        card_layout.addLayout(right_layout, 2)

        self._card_labels = getattr(self, "_card_labels", [])
        self._card_labels.append((name_label, description_label))
        return (
            card,
            status,
            button,
            avatar,
            profile_name,
            profile_status,
        )


    # -----------------------------------------
    # Restauration automatique du compte
    # -----------------------------------------

    def restore_broadcaster(self):
        if not self.client_id:
            self.broadcaster_status.setText(
                tr('dashboard.16')
            )
            self.broadcaster_button.setEnabled(False)
            return

        self.broadcaster_status.setText(
            tr('dashboard.17')
        )
        self.broadcaster_profile_status.setText(
            tr('dashboard.18')
        )
        self.broadcaster_button.setEnabled(False)

        self.start_profile_worker()
        self.twitch_status_changed.emit("checking")

    def start_profile_worker(self):
        if self.profile_worker is not None:
            return

        worker = TwitchProfileWorker(
            self.client_id,
            "broadcaster",
        )

        self.profile_worker = worker

        worker.profile_loaded.connect(
            self.on_profile_loaded
        )
        worker.profile_missing.connect(
            self.on_profile_missing
        )
        worker.profile_failed.connect(
            self.on_profile_failed
        )
        worker.finished.connect(
            self.on_profile_worker_finished
        )

        worker.start()

    def on_profile_loaded(self, profile):
        self.broadcaster_user_id = str(profile.get("id")) if profile.get("id") else None
        self.broadcaster_authorized = True
        self.twitch_status_changed.emit("authorized")

        display_name = profile.get(
            "display_name"
        ) or profile.get("login", tr('dashboard.19'))

        login = profile.get("login", "")

        self.broadcaster_name.setText(display_name)
        self.broadcaster_name.setToolTip(
            f"@{login}"
        )

        self.broadcaster_status.setText(
            tr('dashboard.20')
        )
        self.broadcaster_profile_status.setText(
            tr("dashboard.authorized_account", login=login)
        )

        self.broadcaster_button.setText(
            tr('dashboard.21')
        )
        self.broadcaster_button.setEnabled(True)

        
        avatar_bytes = profile.get("avatar")

        if avatar_bytes:
            pixmap = QPixmap()

            if pixmap.loadFromData(avatar_bytes):
                size = 54

                pixmap = pixmap.scaled(
                    size,
                    size,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )

                rounded = QPixmap(size, size)
                rounded.fill(Qt.GlobalColor.transparent)

                painter = QPainter(rounded)
                painter.setRenderHint(
                    QPainter.RenderHint.Antialiasing
                )
                painter.setRenderHint(
                    QPainter.RenderHint.SmoothPixmapTransform
                )

                path = QPainterPath()
                path.addEllipse(0, 0, size, size)

                painter.setClipPath(path)

                x = (pixmap.width() - size) // 2
                y = (pixmap.height() - size) // 2

                painter.drawPixmap(-x, -y, pixmap)
                painter.end()

                self.broadcaster_avatar.setPixmap(rounded)
                self.broadcaster_avatar.setText("")


    def on_profile_missing(self):
        self.show_broadcaster_disconnected()

    def on_profile_failed(self, message, network_error=False):
        print(f"Vérification Twitch : {message}")
        self.twitch_status_changed.emit("error")
        self.broadcaster_status.setText(tr('dashboard.22'))
        if network_error:
            # Une panne réseau ne révoque pas les identifiants OAuth.
            # Conserver le profil déjà affiché, et retenter sans intervention.
            if not self.broadcaster_authorized:
                self.broadcaster_name.setText(tr('dashboard.saved_account'))
            self.broadcaster_profile_status.setText(tr('dashboard.23'))
            self.broadcaster_button.setText(tr('dashboard.21'))
            QTimer.singleShot(30000, self._retry_broadcaster_profile)
        else:
            self.broadcaster_profile_status.setText(tr('dashboard.23'))
            self.broadcaster_button.setText(
                tr('dashboard.21') if self.broadcaster_authorized else tr('dashboard.06')
            )
        self.broadcaster_button.setEnabled(True)

    def _retry_broadcaster_profile(self):
        if self.profile_worker is None and self.auth_worker is None and self.client_id:
            self.start_profile_worker()

    def on_profile_worker_finished(self):
        self.profile_worker = None

    def show_broadcaster_disconnected(self):
        self.broadcaster_user_id = None
        self.broadcaster_authorized = False
        self.twitch_status_changed.emit("disconnected")

        self.broadcaster_status.setText(
            tr('dashboard.13')
        )
        self.broadcaster_name.setText(
            tr('dashboard.14')
        )
        self.broadcaster_profile_status.setText(
            tr('dashboard.15')
        )
        self.broadcaster_avatar.clear()
        self.broadcaster_avatar.setText("👤")

        self.broadcaster_button.setText(
            tr('dashboard.06')
        )
        self.broadcaster_button.setEnabled(True)

    # -----------------------------------------
    # Authentification Twitch
    # -----------------------------------------

    def connect_broadcaster(self):
        if (
            self.auth_worker is not None
            or self.profile_worker is not None
            or self.bot_profile_worker is not None
        ):
            return

        if not self.client_id:
            self.broadcaster_status.setText(
                tr('dashboard.24')
            )
            return

        self.broadcaster_auth_cancelled = False
        self.broadcaster_status.setText(
            tr('dashboard.25')
        )
        self.broadcaster_button.setEnabled(False)

        self.auth_dialog = TwitchAuthDialog(
            self,
            account_type="broadcaster",
        )
        self.auth_dialog.cancel_requested.connect(
            self.cancel_broadcaster_auth
        )
        self.twitch_status_changed.emit("connecting")
        self.auth_dialog.show()

        worker = TwitchAuthWorker(
            self.client_id,
            "broadcaster",
            forbidden_user_ids=[self.bot_user_id] if self.bot_user_id else [],
        )

        self.auth_worker = worker

        worker.authorization_required.connect(
            self.on_authorization_required
        )
        worker.authenticated.connect(
            self.on_authenticated
        )
        worker.authentication_failed.connect(
            self.on_authentication_failed
        )
        worker.finished.connect(
            self.on_worker_finished
        )

        worker.start()

    def on_authorization_required(self, code, url):
        if self.broadcaster_auth_cancelled:
            return
        if self.auth_dialog is not None:
            self.auth_dialog.set_authorization(
                code, url
            )
            self.auth_dialog.show()
            self.auth_dialog.raise_()
            self.auth_dialog.activateWindow()

    def on_authenticated(self, identity):
        if self.broadcaster_auth_cancelled:
            return
        self.broadcaster_user_id = str(identity["user_id"])
        login = identity.get(
            "login", tr('dashboard.19')
        )

        self.broadcaster_authorized = True

        self.broadcaster_status.setText(
            tr('dashboard.20')
        )
        self.broadcaster_name.setText(login)
        self.broadcaster_profile_status.setText(
            tr("dashboard.authorized_account", login=login)
        )

        self.broadcaster_button.setText(
            tr('dashboard.21')
        )
        self.twitch_status_changed.emit("authorized")
        self.broadcaster_button.setEnabled(True)

        if self.auth_dialog is not None:
            self.auth_dialog.set_authenticated(
                identity
            )

        # Le token est déjà sauvegardé par
        # TwitchAuthWorker : on récupère le profil.
        self.start_profile_worker()

    def on_authentication_failed(self, message):
        if self.broadcaster_auth_cancelled:
            return
        print(f"Autorisation Twitch : {message}")

        if self.broadcaster_authorized:
            self.broadcaster_status.setText(
                tr('dashboard.20')
            )
        else:
            self.broadcaster_status.setText(
                tr('dashboard.26')
            )

        if self.auth_dialog is not None:
            self.auth_dialog.set_error(message)

        if self.broadcaster_authorized:
            self.twitch_status_changed.emit("authorized")
        else:
            self.twitch_status_changed.emit("error")

    def cancel_broadcaster_auth(self):
        worker = self.auth_worker
        if worker is None or self.broadcaster_auth_cancelled:
            return
        self.broadcaster_auth_cancelled = True
        worker.requestInterruption()
        self.broadcaster_status.setText(tr('dashboard.27'))
        self.broadcaster_button.setEnabled(False)

    def on_worker_finished(self):
        self.auth_worker = None
        if self.broadcaster_auth_cancelled:
            self.broadcaster_auth_cancelled = False
            if self.broadcaster_authorized:
                self.broadcaster_status.setText(tr('dashboard.20'))
                self.twitch_status_changed.emit("authorized")
            else:
                self.show_broadcaster_disconnected()
        if self.profile_worker is None:
            self.broadcaster_button.setEnabled(True)


    # -----------------------------------------
    # Compte bot : authentification indépendante
    # -----------------------------------------

    def restore_bot(self):
        if not self.client_id:
            self.bot_status.setText(tr('dashboard.16'))
            self.bot_button.setEnabled(False)
            return
        self.bot_status.setText(tr('dashboard.17'))
        self.bot_profile_status.setText(tr('dashboard.18'))
        self.bot_button.setEnabled(False)
        self.start_bot_profile_worker()

    def start_bot_profile_worker(self):
        if self.bot_profile_worker is not None:
            return
        worker = TwitchProfileWorker(self.client_id, "bot")
        self.bot_profile_worker = worker
        worker.profile_loaded.connect(self.on_bot_profile_loaded)
        worker.profile_missing.connect(self.show_bot_disconnected)
        worker.profile_failed.connect(self.on_bot_profile_failed)
        worker.finished.connect(self.on_bot_profile_worker_finished)
        worker.start()

    def on_bot_profile_loaded(self, profile):
        user_id = str(profile.get("id")) if profile.get("id") else None
        if user_id and user_id == self.broadcaster_user_id:
            self.bot_status.setText(tr('dashboard.28'))
            self.bot_profile_status.setText(tr('dashboard.29'))
            self.bot_button.setEnabled(True)
            self.bot_user_id = None
            self.bot_authorized = False
            return

        self.bot_user_id = user_id
        self.bot_authorized = True
        login = profile.get("login", "")
        name = profile.get("display_name") or login or tr('dashboard.19')
        self.bot_name.setText(name)
        self.bot_name.setToolTip(f"@{login}")
        self.bot_status.setText(tr('dashboard.20'))
        self.bot_profile_status.setText(tr("dashboard.authorized_account", login=login))
        self.bot_button.setText(tr('dashboard.30'))
        self.bot_button.setEnabled(True)
        self.set_round_avatar(self.bot_avatar, profile.get("avatar"))

    def on_bot_profile_failed(self, message, network_error=False):
        print(f"Vérification du bot Twitch : {message}")
        self.bot_status.setText(tr('dashboard.22'))
        if network_error:
            if not self.bot_authorized:
                self.bot_name.setText(tr('dashboard.saved_account'))
            self.bot_button.setText(tr('dashboard.30'))
            QTimer.singleShot(30000, self._retry_bot_profile)
        self.bot_profile_status.setText(tr('dashboard.23'))
        self.bot_button.setEnabled(True)

    def _retry_bot_profile(self):
        if self.bot_profile_worker is None and self.bot_auth_worker is None and self.client_id:
            self.start_bot_profile_worker()

    def on_bot_profile_worker_finished(self):
        self.bot_profile_worker = None

    def show_bot_disconnected(self):
        self.bot_authorized = False
        self.bot_user_id = None
        self.bot_status.setText(tr('dashboard.13'))
        self.bot_name.setText(tr('dashboard.14'))
        self.bot_profile_status.setText(tr('dashboard.15'))
        self.bot_avatar.clear()
        self.bot_avatar.setText("👤")
        self.bot_button.setText(tr('dashboard.09'))
        self.bot_button.setEnabled(True)

    def connect_bot(self):
        if self.bot_auth_worker is not None or self.bot_profile_worker is not None:
            return
        if not self.client_id:
            self.bot_status.setText(tr('dashboard.24'))
            return
        # La restauration du diffuseur doit être terminée avant de comparer les IDs.
        if self.profile_worker is not None or self.auth_worker is not None:
            self.bot_status.setText(tr('dashboard.31'))
            return

        self.bot_auth_cancelled = False
        self.bot_status.setText(tr('dashboard.25'))
        self.bot_button.setEnabled(False)
        self.bot_auth_dialog = TwitchAuthDialog(self, account_type="bot")
        self.bot_auth_dialog.cancel_requested.connect(self.cancel_bot_auth)
        self.bot_auth_dialog.show()

        worker = TwitchAuthWorker(
            self.client_id,
            "bot",
            forbidden_user_ids=(
                [self.broadcaster_user_id] if self.broadcaster_user_id else []
            ),
        )
        self.bot_auth_worker = worker
        worker.authorization_required.connect(self.on_bot_authorization_required)
        worker.authenticated.connect(self.on_bot_authenticated)
        worker.authentication_failed.connect(self.on_bot_authentication_failed)
        worker.finished.connect(self.on_bot_auth_worker_finished)
        worker.start()

    def on_bot_authorization_required(self, code, url):
        if self.bot_auth_cancelled:
            return
        if self.bot_auth_dialog is not None:
            self.bot_auth_dialog.set_authorization(code, url)
            self.bot_auth_dialog.show()
            self.bot_auth_dialog.raise_()
            self.bot_auth_dialog.activateWindow()

    def on_bot_authenticated(self, identity):
        if self.bot_auth_cancelled:
            return
        self.bot_user_id = str(identity["user_id"])
        self.bot_authorized = True
        login = identity.get("login", tr('dashboard.19'))
        self.bot_name.setText(login)
        self.bot_status.setText(tr('dashboard.20'))
        self.bot_profile_status.setText(tr("dashboard.authorized_account", login=login))
        self.bot_button.setText(tr('dashboard.30'))
        self.bot_button.setEnabled(True)
        if self.bot_auth_dialog is not None:
            self.bot_auth_dialog.set_authenticated(identity)
        self.start_bot_profile_worker()

    def on_bot_authentication_failed(self, message):
        if self.bot_auth_cancelled:
            return
        print(f"Autorisation du bot Twitch : {message}")
        self.bot_status.setText(
            tr('dashboard.20') if self.bot_authorized else tr('dashboard.26')
        )
        if self.bot_auth_dialog is not None:
            self.bot_auth_dialog.set_error(message)

    def cancel_bot_auth(self):
        worker = self.bot_auth_worker
        if worker is None or self.bot_auth_cancelled:
            return
        self.bot_auth_cancelled = True
        worker.requestInterruption()
        self.bot_status.setText(tr('dashboard.27'))
        self.bot_button.setEnabled(False)

    def on_bot_auth_worker_finished(self):
        self.bot_auth_worker = None
        if self.bot_auth_cancelled:
            self.bot_auth_cancelled = False
            if self.bot_authorized:
                self.bot_status.setText(tr('dashboard.20'))
            else:
                self.show_bot_disconnected()
        if self.bot_profile_worker is None:
            self.bot_button.setEnabled(True)


    def retranslate_ui(self):
        """Refresh visible dashboard text without changing Twitch connection state."""
        self.help_buttons["support"].setText(tr("dashboard.support"))
        reverse = {}
        for original, key in DASHBOARD_TRANSLATIONS.items():
            reverse[original] = key
            reverse[ENGLISH_DASHBOARD_TEXT[key]] = key

        widgets = [
            self.dashboard_title, self.dashboard_subtitle, self.twitch_title,
            self.help_title, self.help_desc,
            self.broadcaster_status, self.bot_status,
            self.broadcaster_button, self.bot_button,
            self.broadcaster_name, self.bot_name,
            self.broadcaster_profile_status, self.bot_profile_status,
            *self.help_buttons.values(),
        ]
        for name, description in self._card_labels:
            widgets.extend((name, description))
        for widget in widgets:
            current = widget.text()
            key = reverse.get(current)
            if key:
                widget.setText(tr(key))
            elif current.startswith(("Compte autorisé · @", "Authorized account · @")):
                login = current.split("@", 1)[1]
                widget.setText(tr("dashboard.authorized_account", login=login))

    @staticmethod
    def set_round_avatar(label, avatar_bytes):
        if not avatar_bytes:
            return
        pixmap = QPixmap()
        if not pixmap.loadFromData(avatar_bytes):
            return
        size = 54
        pixmap = pixmap.scaled(
            size, size,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        rounded = QPixmap(size, size)
        rounded.fill(Qt.GlobalColor.transparent)
        painter = QPainter(rounded)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        path = QPainterPath()
        path.addEllipse(0, 0, size, size)
        painter.setClipPath(path)
        painter.drawPixmap(
            -(pixmap.width() - size) // 2,
            -(pixmap.height() - size) // 2,
            pixmap,
        )
        painter.end()
        label.setPixmap(rounded)
        label.setText("")

DASHBOARD_TRANSLATIONS = {'Tableau de bord': 'dashboard.01', "Gère les connexions et surveille l'état de MichiLive.": 'dashboard.02', 'Connexions Twitch': 'dashboard.03', 'Compte diffuseur': 'dashboard.04', 'Connecte ton compte Twitch principal.': 'dashboard.05', 'Connecter Twitch': 'dashboard.06', 'Compte bot': 'dashboard.07', 'Connecte un compte secondaire pour le chat.': 'dashboard.08', 'Connecter un bot': 'dashboard.09', 'Aide & informations': 'dashboard.10', 'Retrouve le guide, les solutions aux problèmes courants et les informations sur MichiLive.': 'dashboard.11', 'Centre d’aide': 'dashboard.12', '● Déconnecté': 'dashboard.13', 'Aucun compte': 'dashboard.14', 'Non connecté': 'dashboard.15', '● Configuration Twitch manquante': 'dashboard.16', '● Vérification du compte...': 'dashboard.17', 'Vérification en cours...': 'dashboard.18', 'Compte Twitch': 'dashboard.19', '● Autorisé': 'dashboard.20', 'Changer de compte': 'dashboard.21', '● Vérification impossible': 'dashboard.22', 'Vérifiez votre connexion Twitch': 'dashboard.23', '● Client ID Twitch manquant': 'dashboard.24', '● Autorisation en cours...': 'dashboard.25', '● Erreur de connexion': 'dashboard.26', '● Annulation en cours...': 'dashboard.27', '● Compte identique au diffuseur': 'dashboard.28', 'Utilise un compte secondaire': 'dashboard.29', 'Changer de bot': 'dashboard.30', '● Attends la vérification du diffuseur': 'dashboard.31'}
ENGLISH_DASHBOARD_TEXT = {'dashboard.01': 'Dashboard', 'dashboard.02': "Manage connections and monitor MichiLive's status.", 'dashboard.03': 'Twitch connections', 'dashboard.04': 'Broadcaster account', 'dashboard.05': 'Connect your main Twitch account.', 'dashboard.06': 'Connect Twitch', 'dashboard.07': 'Bot account', 'dashboard.08': 'Connect a separate account for chat.', 'dashboard.09': 'Connect a bot', 'dashboard.10': 'Help & information', 'dashboard.11': 'Find the guide, troubleshooting tips and information about MichiLive.', 'dashboard.12': 'Help center', 'dashboard.13': '● Disconnected', 'dashboard.14': 'No account', 'dashboard.15': 'Not connected', 'dashboard.16': '● Twitch configuration missing', 'dashboard.17': '● Checking account...', 'dashboard.18': 'Checking...', 'dashboard.19': 'Twitch account', 'dashboard.20': '● Authorized', 'dashboard.21': 'Switch account', 'dashboard.22': '● Verification failed', 'dashboard.23': 'Check your Twitch connection', 'dashboard.24': '● Twitch Client ID missing', 'dashboard.25': '● Authorization in progress...', 'dashboard.26': '● Connection error', 'dashboard.27': '● Cancelling...', 'dashboard.28': '● Same account as broadcaster', 'dashboard.29': 'Use a separate account', 'dashboard.30': 'Switch bot', 'dashboard.31': '● Wait for broadcaster verification'}
