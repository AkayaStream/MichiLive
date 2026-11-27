"""Barre de titre personnalisée de MichiLive (Qt/PySide6)."""
from version import APP_VERSION
from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton


TITLE_COLORS = {
    'purple': ('#211B2D', '#65439A'),
    'red': ('#21171C', '#A63B50'),
    'cyan': ('#14232B', '#1E9FB7'),
    'gold': ('#272219', '#B18A39'),
    'sakura': ('#2B1E2A', '#C66B9A'),
}


class MichiTitleBar(QFrame):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.setObjectName('michiTitleBar')
        self.setFixedHeight(38)
        self._drag_offset = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(15, 0, 0, 0)
        layout.setSpacing(0)
        self.caption = QLabel(f'MichiLive  ·  V{APP_VERSION}')
        self.caption.setObjectName('michiTitleCaption')
        layout.addWidget(self.caption)
        layout.addStretch()
        self.min_button = QPushButton('−')
        self.max_button = QPushButton('□')
        self.close_button = QPushButton('×')
        for button, name, tip in (
            (self.min_button, 'michiMinButton', 'Réduire'),
            (self.max_button, 'michiMaxButton', 'Agrandir / Restaurer'),
            (self.close_button, 'michiCloseButton', 'Fermer'),
        ):
            button.setObjectName(name)
            button.setFixedSize(46, 38)
            button.setToolTip(tip)
            layout.addWidget(button)
        self.min_button.clicked.connect(window.showMinimized)
        self.max_button.clicked.connect(self.toggle_maximize)
        self.close_button.clicked.connect(window.close)
        self.apply_theme('purple')

    def toggle_maximize(self):
        if self.window.isMaximized():
            self.window.showNormal()
        else:
            self.window.showMaximized()
        self.max_button.setText('❐' if self.window.isMaximized() else '□')

    def apply_theme(self, theme):
        background, accent = TITLE_COLORS.get(theme, TITLE_COLORS['purple'])
        self.setStyleSheet(f'''
            QFrame#michiTitleBar {{ background-color: {background}; border: none; }}
            QLabel#michiTitleCaption {{ background: transparent; color: #F6F2FA;
                font-family: "Oxanium", "Segoe UI"; font-size: 14px; font-weight: 600; }}
            QPushButton#michiMinButton, QPushButton#michiMaxButton,
            QPushButton#michiCloseButton {{ background: transparent; color: #F6F2FA;
                border: none; border-radius: 0; font-family: "Segoe UI"; font-size: 19px; }}
            QPushButton#michiMinButton:hover, QPushButton#michiMaxButton:hover {{ background: {accent}; }}
            QPushButton#michiCloseButton:hover {{ background: #D33C4D; }}
        ''')

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.window.frameGeometry().topLeft()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton and self._drag_offset is not None:
            if not self.window.isMaximized():
                # Déplacement natif : ancrage Windows / Snap si disponible.
                handle = self.window.windowHandle()
                if handle and handle.startSystemMove():
                    self._drag_offset = None
                    event.accept()
                    return
                self.window.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.toggle_maximize()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)
