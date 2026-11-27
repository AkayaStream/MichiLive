"""Barre de titre commune aux dialogues MichiLive V0.2."""
from PySide6.QtCore import Qt, QPoint, QEvent
from i18n import tr
from themes.palettes import PALETTES
from ui.chat_design import scroll_style
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

def _theme_for(widget):
    parent = widget
    while parent is not None:
        theme = getattr(parent, 'active_theme', None)
        if isinstance(theme, str) and theme in PALETTES:
            return theme
        parent = parent.parentWidget()
    return 'purple'


def dialog_colors(widget):
    return PALETTES[_theme_for(widget)]


def _colors(widget):
    c = dialog_colors(widget)
    return c['surface'], c['text'], c['accent']


def apply_dialog_design(dialog):
    c = dialog_colors(dialog)
    dialog.setObjectName('michiDialog')
    dialog.setStyleSheet(f"""
        QDialog#michiDialog {{ background: {c['background']}; color: {c['text']}; border: 1px solid {c['border']}; }}
        QLabel {{ color: {c['text']}; background: transparent; }}
        QLabel#pageSubtitle, QLabel#authStatus {{ color: {c['text']}; }}
        QLineEdit, QComboBox, QSpinBox, QTextEdit {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 7px; padding: 7px 9px; min-height: 20px; }}
        QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QTextEdit:focus {{ border-color: {c['accent_hover']}; }}
        QComboBox QAbstractItemView {{ background: {c['surface']}; color: {c['text']}; selection-background-color: {c['accent']}; }}
        QPushButton {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 7px; padding: 7px 12px; min-height: 24px; }}
        QPushButton:hover {{ border-color: {c['accent_hover']}; }}
        QPushButton#commandPrimaryButton, QPushButton#saveButton {{ background: {c['accent']}; color: white; border-color: {c['accent']}; }}
        QPushButton#commandPrimaryButton:hover, QPushButton#saveButton:hover {{ background: {c['accent_hover']}; }}
        QPushButton:disabled {{ background: {c['background']}; color: {c['text']}; border-color: {c['border']}; }}
        QScrollArea {{ background: {c['background']}; border: none; }}
        QFrame#authTipFrame, QFrame#authCodeFrame {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 10px; }}
        QLabel#authCode {{ font-size: 26px; font-weight: bold; color: {c['accent_hover']}; }}
        QLabel#authTipTitle, QLabel#authCodeTitle {{ font-weight: bold; }}
    """ + scroll_style(c))


class DialogTitleBar(QFrame):
    def __init__(self, dialog):
        super().__init__(dialog)
        self.dialog = dialog
        self._drag_origin = None
        self.setObjectName('michiDialogTitleBar')
        bg, fg, accent = _colors(dialog)
        self.setStyleSheet('QFrame#michiDialogTitleBar { background: %s; border: none; }'
                           'QLabel#michiDialogTitle { background: transparent; color: %s; font-weight: 600; }'
                           'QPushButton#michiDialogClose { background: transparent; color: %s; border: none;'
                           'border-radius: 5px; padding: 0px; min-width: 30px; min-height: 26px; }'
                           'QPushButton#michiDialogClose:hover { background: %s; color: white; }'
                           % (bg, fg, fg, accent))
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 0, 7, 0)
        row.setSpacing(8)
        self.title = QLabel('MichiLive · ' + dialog.windowTitle(), self)
        self.title.setObjectName('michiDialogTitle')
        row.addWidget(self.title, 1)
        self.close_button = QPushButton('×', self)
        self.close_button.setObjectName('michiDialogClose')
        self.close_button.setFixedSize(30, 26)
        self.close_button.setToolTip(tr('auth.14'))
        self.close_button.clicked.connect(dialog.close)
        row.addWidget(self.close_button)
        self.setFixedHeight(39)
        self.title.installEventFilter(self)

    def eventFilter(self, obj, event):
        if obj is self.title:
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._drag_origin = event.globalPosition().toPoint() - self.dialog.frameGeometry().topLeft()
                return True
            if event.type() == QEvent.Type.MouseMove and self._drag_origin is not None and event.buttons() & Qt.MouseButton.LeftButton:
                self.dialog.move(event.globalPosition().toPoint() - self._drag_origin)
                return True
            if event.type() == QEvent.Type.MouseButtonRelease:
                self._drag_origin = None
                return True
        return super().eventFilter(obj, event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_origin = event.globalPosition().toPoint() - self.dialog.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_origin is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.dialog.move(event.globalPosition().toPoint() - self._drag_origin)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_origin = None
        super().mouseReleaseEvent(event)


def prepare_dialog(dialog):
    dialog.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
    dialog.setWindowFlag(Qt.WindowType.Dialog, True)
    apply_dialog_design(dialog)
    return DialogTitleBar(dialog)


def style_dialog_buttons(buttons, accept_text=None):
    from PySide6.QtWidgets import QDialogButtonBox
    positive = buttons.button(QDialogButtonBox.StandardButton.Save) or buttons.button(QDialogButtonBox.StandardButton.Ok)
    negative = buttons.button(QDialogButtonBox.StandardButton.Cancel)
    if positive:
        positive.setText(accept_text or tr('commands.053'))
        positive.setObjectName('commandPrimaryButton')
        positive.setMinimumHeight(36)
        positive.setMinimumWidth(104)
    if negative:
        negative.setText(tr('commands.054'))
        negative.setObjectName('commandActionButton')
        negative.setMinimumHeight(36)
        negative.setMinimumWidth(104)


def show_warning(parent, title, message):
    """Alerte modale aux couleurs MichiLive, sans barre Windows native."""
    from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QWidget
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setMinimumWidth(380)
    dialog.setMaximumWidth(540)
    bg, fg, accent = _colors(dialog)
    alert_style = (
        'QDialog#michiDialog { background: %s; color: %s; }'
        'QLabel#michiAlertText { color: %s; background: transparent; font-size: 14px; }'
        'QLabel#michiAlertSymbol { color: %s; background: transparent; font-size: 22px; font-weight: bold; }'
        'QPushButton#michiAlertOk { background: %s; color: white; border: none; border-radius: 6px; padding: 8px 24px; min-width: 90px; }'
        'QPushButton#michiAlertOk:hover { background: %s; }'
        % (dialog_colors(dialog)['background'], fg, fg, accent, accent, accent)
    )
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    layout.addWidget(prepare_dialog(dialog))
    dialog.setStyleSheet(dialog.styleSheet() + alert_style)
    content = QWidget(dialog)
    body = QVBoxLayout(content)
    body.setContentsMargins(22, 20, 22, 18)
    body.setSpacing(18)
    line = QHBoxLayout()
    line.setSpacing(14)
    symbol = QLabel('!', content)
    symbol.setObjectName('michiAlertSymbol')
    symbol.setAlignment(Qt.AlignmentFlag.AlignCenter)
    symbol.setFixedWidth(28)
    line.addWidget(symbol, 0, Qt.AlignmentFlag.AlignTop)
    label = QLabel(str(message), content)
    label.setObjectName('michiAlertText')
    label.setWordWrap(True)
    line.addWidget(label, 1)
    body.addLayout(line)
    buttons = QHBoxLayout()
    buttons.addStretch()
    ok = QPushButton('OK', content)
    ok.setObjectName('michiAlertOk')
    ok.setDefault(True)
    ok.clicked.connect(dialog.accept)
    buttons.addWidget(ok)
    body.addLayout(buttons)
    layout.addWidget(content)
    return dialog.exec()
