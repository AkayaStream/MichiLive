from i18n import tr
from ui.dialog_chrome import prepare_dialog

import webbrowser


from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QFrame,
)


class TwitchAuthDialog(QDialog):
    cancel_requested = Signal()
    def __init__(self, parent=None, account_type="broadcaster"):
        super().__init__(parent)

        self.account_type = account_type
        self.verification_url = None
        self.authorization_finished = False
        self.cancel_requested_sent = False

        self.setWindowTitle(tr("auth.01").removeprefix("MichiLive — "))
        self.setMinimumWidth(420)
        self.setModal(False)

        self.setup_ui()

    def setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(prepare_dialog(self))
        content = QFrame(self)
        outer.addWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(15)

        is_bot = self.account_type == "bot"

        # -----------------------------------------
        # TITRE ET DESCRIPTION
        # -----------------------------------------

        title = QLabel(
            tr("auth.02")
            if is_bot
            else tr("auth.03")
        )
        title.setObjectName("pageTitle")
        layout.addWidget(title)

        description = QLabel(
            tr("auth.04")
            if is_bot
            else tr("auth.05")
        )
        description.setObjectName("pageSubtitle")
        description.setWordWrap(True)
        layout.addWidget(description)

        # -----------------------------------------
        # CONSEIL POUR LE COMPTE BOT
        # -----------------------------------------

        if is_bot:
            tip_frame = QFrame()
            tip_frame.setObjectName("authTipFrame")

            tip_layout = QVBoxLayout(tip_frame)
            tip_layout.setContentsMargins(15, 12, 15, 12)
            tip_layout.setSpacing(6)

            tip_title = QLabel(tr("auth.06"))
            tip_title.setObjectName("authTipTitle")
            tip_layout.addWidget(tip_title)

            tip_text = QLabel(
                tr("auth.07")
            )
            tip_text.setObjectName("authTipText")
            tip_text.setWordWrap(True)
            tip_layout.addWidget(tip_text)

            layout.addWidget(tip_frame)

        layout.addSpacing(10)

        # -----------------------------------------
        # CODE D'AUTORISATION
        # -----------------------------------------

        code_frame = QFrame()
        code_frame.setObjectName("authCodeFrame")

        code_layout = QVBoxLayout(code_frame)
        code_layout.setContentsMargins(20, 20, 20, 20)
        code_layout.setSpacing(10)

        code_title = QLabel(tr("auth.08"))
        code_title.setAlignment(Qt.AlignCenter)
        code_title.setObjectName("authCodeTitle")
        code_layout.addWidget(code_title)

        self.code_label = QLabel(tr("auth.09"))
        self.code_label.setAlignment(Qt.AlignCenter)
        self.code_label.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )
        self.code_label.setObjectName("authCode")
        code_layout.addWidget(self.code_label)

        layout.addWidget(code_frame)

        # -----------------------------------------
        # BOUTONS TWITCH
        # -----------------------------------------

        self.open_button = QPushButton(
            tr("auth.10")
        )
        self.open_button.setObjectName("saveButton")
        self.open_button.setEnabled(False)
        self.open_button.clicked.connect(
            self.open_verification_page
        )
        layout.addWidget(self.open_button)

        copy_layout = QHBoxLayout()
        copy_layout.setSpacing(10)

        self.copy_code_button = QPushButton(
            tr("auth.11")
        )
        self.copy_code_button.setEnabled(False)
        self.copy_code_button.clicked.connect(
            self.copy_code
        )

        self.copy_link_button = QPushButton(
            tr("auth.12")
        )
        self.copy_link_button.setEnabled(False)
        self.copy_link_button.clicked.connect(
            self.copy_link
        )

        copy_layout.addWidget(self.copy_code_button)
        copy_layout.addWidget(self.copy_link_button)
        self.copy_code_button.setObjectName("authCopyButton")
        self.copy_link_button.setObjectName("authCopyButton")

        layout.addLayout(copy_layout)

        # -----------------------------------------
        # STATUT ET FERMETURE
        # -----------------------------------------

        self.status_label = QLabel(
            tr("auth.13")
        )
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setWordWrap(True)
        self.status_label.setObjectName("authStatus")
        layout.addWidget(self.status_label)

        close_button = QPushButton(tr("auth.14"))
        close_button.clicked.connect(self.close)
        layout.addWidget(close_button)

    def set_authorization(self, code, url):
        self.verification_url = url
        self.code_label.setText(code)

        self.open_button.setEnabled(True)
        self.copy_code_button.setEnabled(True)
        self.copy_link_button.setEnabled(True)

        self.status_label.setText(
            tr("auth.15")
        )

    def set_authenticated(self, identity):
        self.authorization_finished = True

        login = identity.get(
            "login", tr("auth.16")
        )

        self.status_label.setText(
            tr("auth.authorized", login=login)
        )

        self.open_button.setEnabled(False)
        self.copy_code_button.setEnabled(False)
        self.copy_link_button.setEnabled(False)

    def set_error(self, message):
        self.status_label.setText(
            tr("auth.error", message=message)
        )

        self.open_button.setEnabled(False)
        self.copy_code_button.setEnabled(False)
        self.copy_link_button.setEnabled(False)

    def open_verification_page(self):
        if self.verification_url:
            webbrowser.open(
                self.verification_url
            )

    def copy_code(self):
        code = self.code_label.text()

        if code and code != tr("auth.09"):
            QApplication.clipboard().setText(code)

        
    def copy_link(self):
        if self.verification_url:
            QApplication.clipboard().setText(
                self.verification_url
            )

    def reject(self):
        self._notify_cancel()
        super().reject()

    def _notify_cancel(self):
        if (
            not self.authorization_finished
            and not self.cancel_requested_sent
        ):
            self.cancel_requested_sent = True
            self.cancel_requested.emit()


    def closeEvent(self, event):
        self._notify_cancel()
        super().closeEvent(event)