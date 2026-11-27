from i18n import tr
"""Lanceur manuel d'applications, sans privilèges élevés ni découverte automatique."""
import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QTimer, Qt, QSize
from PySide6.QtGui import QPixmap, QPainter, QPen, QColor, QIcon, QPainterPath
from ui.settings_page import ToggleSwitch, SettingsPage
from ui.chat_design import button_style, scroll_style
from themes.palettes import PALETTES
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QLineEdit, QFileDialog, QMessageBox, QScrollArea,
)


class ApplicationsPage(QWidget):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        self.items = [dict(x) for x in (config.get('applications', 'items') or [])
                      if isinstance(x, dict) and isinstance(x.get('path'), str)]
        self._pending = []
        self._theme_name = "purple"
        self._colors = PALETTES["purple"]
        self._build()
        self._render()
        self.apply_theme(self._theme_name)

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 35, 40, 35)
        root.setSpacing(14)
        title = QLabel(tr('apps.title'))
        self.page_title = title
        title.setObjectName('pageTitle')
        root.addWidget(title)
        subtitle = QLabel(tr('apps.subtitle'))
        self.page_subtitle = subtitle
        subtitle.setObjectName('pageSubtitle')
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)

        editor = QFrame()
        editor.setObjectName('applicationsEditor')
        edit = QHBoxLayout(editor)
        edit.setContentsMargins(12, 12, 12, 12)
        edit.setSpacing(8)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(tr('apps.name'))
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText(tr('apps.path'))
        browse = QPushButton(tr('apps.browse'))
        self.browse_button = browse
        browse.setObjectName('appSecondaryButton')
        browse.clicked.connect(self._browse)
        add = QPushButton(tr('apps.add'))
        self.add_button = add
        add.setObjectName('appPrimaryButton')
        add.clicked.connect(self._add)
        edit.addWidget(self.name_edit, 2)
        edit.addWidget(self.path_edit, 4)
        edit.addWidget(browse)
        edit.addWidget(add)
        root.addWidget(editor)

        scroll = QScrollArea()
        scroll.setObjectName("applicationsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        container = QWidget()
        container.setObjectName("applicationsList")
        self.list_layout = QVBoxLayout(container)
        self.list_layout.setContentsMargins(0, 0, 6, 0)
        self.list_layout.setSpacing(8)
        scroll.setWidget(container)
        root.addWidget(scroll, 1)

        actions = QHBoxLayout()
        self.feedback = QLabel('')
        self.feedback.setWordWrap(True)
        actions.addWidget(self.feedback, 1)
        self.launch_all = QPushButton(tr('apps.launch_selected'))
        self.launch_all.setObjectName('appPrimaryButton')
        self.launch_all.clicked.connect(self._launch_selected)
        actions.addWidget(self.launch_all)
        root.addLayout(actions)

    def retranslate_ui(self):
        """Refresh labels and rows, retaining application paths and selections."""
        self.page_title.setText(tr('apps.title'))
        self.page_subtitle.setText(tr('apps.subtitle'))
        self.name_edit.setPlaceholderText(tr('apps.name'))
        self.path_edit.setPlaceholderText(tr('apps.path'))
        self.browse_button.setText(tr('apps.browse'))
        self.add_button.setText(tr('apps.add'))
        self.launch_all.setText(tr('apps.launch_selected'))
        self._render()

    @staticmethod
    def _action_icon(kind, color):
        if kind == 'folder':
            return SettingsPage.secondary_icon(kind, color)
        pix = QPixmap(32, 32)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.scale(2, 2)
        painter.setPen(QPen(QColor(color), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if kind == 'plus':
            painter.drawLine(3, 8, 13, 8)
            painter.drawLine(8, 3, 8, 13)
        else:
            path = QPainterPath()
            path.moveTo(4, 2); path.lineTo(13, 8); path.lineTo(4, 14); path.closeSubpath()
            painter.drawPath(path)
        painter.end()
        pix.setDevicePixelRatio(2)
        return QIcon(pix)

    def _style_action(self, button, kind, primary=False):
        c = self._colors
        button_style(button, c, kind, primary)
        if kind != 'trash':
            button.setIcon(self._action_icon(kind, 'white' if primary else c['accent_hover']))
        button.setIconSize(QSize(16, 16))
        button.setProperty('appIconKind', kind)

    def apply_theme(self, theme_name):
        self._theme_name = theme_name
        c = self._colors = PALETTES.get(theme_name, PALETTES['purple'])
        fg, bg = QColor(c['text']), QColor(c['surface'])
        muted = QColor(*(round(a * .72 + b * .28) for a, b in zip(fg.getRgb()[:3], bg.getRgb()[:3]))).name()
        self.setStyleSheet(f"""
            QFrame#applicationsEditor, QFrame#applicationRow {{
                background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 12px;
            }}
            QWidget#applicationsList, QScrollArea#applicationsScroll {{ background: {c['background']}; border: none; }}
            QLabel#applicationName {{ color: {c['text']}; font-weight: 600; background: transparent; }}
            QLabel#applicationPath {{ color: {muted}; background: transparent; }}
            QLineEdit {{ background: {c['background']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 7px; padding: 8px 10px; }}
            QLineEdit:focus {{ border-color: {c['accent_hover']}; }}
        """ + scroll_style(c))
        for button, kind, primary in ((self.browse_button, 'folder', False), (self.add_button, 'plus', True), (self.launch_all, 'play', True)):
            self._style_action(button, kind, primary)
        for button in self.findChildren(QPushButton):
            kind = button.property('appIconKind')
            if kind:
                self._style_action(button, kind, button.objectName() == 'appPrimaryButton')
        for switch in self.findChildren(ToggleSwitch):
            switch.colors = c
            switch.update()

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, 'Choisir une application', '',
            'Applications et raccourcis (*.exe *.lnk *.bat *.cmd);;Tous les fichiers (*)'
        )
        if path:
            self.path_edit.setText(path)
            if not self.name_edit.text().strip():
                self.name_edit.setText(Path(path).stem)

    def _save(self):
        self.config.set('applications', 'items', self.items)
        self.config.save()

    def _add(self):
        name = self.name_edit.text().strip()
        path = self.path_edit.text().strip().strip('"')
        if not name or not path:
            QMessageBox.warning(self, tr('apps.dialog_title'), tr('apps.missing_fields'))
            return
        target = Path(os.path.expandvars(os.path.expanduser(path)))
        if not target.is_file():
            QMessageBox.warning(self, tr('apps.dialog_title'), tr('apps.not_found'))
            return
        if target.suffix.lower() not in ('.exe', '.lnk', '.bat', '.cmd'):
            QMessageBox.warning(self, tr('apps.dialog_title'), tr('apps.invalid_file'))
            return
        self.items.append({'name': name, 'path': str(target), 'selected': True})
        self._save()
        self.name_edit.clear()
        self.path_edit.clear()
        self._render()

    def _render(self):
        while self.list_layout.count():
            child = self.list_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        if not self.items:
            empty = QLabel(tr('apps.empty'))
            empty.setWordWrap(True)
            self.list_layout.addWidget(empty)
        for item in self.items:
            row = QFrame()
            row.setObjectName('applicationRow')
            layout = QHBoxLayout(row)
            layout.setContentsMargins(12, 10, 12, 10)
            layout.setSpacing(12)
            check = ToggleSwitch()
            check.setMinimumSize(44, 34)
            check.setFixedSize(44, 34)
            check.colors = self._colors
            check.setAccessibleName(str(item.get("name") or "Application") + " — " + tr("apps.group_tooltip"))
            check.setChecked(bool(item.get('selected', True)))
            check.setToolTip(tr('apps.group_tooltip'))
            check.toggled.connect(lambda value, obj=item: self._select(obj, value))
            layout.addWidget(check)
            details = QVBoxLayout()
            details.setSpacing(3)
            label = QLabel(str(item.get('name') or 'Application'))
            label.setObjectName('applicationName')
            path = QLabel(item['path'])
            path.setObjectName('applicationPath')
            path.setWordWrap(True)
            details.addWidget(label)
            details.addWidget(path)
            layout.addLayout(details, 1)
            launch = QPushButton(tr('apps.launch'))
            launch.setObjectName('appPrimaryButton')
            launch.clicked.connect(lambda _=False, obj=item: self._launch(obj))
            self._style_action(launch, "play", True)
            layout.addWidget(launch)
            remove = QPushButton(tr('apps.remove'))
            remove.setObjectName('appSecondaryButton')
            remove.clicked.connect(lambda _=False, obj=item: self._remove(obj))
            self._style_action(remove, "trash")
            layout.addWidget(remove)
            self.list_layout.addWidget(row)
        self.list_layout.addStretch(1)
        self.launch_all.setEnabled(bool(self.items))

    def _select(self, item, value):
        item['selected'] = bool(value)
        self._save()

    def _remove(self, item):
        self.items.remove(item)
        self._save()
        self._render()

    def _launch(self, item):
        path = Path(item['path'])
        if not path.is_file():
            self.feedback.setText(tr('apps.missing_file', name=item.get('name', 'Application')))
            return
        try:
            if sys.platform == 'win32' and path.suffix.lower() == '.lnk':
                os.startfile(str(path))
            elif path.suffix.lower() in ('.exe', '.bat', '.cmd'):
                # cwd est important pour OBS et certains jeux/applications.
                subprocess.Popen([str(path)], cwd=str(path.parent), shell=False)
            else:
                self.feedback.setText(tr('apps.unsupported'))
                return
            self.feedback.setText(tr('apps.launch_requested', name=item.get('name', 'Application')))
        except (OSError, ValueError) as exc:
            self.feedback.setText(tr('apps.launch_failed', name=item.get('name', 'Application'), error=exc))

    def _launch_selected(self):
        if self._pending:
            return
        self._pending = [dict(item) for item in self.items if item.get('selected', True)]
        if not self._pending:
            self.feedback.setText(tr('apps.select_one'))
            return
        self.launch_all.setEnabled(False)
        self._launch_next()

    def _launch_next(self):
        if not self._pending:
            self.launch_all.setEnabled(bool(self.items))
            return
        item = self._pending.pop(0)
        self._launch(item)
        QTimer.singleShot(1000, self._launch_next)
