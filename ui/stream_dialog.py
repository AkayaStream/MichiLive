from i18n import tr
"""Non-blocking stream metadata editor; service owns the HTTP workers."""
from ui.dialog_chrome import prepare_dialog, show_warning
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QLineEdit,
                               QComboBox, QLabel, QHBoxLayout, QPushButton, QMessageBox, QWidget)

class StreamDialog(QDialog):
    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service = service
        self.setWindowTitle(tr("stream.01"))
        self.setMinimumWidth(480)
        self.category_id = None
        self._categories = []
        self._loading = True
        self._saving = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(prepare_dialog(self))
        content = QWidget(self)
        outer.addWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)
        form = QFormLayout()
        self.title_input = QLineEdit()
        self.title_input.setMaxLength(140)
        form.addRow(tr("stream.02"), self.title_input)
        self.category_input = QComboBox()
        self.category_input.setEditable(True)
        self.category_input.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.category_input.setMinimumWidth(300)
        self.category_input.currentIndexChanged.connect(self._selected_category)
        self.category_input.lineEdit().textEdited.connect(self._category_edited)
        form.addRow(tr("stream.03"), self.category_input)
        layout.addLayout(form)
        self.status = QLabel(tr("stream.04"))
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        buttons.addStretch()
        self.cancel_button = QPushButton(tr("stream.05"))
        self.cancel_button.setObjectName('commandActionButton')
        self.cancel_button.setMinimumHeight(36)
        self.cancel_button.setMinimumWidth(104)
        self.cancel_button.clicked.connect(self.reject)
        self.save_button = QPushButton(tr("stream.06"))
        self.save_button.setObjectName('commandPrimaryButton')
        self.save_button.setMinimumHeight(36)
        self.save_button.setMinimumWidth(104)
        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self._save)
        buttons.addWidget(self.save_button)
        buttons.addWidget(self.cancel_button)
        layout.addLayout(buttons)
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(400)
        self.search_timer.timeout.connect(self._search)
        service.channel_loaded.connect(self._loaded)
        service.channel_categories.connect(self._categories_loaded)
        service.channel_saved.connect(self._saved)
        service.channel_failed.connect(self._failed)
        service.fetch_channel()

    def _loaded(self, data):
        if not self.isVisible():
            return
        self._loading = False
        self.title_input.setText(data.get('title') or '')
        self.category_id = data.get('game_id') or None
        self.category_input.blockSignals(True)
        self.category_input.clear()
        name = data.get('game_name') or ''
        if name:
            self.category_input.addItem(name, self.category_id)
            self.category_input.setCurrentIndex(0)
        else:
            self.category_input.setEditText('')
        self.category_input.blockSignals(False)
        self.status.setText(tr("stream.07"))
        self.save_button.setEnabled(True)

    def _selected_category(self, index):
        if index >= 0:
            self.category_id = self.category_input.itemData(index)

    def _category_edited(self, text):
        self.category_id = None
        self.save_button.setEnabled(not self._loading and not self._saving)
        if len(text.strip()) >= 2:
            self.search_timer.start()
        else:
            self.search_timer.stop()

    def _search(self):
        query = self.category_input.currentText().strip()
        if len(query) >= 2:
            self.service.search_channel_categories(query)

    def _categories_loaded(self, query, categories):
        if not self.isVisible() or self.category_input.currentText().strip() != query:
            return
        self.category_input.blockSignals(True)
        self.category_input.clear()
        for category in categories:
            self.category_input.addItem(category.get('name', ''), category.get('id'))
        self.category_input.setEditText(query)
        self.category_input.blockSignals(False)
        if categories:
            self.category_input.showPopup()

    def _save(self):
        title = self.title_input.text().strip()
        if not title:
            show_warning(self, tr("stream.08"), tr("stream.09"))
            return
        category_name = self.category_input.currentText().strip()
        if category_name and not self.category_id:
            show_warning(self, tr("stream.10"), tr("stream.11"))
            return
        self._saving = True
        self.save_button.setEnabled(False)
        self.status.setText(tr("stream.12"))
        payload = {'title': title}
        if self.category_id:
            payload['game_id'] = self.category_id
        self.service.update_channel(payload)

    def _saved(self):
        if self.isVisible():
            self.accept()

    def _failed(self, operation, message):
        if not self.isVisible():
            return
        self.status.setText(tr('stream.error', message=message))
        if operation == 'update':
            self._saving = False
            self.save_button.setEnabled(True)
        elif operation == 'read':
            self._loading = False
