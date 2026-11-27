from i18n import tr
from themes.palettes import PALETTES
from ui.chat_design import button_style, filter_style, scroll_style
"""Journal technique de session de MichiLive."""
from themes.component_colors import component_color, component_qss
from collections import deque
from datetime import datetime
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView)

class LogPage(QWidget):
    MAX_LOGS = 300
    COLORS = {'INFO': component_color('#C8B5EA'), 'WARNING': component_color('#F0A36B'), 'ERROR': component_color('#E58B91')}

    def __init__(self, twitch_service, parent=None):
        super().__init__(parent)
        self.setObjectName('logPage')
        self.records = deque(maxlen=self.MAX_LOGS)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 18, 16, 16)
        layout.setSpacing(12)
        controls = QHBoxLayout()
        controls.setSpacing(10)
        self.filter_label = QLabel(tr('logs.filter'))
        controls.addWidget(self.filter_label)
        self.filter_box = QComboBox()
        self.filter_box.setObjectName('logFilter')
        self.filter_box.setFixedSize(130, 36)
        for title, value in [(tr('logs.all'), 'all'), ('INFO', 'INFO'), ('WARNING', 'WARNING'), ('ERROR', 'ERROR')]:
            self.filter_box.addItem(title, value)
        self.filter_box.currentIndexChanged.connect(self.refresh)
        controls.addWidget(self.filter_box)
        controls.addStretch()
        self.counter = QLabel(tr('logs.count_many', count=0))
        controls.addWidget(self.counter)
        self.clear_button = QPushButton(tr('logs.clear'))
        self.clear_button.setObjectName('logClearButton')
        self.clear_button.clicked.connect(self.clear_history)
        self.clear_button.setFixedSize(170, 36)
        controls.addWidget(self.clear_button)
        layout.addLayout(controls)
        self.table = QTableWidget(0, 5)
        self.table.setObjectName('logTable')
        self.table.setHorizontalHeaderLabels([tr('logs.time'), tr('logs.level'), tr('logs.source'), tr('logs.message'), '×'])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        header = self.table.horizontalHeader()
        header.setFixedHeight(40)
        header.setHighlightSections(False)
        for index in (0, 1, 2, 4):
            header.setSectionResizeMode(index, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        layout.addWidget(self.table, 1)
        self.empty_label = QLabel(tr('logs.empty'))
        self.empty_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.empty_label)
        self._local_qss = """
            QWidget#logPage { background: transparent; }
            QWidget#logPage QLabel { color: #C8B5EA; background: transparent; }
            QComboBox#logFilter, QPushButton#logClearButton {
                color: #E9E4F1; background: #292238; border: 1px solid #514264;
                border-radius: 5px; padding: 7px 10px;
            }
            QComboBox#logFilter QAbstractItemView {
                color: #E9E4F1; background: #292238;
                selection-background-color: #69499B;
            }
            QPushButton#logClearButton:disabled { color: #776C85; background: #211B2C; }
            QTableWidget#logTable {
                color: #E9E4F1; background: #17131F;
                alternate-background-color: #211B2C;
                border: 1px solid #443653; border-radius: 5px;
                selection-background-color: #493361; gridline-color: transparent;
            }
            QTableWidget#logTable::item { padding: 5px 8px; border: none; }
            QTableWidget#logTable QHeaderView::section {
                color: #C8B5EA; background: #30283F; border: none;
                border-bottom: 1px solid #514264; padding: 7px 9px;
            }
        """
        self.apply_theme_colors()
        twitch_service.log_received.connect(self.add_log)
        self.refresh()

    def retranslate_ui(self):
        """Translate controls without modifying stored diagnostic messages."""
        self.filter_label.setText(tr('logs.filter'))
        self.filter_box.setItemText(0, tr('logs.all'))
        self.clear_button.setText(tr('logs.clear'))
        self.table.setHorizontalHeaderLabels([
            tr('logs.time'), tr('logs.level'), tr('logs.source'),
            tr('logs.message'), '×'
        ])
        self.empty_label.setText(tr('logs.empty'))
        self.refresh()

    def apply_theme_colors(self, theme_name='purple'):
        c = PALETTES.get(theme_name, PALETTES['purple'])
        self.setStyleSheet(component_qss(self._local_qss) + scroll_style(c))
        button_style(self.clear_button, c, 'trash')
        filter_style(self.filter_box, c)
        self.COLORS = {'INFO': component_color('#C8B5EA'), 'WARNING': component_color('#F0A36B'), 'ERROR': component_color('#E58B91')}
        self.refresh()

    def add_log(self, data):
        if not isinstance(data, dict):
            return
        level = str(data.get('level') or 'INFO').upper()
        if level not in self.COLORS:
            level = 'INFO'
        source = str(data.get('source') or 'MichiLive')
        message = str(data.get('message') or '')
        if not message:
            return
        # Regroupe les répétitions consécutives (ex. erreurs OAuth en boucle).
        if self.records and all((self.records[-1][key] == value) for key, value in
                                [('level', level), ('source', source), ('message', message)]):
            self.records[-1]['count'] += 1
            self.records[-1]['timestamp'] = datetime.now().strftime('%H:%M:%S')
        else:
            self.records.append({'level': level, 'source': source, 'message': message,
                                 'count': 1, 'timestamp': datetime.now().strftime('%H:%M:%S')})
        self.refresh()

    def clear_history(self):
        self.records.clear()
        self.refresh()

    def refresh(self, *_):
        choice = self.filter_box.currentData()
        visible = [r for r in reversed(self.records) if choice == 'all' or r['level'] == choice]
        self.table.setUpdatesEnabled(False)
        try:
            self.table.setRowCount(len(visible))
            for row, record in enumerate(visible):
                values = [record['timestamp'], record['level'], record['source'],
                          record['message'], str(record['count'])]
                for col, value in enumerate(values):
                    item = QTableWidgetItem(value)
                    item.setToolTip(value)
                    if col == 1:
                        item.setForeground(QColor(self.COLORS[record['level']]))
                    elif col == 0:
                        item.setForeground(QColor(component_color('#AFA4C5')))
                    self.table.setItem(row, col, item)
        finally:
            self.table.setUpdatesEnabled(True)
        total = sum(r['count'] for r in self.records)
        self.counter.setText(tr('logs.count_one' if total == 1 else 'logs.count_many', count=total))
        self.empty_label.setVisible(not visible)
        self.clear_button.setEnabled(bool(self.records))
