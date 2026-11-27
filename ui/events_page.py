from i18n import tr
from themes.palettes import PALETTES
from ui.chat_design import button_style, filter_style, scroll_style
"""Historique en mémoire des événements Twitch pour MichiLive V0.2."""
from collections import deque
from datetime import datetime

from themes.palettes import EVENTS_COLORS, CHAT_COLORS
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView,
)


EVENTS_QSS = '''
            QWidget#eventsPage { background: transparent; }
            QLabel#eventsFilterLabel { color: #C8B5EA; background: transparent; }
            QLabel#eventsCounter, QLabel#eventsEmptyLabel {
                color: #AFA4C5; background: transparent;
            }
            QComboBox#eventsFilter {
                color: #E9E4F1;
                background-color: #292238;
                border: 1px solid #514264;
                border-radius: 5px;
                padding: 6px 9px;
                min-height: 21px;
            }
            QComboBox#eventsFilter:hover { border-color: #9270C3; }
            QComboBox#eventsFilter QAbstractItemView {
                color: #E9E4F1;
                background-color: #292238;
                selection-background-color: #69499B;
                selection-color: #FFFFFF;
                border: 1px solid #514264;
                outline: 0;
            }
            QPushButton#eventsClearButton {
                color: #E9E4F1;
                background-color: #292238;
                border: 1px solid #514264;
                border-radius: 5px;
                padding: 7px 12px;
            }
            QPushButton#eventsClearButton:hover:!disabled {
                background-color: #3B2E50;
                border-color: #9270C3;
            }
            QPushButton#eventsClearButton:disabled {
                color: #776C85;
                background-color: #211B2C;
                border-color: #342B42;
            }
            QTableWidget#eventsTable {
                color: #E9E4F1;
                background-color: #17131F;
                alternate-background-color: #211B2C;
                border: 1px solid #443653;
                border-radius: 5px;
                gridline-color: transparent;
                selection-background-color: #493361;
                selection-color: #FFFFFF;
                outline: 0;
            }
            QTableWidget#eventsTable::item {
                padding: 5px 8px;
                border: none;
            }
            QHeaderView#eventsTable { background-color: #30283F; }
            QTableWidget#eventsTable QHeaderView::section {
                color: #C8B5EA;
                background-color: #30283F;
                border: none;
                border-bottom: 1px solid #514264;
                padding: 7px 9px;
                font-weight: 600;
            }
            QTableWidget#eventsTable QTableCornerButton::section {
                background-color: #30283F;
                border: none;
            }
            QTableWidget#eventsTable QScrollBar:vertical {
                background: #17131F;
                width: 10px;
                margin: 0;
            }
            QTableWidget#eventsTable QScrollBar::handle:vertical {
                background: #514264;
                border-radius: 4px;
                min-height: 24px;
            }
            QTableWidget#eventsTable QScrollBar::add-line:vertical,
            QTableWidget#eventsTable QScrollBar::sub-line:vertical {
                height: 0;
            }
        '''


class EventsPage(QWidget):
    MAX_EVENTS = 200
    TYPES = {
        'follow': ('Follow', '#7DD3A7'),
        'sub': ('Sub', '#BBA1F0'),
        'gift_sub': ('Gift Sub', '#65C9F4'),
        'raid': ('Raid', '#F0A36B'),
    }

    def __init__(self, twitch_service, parent=None):
        super().__init__(parent)
        self.setObjectName('eventsPage')
        self.events = deque(maxlen=self.MAX_EVENTS)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 18, 16, 16)
        layout.setSpacing(12)

        controls = QHBoxLayout()
        controls.setSpacing(10)
        self.filter_label = QLabel(tr('events.filter'))
        filter_label = self.filter_label
        filter_label.setObjectName('eventsFilterLabel')
        controls.addWidget(filter_label)
        self.filter_box = QComboBox()
        self.filter_box.setObjectName('eventsFilter')
        self.filter_box.setFixedSize(130, 36)
        self.filter_box.addItem(tr('events.all'), 'all')
        for key, (label, _) in self.TYPES.items():
            self.filter_box.addItem(label, key)
        self.filter_box.currentIndexChanged.connect(self.refresh)
        controls.addWidget(self.filter_box)
        controls.addStretch()
        self.counter = QLabel(tr('events.count', count=0))
        self.counter.setObjectName('eventsCounter')
        controls.addWidget(self.counter)
        self.clear_button = QPushButton(tr('events.clear'))
        self.clear_button.setObjectName('eventsClearButton')
        self.clear_button.clicked.connect(self.clear_history)
        self.clear_button.setFixedSize(170, 36)
        controls.addWidget(self.clear_button)
        layout.addLayout(controls)

        self.table = QTableWidget(0, 4)
        self.table.setObjectName('eventsTable')
        self.table.setHorizontalHeaderLabels([tr('events.time'), tr('events.event'), tr('events.user'), tr('events.details')])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(36)
        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setFixedHeight(40)
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        layout.addWidget(self.table, 1)

        self.empty_label = QLabel(tr('events.empty'))
        self.empty_label.setObjectName('eventsEmptyLabel')
        self.empty_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.empty_label)

        # Styles limités à cette page : pas d'impact sur les autres onglets.
        self.apply_theme_colors('purple')

        twitch_service.event_received.connect(self.add_event)
        self.refresh()
        

    def retranslate_ui(self):
        self.filter_label.setText(tr('events.filter'))
        self.filter_box.setItemText(0, tr('events.all'))
        self.clear_button.setText(tr('events.clear'))
        self.table.setHorizontalHeaderLabels([tr('events.time'), tr('events.event'), tr('events.user'), tr('events.details')])
        self.empty_label.setText(tr('events.empty'))
        self.refresh()

    def apply_theme_colors(self, theme_name='purple'):
        """Prépare les couleurs locales ; violet conservé à l'identique."""
        palette = EVENTS_COLORS.get(theme_name, EVENTS_COLORS['purple'])
        qss = EVENTS_QSS
        for original, replacement in palette.items():
            qss = qss.replace(original, replacement)
        c = PALETTES.get(theme_name, PALETTES['purple'])
        self.setStyleSheet(qss + scroll_style(c))
        button_style(self.clear_button, c, 'trash')
        filter_style(self.filter_box, c)
        self._timestamp_color = CHAT_COLORS.get(theme_name, CHAT_COLORS['purple'])['badge']
        self.refresh()

    def add_event(self, event):
        if not isinstance(event, dict) or event.get('type') not in self.TYPES:
            return
        record = dict(event)
        record.setdefault('timestamp', datetime.now().astimezone().isoformat())
        self.events.append(record)
        self.refresh()

    def clear_history(self):
        self.events.clear()
        self.refresh()

    @staticmethod
    def _time_label(event):
        value = event.get('timestamp')
        if value:
            try:
                return datetime.fromisoformat(str(value).replace('Z', '+00:00')).astimezone().strftime('%H:%M:%S')
            except (ValueError, TypeError):
                pass
        return datetime.now().strftime('%H:%M:%S')

    @staticmethod
    def _details(event):
        kind = event.get('type')
        if kind == 'raid' and event.get('count') is not None:
            return f"{event['count']} viewers"
        if kind == 'gift_sub' and event.get('count') is not None:
            return f"{event['count']} abonnement(s) offert(s)"
        if kind == 'sub' and event.get('tier'):
            tiers = {'1000': 'Tier 1', '2000': 'Tier 2', '3000': 'Tier 3'}
            return tiers.get(str(event['tier']), f"Tier {event['tier']}")
        return str(event.get('description') or '')

    def refresh(self, *_):
        selected = self.filter_box.currentData()
        visible = [event for event in reversed(self.events)
                   if selected == 'all' or event.get('type') == selected]
        self.table.setUpdatesEnabled(False)
        try:
            self.table.setRowCount(len(visible))
            for row, event in enumerate(visible):
                label, color = self.TYPES[event['type']]
                values = [self._time_label(event), label,
                          str(event.get('user') or tr('events.anonymous')), self._details(event)]
                for col, value in enumerate(values):
                    item = QTableWidgetItem(value)
                    if col == 1:
                        item.setForeground(QColor(color))
                    if col == 0:
                        item.setForeground(QColor(self._timestamp_color))
                    self.table.setItem(row, col, item)
        finally:
            self.table.setUpdatesEnabled(True)
        total = len(self.events)
        self.counter.setText(tr('events.count' if total == 1 else 'events.count_plural', count=total))
        self.empty_label.setVisible(not visible)
        self.clear_button.setEnabled(bool(self.events))
