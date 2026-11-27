from i18n import tr, get_language
from core.global_hotkey import hotkey_text
from core.event_reactions import VARIABLES, TOKEN
from ui.audio_calibration import AudioCalibration
from ui.settings_page import ToggleSwitch
from ui.chat_design import scroll_style, icon
from themes.palettes import PALETTES
from PySide6.QtCore import QSize
from html import escape
import json
import os
import re
import uuid
from pathlib import Path

from PySide6.QtCore import Qt, QStandardPaths, Signal, QEvent, QPoint, QMimeData, QTimer, QUrl
from ui.dialog_chrome import prepare_dialog, style_dialog_buttons, show_warning, dialog_colors
from PySide6.QtGui import QDrag, QDesktopServices
from shiboken6 import isValid
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QFrame, QGridLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QScrollArea, QTabWidget,
    QVBoxLayout, QWidget, QDialog, QDialogButtonBox, QFormLayout,
    QMessageBox, QSpinBox, QTextEdit,
)



class CommandCard(QGroupBox):
    def __init__(self, title=""):
        super().__init__()
        self.setObjectName("commandCard")
        self._title = title
        self._heading = QLabel(title, self)
        self._heading.setObjectName("commandCardHeading")
        self._heading.setWordWrap(True)

    def title(self):
        return self._title

    def setTitle(self, title):
        self._title = title
        if isValid(self._heading):
            self._heading.setText(title)

    def finish(self):
        layout = self.layout()
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)
        if isinstance(layout, QFormLayout):
            layout.insertRow(0, self._heading)
            layout.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            layout.setRowWrapPolicy(QFormLayout.WrapLongRows)
        else:
            layout.insertWidget(0, self._heading)


class AudioActionSelector(QWidget):
    """Sélecteur exclusif, sans popup, compatible avec les valeurs OBS existantes."""

    changed = Signal()

    def __init__(self, choices, selected='ignore', parent=None):
        super().__init__(parent)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons = {}
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        for text, value in choices:
            button = QPushButton(text, self)
            button.setCheckable(True)
            button.setMinimumHeight(32)
            button.setObjectName('commandActionButton')
            button.setToolTip(text)
            self._group.addButton(button)
            self._buttons[value] = button
            layout.addWidget(button)
            button.toggled.connect(self._refresh_styles)
        self._buttons.get(selected, self._buttons['ignore']).setChecked(True)
        self._group.buttonClicked.connect(lambda _button: self.changed.emit())
        self._refresh_styles()

    def currentData(self):
        for value, button in self._buttons.items():
            if button.isChecked():
                return value
        return 'ignore'

    def _refresh_styles(self, *_):
        for button in self._buttons.values():
            desired = 'commandPrimaryButton' if button.isChecked() else 'commandActionButton'
            if button.objectName() != desired:
                button.setObjectName(desired)
                button.style().unpolish(button)
                button.style().polish(button)
                button.update()


class DraggableSceneButton(QPushButton):
    """Clic = activer une scène ; glisser sur un autre favori = réordonner."""

    MIME_TYPE = 'application/x-michilive-obs-favorite'

    def __init__(self, scene_name, reorder_callback, parent=None):
        super().__init__(scene_name, parent)
        self.scene_name = scene_name
        self.reorder_callback = reorder_callback
        self._press_pos = None
        self.setAcceptDrops(True)
        self.setToolTip(tr('commands.056'))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_pos = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (self._press_pos is not None
                and event.buttons() & Qt.MouseButton.LeftButton
                and (event.position().toPoint() - self._press_pos).manhattanLength()
                >= QApplication.startDragDistance()):
            self._press_pos = None
            drag = QDrag(self)
            data = QMimeData()
            data.setData(self.MIME_TYPE, self.scene_name.encode('utf-8'))
            drag.setMimeData(data)
            self.setDown(False)
            # A drag is not a click: no scene switch should be triggered.
            was_blocked = self.blockSignals(True)
            try:
                drag.exec(Qt.DropAction.MoveAction)
            finally:
                self.blockSignals(was_blocked)
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._press_pos = None
        super().mouseReleaseEvent(event)

    def dragEnterEvent(self, event):
        if (event.mimeData().hasFormat(self.MIME_TYPE)
                and event.source() is not self
                and isinstance(event.source(), DraggableSceneButton)):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        if not event.mimeData().hasFormat(self.MIME_TYPE):
            event.ignore()
            return
        source = event.source()
        if not isinstance(source, DraggableSceneButton) or source is self:
            event.ignore()
            return
        if source.reorder_callback != self.reorder_callback:
            event.ignore()
            return
        # Delay the layout rebuild until Qt finishes processing the drop.
        # Otherwise refresh_obs_controls() deletes the widgets mid-event.
        QTimer.singleShot(0, lambda src=source.scene_name, dst=self.scene_name:
                          self.reorder_callback(src, dst))
        event.acceptProposedAction()


class OBSFavoritesDialog(QDialog):
    """Sélection des favoris OBS sans modifier les réglages avant validation."""

    def __init__(self, scenes, favorites, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr('commands.050'))
        self.resize(420, 420)
        self.selected = list(favorites[:6])
        self.checks = {}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(prepare_dialog(self))
        content_body = QWidget(self)
        outer.addWidget(content_body, 1)
        layout = QVBoxLayout(content_body)
        layout.setContentsMargins(12, 12, 12, 12)
        self.counter = QLabel()
        layout.addWidget(self.counter)
        note = QLabel(tr('commands.051'))
        note.setWordWrap(True)
        layout.addWidget(note)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        self.list_layout = QVBoxLayout(content)
        for name in dict.fromkeys([*favorites, *scenes]):
            checkbox = ToggleSwitch(name + (tr('commands.055') if name not in scenes else ''))
            checkbox.colors = dialog_colors(self)
            checkbox.setChecked(name in self.selected)
            checkbox.setEnabled(name in scenes or name in self.selected)
            checkbox.toggled.connect(lambda checked, n=name: self.toggle(n, checked))
            self.checks[name] = checkbox
            self.list_layout.addWidget(checkbox)
        if not self.checks:
            self.list_layout.addWidget(QLabel(tr('commands.052')))
        self.list_layout.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save |
            QDialogButtonBox.StandardButton.Cancel
        )

        save_button = buttons.button(QDialogButtonBox.StandardButton.Save)
        cancel_button = buttons.button(QDialogButtonBox.StandardButton.Cancel)

        save_button.setText(tr('commands.053'))
        save_button.setObjectName("commandPrimaryButton")

        cancel_button.setText(tr('commands.054'))
        cancel_button.setObjectName("commandActionButton")

        style_dialog_buttons(buttons)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.refresh()

    def toggle(self, name, checked):
        if checked:
            if len(self.selected) >= 6:
                self.checks[name].blockSignals(True)
                self.checks[name].setChecked(False)
                self.checks[name].blockSignals(False)
                return
            if name not in self.selected:
                self.selected.append(name)
        elif name in self.selected:
            self.selected.remove(name)
        self.refresh()

    def refresh(self):
        self.counter.setText(f"{tr('commands.050')} · {len(self.selected)} / 6")
        for name, checkbox in self.checks.items():
            checkbox.setEnabled(name in self.selected or len(self.selected) < 6)


class CommandDialog(QDialog):
    """Éditeur de commande : configuration uniquement, aucune exécution."""

    def __init__(self, parent=None, command=None, existing_triggers=(), obs_scenes=()):
        super().__init__(parent)
        self.original = command or {}
        self.existing_triggers = {x.lower() for x in existing_triggers}
        self.setWindowTitle(tr('commands.043') if command else tr('commands.044'))
        self.setMinimumWidth(460)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(prepare_dialog(self))
        content = QWidget(self)
        outer.addWidget(content)
        form = QFormLayout(content)
        self._dialog_form = form
        form.setContentsMargins(12, 12, 12, 12)
        form.setSpacing(12)

        self.trigger = QLineEdit(self.original.get("trigger", ""))
        self.trigger.setPlaceholderText("!discord")
        form.addRow(tr('commands.029'), self.trigger)

        self.action = QComboBox()
        self.action.addItem(tr('commands.027'), "message")
        self.action.addItem(tr('commands.028'), "obs_scene")
        self.action.addItem(tr('commands.017'), "poll")
        form.addRow(tr('commands.030'), self.action)

        self.message = QTextEdit()
        self.message.setPlaceholderText(tr('commands.045'))
        self.message.setMaximumHeight(90)
        form.addRow(tr('commands.031'), self.message)

        self.scene = QComboBox()
        self.scene.setEditable(True)
        self.scene.addItems(obs_scenes)
        self.scene.setToolTip(tr('commands.046'))
        form.addRow(tr('commands.032'), self.scene)

        self.poll_question = QLineEdit()
        self.poll_question.setMaxLength(60)
        self.poll_question.setPlaceholderText(tr('commands.049'))
        form.addRow(tr('commands.033'), self.poll_question)

        self.poll_options = QTextEdit()
        self.poll_options.setPlaceholderText(tr('commands.047'))
        self.poll_options.setMaximumHeight(80)
        form.addRow(tr('commands.034'), self.poll_options)

        self.poll_duration = QSpinBox()
        self.poll_duration.setRange(15, 1800)
        self.poll_duration.setSuffix(tr('commands.048'))
        self.poll_duration.setValue(60)
        form.addRow(tr('commands.035'), self.poll_duration)

        self.permission = QComboBox()
        self.permission.addItem(tr('commands.038'), "everyone")
        self.permission.addItem(tr('commands.039'), "moderators")
        self.permission.addItem(tr('commands.040'), "broadcaster")
        form.addRow(tr('commands.036'), self.permission)

        self.cooldown = QSpinBox()
        self.cooldown.setRange(0, 86400)
        self.cooldown.setSuffix(tr('commands.048'))
        self.cooldown.setValue(30)
        form.addRow(tr('commands.037'), self.cooldown)

        self.show_execution = ToggleSwitch(tr('commands.041'))
        self.show_execution.colors = dialog_colors(self)
        form.addRow(self.show_execution)
        self.enabled = ToggleSwitch(tr('commands.042'))
        self.enabled.colors = dialog_colors(self)
        self.enabled.setChecked(True)
        form.addRow(self.enabled)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        style_dialog_buttons(buttons)
        buttons.accepted.connect(self.validate_and_accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

        if command:
            self._select(self.action, command.get("action", "message"))
            self.message.setPlainText(command.get("message", ""))
            self.scene.setCurrentText(command.get("scene", ""))
            self.poll_question.setText(command.get("poll_question", ""))
            self.poll_options.setPlainText("\n".join(command.get("poll_options", [])))
            self.poll_duration.setValue(command.get("poll_duration", 60))
            self._select(self.permission, command.get("permission", "everyone"))
            self.cooldown.setValue(command.get("cooldown", 30))
            self.show_execution.setChecked(command.get("show_execution", False))
            self.enabled.setChecked(command.get("enabled", True))

        self.action.currentIndexChanged.connect(self.update_fields)
        self.update_fields()

    @staticmethod
    def _select(combo, value):
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def update_fields(self):
        action = self.action.currentData()
        self.message.setVisible(action == "message")
        self.scene.setVisible(action == "obs_scene")
        self.poll_question.setVisible(action == "poll")
        self.poll_options.setVisible(action == "poll")
        self.poll_duration.setVisible(action == "poll")
        layout = self._dialog_form
        for widget in (self.message, self.scene, self.poll_question,
                       self.poll_options, self.poll_duration):
            label = layout.labelForField(widget)
            if label:
                label.setVisible(not widget.isHidden())

        if action == "obs_scene":
            self._select(self.permission, "broadcaster")
            self.permission.setEnabled(False)
        else:
            self.permission.setEnabled(True)

    def validate_and_accept(self):
        trigger = self.trigger.text().strip()
        if not re.fullmatch(r"![^\s!]{1,40}", trigger):
            show_warning(self, tr('commands.099'),
                                tr('commands.100'))
            return
        old = self.original.get("trigger", "").lower()
        if trigger.lower() in self.existing_triggers and trigger.lower() != old:
            show_warning(self, tr('commands.101'), tr('commands.102'))
            return
        action = self.action.currentData()
        if action == "message" and not self.message.toPlainText().strip():
            show_warning(self, tr('commands.103'), tr('commands.104'))
            return
        if action == "obs_scene" and not self.scene.currentText().strip():
            show_warning(self, tr('commands.105'), tr('commands.106'))
            return
        if action == "poll":
            options = [x.strip() for x in self.poll_options.toPlainText().splitlines() if x.strip()]
            if not self.poll_question.text().strip() or not 2 <= len(options) <= 5:
                show_warning(self, tr('commands.107'),
                                    tr('commands.108'))
                return
            if any(len(option) > 25 for option in options) or len(set(x.casefold() for x in options)) != len(options):
                show_warning(self, tr('commands.109'),
                                    tr('commands.110'))
                return
        self.accept()

    def result_data(self):
        action = self.action.currentData()
        return {
            "id": self.original.get("id") or str(uuid.uuid4()),
            "trigger": self.trigger.text().strip(),
            "action": action,
            "message": self.message.toPlainText().strip(),
            "scene": self.scene.currentText().strip(),
            "poll_question": self.poll_question.text().strip(),
            "poll_options": [x.strip() for x in self.poll_options.toPlainText().splitlines() if x.strip()],
            "poll_duration": self.poll_duration.value(),
            "permission": "broadcaster" if action == "obs_scene" else self.permission.currentData(),
            "cooldown": self.cooldown.value(),
            "show_execution": self.show_execution.isChecked(),
            "enabled": self.enabled.isChecked(),
        }


class PollDialog(QDialog):
    """Saisie d'un sondage Twitch sans requête réseau dans l'interface."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr('commands.057'))
        self.setMinimumWidth(440)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(prepare_dialog(self))
        content = QWidget(self)
        outer.addWidget(content)
        form = QFormLayout(content)
        self._dialog_form = form
        form.setContentsMargins(12, 12, 12, 12)
        form.setSpacing(12)

        self.question = QLineEdit()
        self.question.setMaxLength(60)
        self.question.setPlaceholderText(tr('commands.058'))
        form.addRow(tr('commands.033'), self.question)

        self.choices = QTextEdit()
        self.choices.setPlaceholderText(tr('commands.059'))
        self.choices.setPlainText("Oui\nNon" if get_language() == "fr" else "Yes\nNo")
        self.choices.setMaximumHeight(120)
        form.addRow(tr('commands.034'), self.choices)

        self.duration = QSpinBox()
        self.duration.setRange(15, 1800)
        self.duration.setValue(60)
        self.duration.setSuffix(tr('commands.048'))
        form.addRow(tr('commands.035'), self.duration)

        note = QLabel(tr('commands.060'))
        note.setWordWrap(True)
        form.addRow(note)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr('commands.061'))
        buttons.button(QDialogButtonBox.StandardButton.Ok).setObjectName("commandPrimaryButton")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr('commands.054'))
        style_dialog_buttons(buttons, tr('commands.061'))
        buttons.accepted.connect(self.validate_and_accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def validate_and_accept(self):
        question = self.question.text().strip()
        choices = [line.strip() for line in self.choices.toPlainText().splitlines() if line.strip()]
        if not question or not 2 <= len(choices) <= 5:
            show_warning(self, tr('commands.107'), tr('commands.111'))
            return
        if any(len(choice) > 25 for choice in choices):
            show_warning(self, tr('commands.112'), tr('commands.113'))
            return
        if len({choice.casefold() for choice in choices}) != len(choices):
            show_warning(self, tr('commands.114'), tr('commands.115'))
            return
        self.accept()

    def result_data(self):
        return (
            self.question.text().strip(),
            [line.strip() for line in self.choices.toPlainText().splitlines() if line.strip()],
            self.duration.value(),
        )


class CommandsPage(QWidget):
    local_command_requested = Signal(str)
    obs_scene_requested = Signal(str)
    shoutout_requested = Signal(str)
    poll_requested = Signal(str, list, int)
    raid_settings_changed = Signal(dict)
    rewards_refresh_requested = Signal()
    reward_reactions_changed = Signal(dict)
    stream_edit_requested = Signal()
    automation_settings_changed = Signal(dict)

    """Configuration locale des commandes ; actions non connectées."""

    def __init__(self, parent=None):
        super().__init__(parent)
        base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)
        self.data_path = Path(base) / "commands.json"
        self.raid_settings_path = self.data_path.with_name("raid_shoutout.json")
        self.raid_settings = self.load_raid_settings()
        self.commands = self.load_commands()
        self.obs_scenes = []
        self.obs_active_scene = ''
        self.obs_connected = False
        self.favorites_path = self.data_path.with_name('obs_favorites.json')
        self.obs_favorites = self.load_obs_favorites()
        self.reward_reactions_path = self.data_path.with_name('reward_reactions.json')
        self.reward_reactions = self.load_reward_reactions()
        self.available_rewards = []
        self.rewards_loaded = False
        self.automation_path = self.data_path.with_name('obs_automations.json')
        self.automation_settings = self.load_automation_settings()
        self.obs_inputs = []
        self._automation_loading = False
        self.clips_manager = None
        self._clips_state = "disconnected"
        self._clips_last = ""
        self._clips_notice = None
        self.setup_ui()
        for card in self.findChildren(CommandCard):
            card.finish()
        self.apply_design("purple")
        self.refresh_commands()
        self.refresh_obs_controls()

    DEFAULT_RAID_SETTINGS = {
        "enabled": False,
        "minimum": 1,
        "welcome_enabled": False,
        "welcome_text": "Merci @{user} pour le raid de {viewers} viewers ! Bienvenue à tous 💜",
    }

    def load_raid_settings(self):
        defaults = self.DEFAULT_RAID_SETTINGS.copy()
        try:
            data = json.loads(self.raid_settings_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                defaults["enabled"] = data.get("enabled") is True
                defaults["minimum"] = data.get("minimum") if type(data.get("minimum")) is int and data["minimum"] in (1, 5, 10, 20) else 1
                defaults["welcome_enabled"] = data.get("welcome_enabled") is True
                text = data.get("welcome_text")
                if isinstance(text, str) and text.strip() and len(text.encode("utf-8")) <= 450:
                    defaults["welcome_text"] = text
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            show_warning(self, "Shoutout automatique", f"Réglages illisibles : {exc}")
        return defaults

    def save_raid_settings(self):
        data = {
            "enabled": self.auto_shoutout.isChecked(),
            "minimum": self.raid_minimum.currentData(),
            "welcome_enabled": self.raid_welcome_message.isChecked(),
            "welcome_text": self.raid_welcome_text.text().strip(),
        }
        if not data["welcome_text"]:
            data["welcome_text"] = self.DEFAULT_RAID_SETTINGS["welcome_text"]
        if len(data["welcome_text"].encode("utf-8")) > 450:
            show_warning(self, "Message trop long", "Le message doit faire au maximum 450 octets UTF-8.")
            return
        try:
            self.raid_settings_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.raid_settings_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.raid_settings_path)
        except OSError as exc:
            show_warning(self, "Shoutout automatique", f"Sauvegarde impossible : {exc}")
            return
        self.raid_settings = data
        self.raid_settings_changed.emit(data.copy())

    def update_raid_controls(self):
        active = self.auto_shoutout.isChecked()
        self.raid_minimum.setEnabled(active)
        self.raid_welcome_message.setEnabled(active)
        self.raid_welcome_text.setEnabled(active and self.raid_welcome_message.isChecked())

    def load_obs_favorites(self):
        try:
            data = json.loads(self.favorites_path.read_text(encoding='utf-8'))
            if isinstance(data, list):
                return list(dict.fromkeys(x for x in data if isinstance(x, str) and x))[:6]
        except (OSError, ValueError):
            pass
        return []

    def save_obs_favorites(self):
        try:
            self.favorites_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.favorites_path.with_suffix('.tmp')
            tmp.write_text(json.dumps(self.obs_favorites, ensure_ascii=False, indent=2), encoding='utf-8')
            os.replace(tmp, self.favorites_path)
        except OSError as exc:
            show_warning(self, 'Favoris OBS', str(exc))

    def set_obs_status(self, status):
        self.obs_connected = status == 'connected'
        if hasattr(self, "automation_status"):
            self._update_automation_status()
        if not self.obs_connected:
            self.obs_scenes = []
            self.obs_active_scene = ''
            self.refresh_obs_controls()

    def set_obs_scenes(self, names, active):
        self.obs_scenes = list(dict.fromkeys(names))
        self.obs_active_scene = active
        self.refresh_obs_controls()
        self.refresh_automation_scene_choices()

    def set_obs_inputs(self, inputs):
        self.obs_inputs = [item for item in inputs if isinstance(item, dict) and item.get('name')]
        self.refresh_automation_inputs()

    def load_automation_settings(self):
        default = {'enabled': False, 'rules': {}}
        try:
            data = json.loads(self.automation_path.read_text(encoding='utf-8'))
            if isinstance(data, dict):
                rules = data.get('rules', {})
                if isinstance(rules, dict):
                    for scene, entries in rules.items():
                        if not isinstance(scene, str) or not isinstance(entries, dict):
                            continue
                        valid = {}
                        for source, action in entries.items():
                            if isinstance(source, str) and action in ('mute', 'unmute'):
                                valid[source] = action
                        if valid:
                            default['rules'][scene] = valid
                default['enabled'] = data.get('enabled') is True
        except (OSError, ValueError, TypeError):
            pass
        return default

    def create_automation_tab(self):
        scroll, layout = self._scroll_page()
        info = QLabel(tr('commands.062'))
        info.setWordWrap(True)
        layout.addWidget(info)
        self.automation_enabled = ToggleSwitch(tr('commands.063'))
        self.automation_enabled.setChecked(self.automation_settings['enabled'])
        self.automation_enabled.toggled.connect(self.save_automation_settings)
        layout.addWidget(self.automation_enabled)
        self.automation_status = QLabel(tr('commands.064'))
        layout.addWidget(self.automation_status)
        group = CommandCard(tr('commands.066'))
        form = QVBoxLayout(group)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr('commands.067')))
        self.automation_scene = QComboBox()
        self.automation_scene.currentIndexChanged.connect(self.refresh_automation_inputs)
        row.addWidget(self.automation_scene, 1)
        form.addLayout(row)
        self.automation_inputs_layout = QVBoxLayout()
        form.addLayout(self.automation_inputs_layout)
        note = QLabel(tr('commands.068'))
        note.setWordWrap(True)
        form.addWidget(note)
        layout.addWidget(group)
        refresh = self._button(tr('commands.069'), 'commandActionButton', True)
        refresh.clicked.connect(self.automation_refresh_requested.emit)
        layout.addWidget(refresh)
        layout.addStretch()
        self.refresh_automation_scene_choices()
        return scroll

    automation_refresh_requested = Signal()

    def refresh_automation_scene_choices(self):
        if not hasattr(self, 'automation_scene'):
            return
        current = self.automation_scene.currentText()
        saved = list(self.automation_settings['rules'])
        scenes = list(dict.fromkeys([*self.obs_scenes, *saved]))
        self.automation_scene.blockSignals(True)
        self.automation_scene.clear()
        self.automation_scene.addItems(scenes)
        if current in scenes:
            self.automation_scene.setCurrentText(current)
        elif self.obs_active_scene in scenes:
            self.automation_scene.setCurrentText(self.obs_active_scene)
        self.automation_scene.blockSignals(False)
        self.refresh_automation_inputs()

    def refresh_automation_inputs(self, *_):
        if not hasattr(self, 'automation_inputs_layout'):
            return
        self._automation_loading = True
        self._clear_layout(self.automation_inputs_layout)
        scene = self.automation_scene.currentText()
        self._automation_combos = {}
        if not scene:
            self.automation_inputs_layout.addWidget(QLabel(tr('commands.070')))
        else:
            rules = self.automation_settings['rules'].get(scene, {})
            inputs = {item['name']: item for item in self.obs_inputs}
            for name in dict.fromkeys([*inputs, *rules]):
                row = QHBoxLayout()
                label = QLabel(name + (tr('commands.075') if name not in inputs else ''))
                label.setMinimumWidth(140)
                row.addWidget(label, 1)
                choices = [(tr('commands.072'), 'ignore'), (tr('commands.073'), 'unmute'), (tr('commands.074'), 'mute')]
                selector = AudioActionSelector(choices, rules.get(name, 'ignore'))
                selector.changed.connect(self.save_automation_settings)
                row.addWidget(selector, 2)
                self._automation_combos[name] = selector
                self.automation_inputs_layout.addLayout(row)
            if not self._automation_combos:
                self.automation_inputs_layout.addWidget(QLabel(tr('commands.071')))
        self._automation_loading = False

    def save_automation_settings(self, *_):
        if self._automation_loading or not hasattr(self, 'automation_enabled'):
            return
        scene = self.automation_scene.currentText()
        updated = {'enabled': self.automation_enabled.isChecked(),
                   'rules': {key: dict(value) for key, value in self.automation_settings['rules'].items()}}
        if scene:
            rules = {name: combo.currentData() for name, combo in self._automation_combos.items()
                     if combo.currentData() != 'ignore'}
            if rules:
                updated['rules'][scene] = rules
            else:
                updated['rules'].pop(scene, None)
        try:
            self.automation_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.automation_path.with_suffix('.tmp')
            tmp.write_text(json.dumps(updated, ensure_ascii=False, indent=2), encoding='utf-8')
            os.replace(tmp, self.automation_path)
        except OSError as exc:
            show_warning(self, 'Automatisations OBS', f'Sauvegarde impossible : {exc}')
            return
        self.automation_settings = updated
        self.automation_settings_changed.emit({'enabled': updated['enabled'],
                                               'rules': {k: dict(v) for k, v in updated['rules'].items()}})

    def toggle_obs_favorite(self, name):
        if name in self.obs_favorites:
            self.obs_favorites.remove(name)
        elif len(self.obs_favorites) < 6:
            self.obs_favorites.append(name)
        else:
            return
        self.save_obs_favorites()
        self.refresh_obs_controls()

    def reorder_obs_favorite(self, source, target):
        if source == target or source not in self.obs_favorites or target not in self.obs_favorites:
            return
        updated = self.obs_favorites.copy()
        updated.remove(source)
        updated.insert(updated.index(target), source)
        if updated != self.obs_favorites:
            self.obs_favorites = updated
            self.save_obs_favorites()
            self.refresh_obs_controls()

    def refresh_obs_controls(self):
        self.obs_active_label.setText(tr('commands.097') + (self.obs_active_scene or tr('commands.095')))
        previous = self.obs_scene_combo.currentText()
        self.obs_scene_combo.blockSignals(True)
        self.obs_scene_combo.clear()
        self.obs_scene_combo.addItems(self.obs_scenes)
        if previous in self.obs_scenes:
            self.obs_scene_combo.setCurrentText(previous)
        elif self.obs_active_scene in self.obs_scenes:
            self.obs_scene_combo.setCurrentText(self.obs_active_scene)
        self.obs_scene_combo.blockSignals(False)
        self.obs_scene_activate.setEnabled(self.obs_connected and bool(self.obs_scenes))
        self._clear_layout(self.obs_favorite_grid)
        for i, name in enumerate(self.obs_favorites):
            button = DraggableSceneButton(name, self.reorder_obs_favorite)
            button.setObjectName('commandSceneButton')
            button.setMinimumHeight(42)
            button.setEnabled(self.obs_connected and name in self.obs_scenes)
            button.clicked.connect(lambda checked=False, n=name: self.obs_scene_requested.emit(n))
            if name == self.obs_active_scene:
                button.setToolTip(tr('commands.098'))
            self.obs_favorite_grid.addWidget(button, i // 3, i % 3)
        if not self.obs_favorites:
            self.obs_favorite_grid.addWidget(QLabel(tr('commands.094')), 0, 0)
        self.obs_manage_favorites.setEnabled(bool(self.obs_scenes) or bool(self.obs_favorites))

    def manage_obs_favorites(self):
        dialog = OBSFavoritesDialog(self.obs_scenes, self.obs_favorites, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            if dialog.selected != self.obs_favorites:
                self.obs_favorites = dialog.selected
                self.save_obs_favorites()
                self.refresh_obs_controls()

    def load_commands(self):
        try:
            if self.data_path.exists():
                data = json.loads(self.data_path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return [x for x in data if isinstance(x, dict)]
        except (OSError, ValueError) as exc:
            show_warning(self, "Lecture des commandes",
                                f"Impossible de lire le fichier de commandes : {exc}")
        return []

    def save_commands(self):
        try:
            self.data_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.data_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.commands, ensure_ascii=False, indent=2),
                           encoding="utf-8")
            os.replace(tmp, self.data_path)
            return True
        except OSError as exc:
            QMessageBox.critical(self, "Enregistrement impossible", str(exc))
            return False

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 35, 40, 35)
        layout.setSpacing(15)
        title = QLabel(tr('commands.001'))
        title.setObjectName("pageTitle")
        subtitle = QLabel(tr('commands.002'))
        subtitle.setObjectName("pageSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("commandsTabs")
        self.tabs.addTab(self.create_execution_tab(), tr('commands.003'))
        self.tabs.addTab(self.create_configuration_tab(), tr('commands.004'))
        self.tabs.addTab(self.create_rewards_tab(), tr('commands.005'))
        self.tabs.addTab(self.create_automation_tab(), tr('commands.006'))
        self.clips_tab = self.create_clips_tab()
        self.tabs.addTab(self.clips_tab, tr("clips.tab"))
        self.event_reactions_tab = self.create_event_reactions_tab()
        self.tabs.addTab(self.event_reactions_tab, tr("event_reactions.tab"))
        self.tabs.setTabVisible(self.tabs.indexOf(self.clips_tab), False)
        self.tabs.currentChanged.connect(self._on_commands_tab_changed)
        layout.addWidget(self.tabs, 1)


    def _action_icon(self, kind):
        c = getattr(self, '_design_colors', PALETTES['purple'])
        if kind == 'edit':
            from PySide6.QtGui import QPixmap, QPainter, QPen, QColor, QIcon
            pix = QPixmap(32, 32)
            pix.fill(Qt.transparent)
            painter = QPainter(pix)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.scale(2, 2)
            painter.setPen(QPen(QColor(c['accent_hover']), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawLine(3, 13, 5, 8)
            painter.drawLine(5, 8, 12, 1)
            painter.drawLine(12, 1, 15, 4)
            painter.drawLine(15, 4, 8, 11)
            painter.drawLine(8, 11, 3, 13)
            painter.drawLine(10, 3, 13, 6)
            painter.end()
            pix.setDevicePixelRatio(2)
            return QIcon(pix)
        return icon(kind, c['accent_hover'])

    def _status_text(self, label, text, color):
        label.setTextFormat(Qt.RichText)
        label.setText(f'<span style="color:{color}">●</span> {escape(text.lstrip("●○• "))}')

    def _update_automation_status(self):
        self._status_text(self.automation_status, tr('commands.065' if self.obs_connected else 'commands.064'), '#79cfae' if self.obs_connected else '#ed8d9b')

    def _update_clips_status(self):
        state = self._clips_state
        color = {'active':'#79cfae', 'disconnected':'#ed8d9b', 'stopped':'#a4a7b4', 'pending':'#e9b66a'}.get(state, '#e9b66a')
        self._status_text(self.clips_status, tr('clips.state.' + state), color)

    def apply_design(self, theme):
        c = PALETTES.get(theme, PALETTES['purple'])
        self._design_colors = c
        self.tabs.setStyleSheet(f"""
            QTabWidget#commandsTabs::pane {{ border: 1px solid {c['border']}; border-radius: 8px; }}
            QTabWidget#commandsTabs QTabBar::tab {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; border-top-left-radius: 7px; border-top-right-radius: 7px; padding: 10px 14px; margin-right: 3px; }}
            QTabWidget#commandsTabs QTabBar::tab:selected {{ background: {c['accent']}; color: white; }}
            QTabWidget#commandsTabs QTabBar::tab:hover:!selected {{ border-color: {c['accent_hover']}; }}
            QScrollArea#commandsScroll {{ border: none; background: {c['background']}; }}
            QGroupBox#commandCard {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 12px; margin: 0; padding: 0; }}
            QGroupBox#commandCard QLabel {{ background: transparent; border: none; }}
            QLabel#commandCardHeading {{ font-weight: bold; color: {c['text']}; }}
            QComboBox, QLineEdit, QSpinBox, QTextEdit {{ background: {c['background']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 7px; padding: 7px 9px; min-height: 20px; }}
            QComboBox:hover, QLineEdit:hover, QSpinBox:hover, QTextEdit:hover, QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QTextEdit:focus {{ border-color: {c['accent_hover']}; }}
            QComboBox QAbstractItemView {{ background: {c['surface']}; color: {c['text']}; selection-background-color: {c['accent']}; selection-color: white; }}
        """ + scroll_style(c))
        for switch in self.findChildren(ToggleSwitch):
            switch.colors = c
            switch.update()
        self._update_automation_status()
        self._update_clips_status()
        if hasattr(self, 'command_rows'):
            for button in self.findChildren(QPushButton):
                kind = button.property('commandDesignIcon')
                if kind:
                    button.setIcon(self._action_icon(kind))

    def create_clips_tab(self):
        scroll, layout = self._scroll_page()
        self.clips_intro = QLabel()
        self.clips_intro.setWordWrap(True)
        layout.addWidget(self.clips_intro)
        self.clips_buffer_group = CommandCard()
        buffer_layout = QVBoxLayout(self.clips_buffer_group)
        self.clips_status = QLabel()
        buffer_layout.addWidget(self.clips_status)
        row = QHBoxLayout()
        self.clips_buttons = {}
        for key, style in (("start", "commandPrimaryButton"), ("stop", "commandActionButton")):
            button = self._button("", style, True)
            self.clips_buttons[key] = button
            row.addWidget(button)
        buffer_layout.addLayout(row)
        layout.addWidget(self.clips_buffer_group)
        self.clips_capture_group = CommandCard()
        capture_layout = QVBoxLayout(self.clips_capture_group)
        self.clips_delay_label = QLabel()
        capture_layout.addWidget(self.clips_delay_label)
        self.clips_buttons["capture"] = self._button("", "commandPrimaryButton", True)
        capture_layout.addWidget(self.clips_buttons["capture"])
        self.clips_hotkey_label = QLabel()
        self.clips_hotkey_label.setWordWrap(True)
        self._hotkey_status = "disabled"
        capture_layout.addWidget(self.clips_hotkey_label)
        layout.addWidget(self.clips_capture_group)
        self.audio_group = CommandCard()
        audio_layout = QVBoxLayout(self.audio_group)
        self.audio_toggle = ToggleSwitch()
        self.audio_configure = self._button("", "commandActionButton", True)
        self.audio_status = QLabel()
        self.audio_status.setWordWrap(True)
        for widget in (self.audio_toggle, self.audio_configure, self.audio_status):
            audio_layout.addWidget(widget)
        layout.addWidget(self.audio_group)
        self.clips_last_group = CommandCard()
        last_layout = QVBoxLayout(self.clips_last_group)
        self.clips_filename = QLabel()
        self.clips_filename.setTextFormat(Qt.TextFormat.PlainText)
        self.clips_filename.setWordWrap(True)
        last_layout.addWidget(self.clips_filename)
        row = QHBoxLayout()
        for key in ("play", "open"):
            self.clips_buttons[key] = self._button("", "commandActionButton", True)
            row.addWidget(self.clips_buttons[key])
        last_layout.addLayout(row)
        layout.addWidget(self.clips_last_group)
        self.clips_message = QLabel()
        self.clips_message.setTextFormat(Qt.TextFormat.PlainText)
        self.clips_message.setWordWrap(True)
        layout.addWidget(self.clips_message)
        layout.addStretch()
        return scroll

    def bind_audio(self, controller):
        self.audio_controller = controller
        self.audio_toggle.toggled.connect(self.toggle_audio)
        self.audio_configure.clicked.connect(self.configure_audio)
        controller.changed.connect(self.refresh_audio)
        self.refresh_audio()

    def toggle_audio(self, enabled):
        if enabled and not self.audio_controller.settings()[0]:
            self.configure_audio()
            enabled = bool(self.audio_controller.settings()[0])
        self.audio_controller.set_enabled(enabled)
        self.refresh_audio()

    def configure_audio(self):
        if not self.audio_controller.config.get("clips", "enabled"):
            return
        dialog = AudioCalibration(self.audio_controller, self)
        dialog.exec()
        self.refresh_audio()

    def refresh_audio(self):
        if not hasattr(self, "audio_controller"):
            return
        c = self.audio_controller
        self.audio_group.setTitle(tr("audio.title"))
        self.audio_toggle.setText(tr("audio.enable"))
        self.audio_toggle.blockSignals(True)
        self.audio_toggle.setChecked(c.enabled())
        self.audio_toggle.blockSignals(False)
        self.audio_configure.setText(tr("audio.configure"))
        self.audio_status.setText(tr("audio.status." + ("testing" if c.testing else c.status)))

    def bind_clips(self, manager):
        self.clips_manager = manager
        for key, action in (("start", manager.start), ("stop", manager.stop),
                            ("capture", manager.trigger), ("open", self.open_last_clip),
                            ("play", self.play_last_clip)):
            self.clips_buttons[key].clicked.connect(action)
        manager.state_changed.connect(self.set_clips_state)
        manager.saved.connect(self.on_clip_saved)
        manager.error.connect(self.on_clip_error)
        self.refresh_clips()

    def refresh_clips(self):
        if self.clips_manager is None:
            return
        enabled = bool(self.clips_manager.config.get("clips", "enabled"))
        index = self.tabs.indexOf(self.clips_tab)
        if not enabled and self.tabs.currentIndex() == index:
            self.tabs.setCurrentIndex(0)
        self.tabs.setTabVisible(index, enabled)
        self.set_clips_state(self._clips_state)

    def set_hotkey_status(self, status):
        self._hotkey_status = status
        self.set_clips_state(self._clips_state)

    def set_clips_state(self, state):
        self._clips_state = state
        self.tabs.setTabText(self.tabs.indexOf(self.clips_tab), tr("clips.tab"))
        self.clips_intro.setText(tr("clips.intro"))
        self.refresh_audio()
        self.clips_buffer_group.setTitle(tr("clips.buffer_group"))
        self.clips_capture_group.setTitle(tr("clips.capture_group"))
        self.clips_last_group.setTitle(tr("clips.last_group"))
        self._update_clips_status()
        delay = self.clips_manager.config.get("clips", "post_trigger_delay", 5) if self.clips_manager else 5
        self.clips_delay_label.setText(tr("clips.delay_display", seconds=delay))
        if self._hotkey_status == "active" and self.clips_manager:
            self.clips_hotkey_label.setText(tr("clips.hotkey_display", shortcut=hotkey_text(self.clips_manager.config.get("clips", "hotkey"))))
        else:
            self.clips_hotkey_label.setText(tr("clips.hotkey_status." + self._hotkey_status))
        for key, button in self.clips_buttons.items():
            button.setText(tr("clips." + key))
        enabled = bool(self.clips_manager and self.clips_manager.config.get("clips", "enabled"))
        self.clips_buttons["start"].setEnabled(enabled and state == "stopped")
        self.clips_buttons["stop"].setEnabled(enabled and state == "active")
        self.clips_buttons["capture"].setEnabled(enabled and state == "active")
        exists = bool(self._clips_last and Path(self._clips_last).is_file())
        self.clips_buttons["play"].setEnabled(exists)
        self.clips_buttons["open"].setEnabled(exists)
        self.clips_filename.setText(Path(self._clips_last).name if self._clips_last else tr("clips.no_clip"))
        self.clips_message.setText(tr(self._clips_notice[0], detail=self._clips_notice[1]) if self._clips_notice else "")

    def on_clip_saved(self, path):
        self._clips_last = path
        self._clips_notice = ("clips.saved", Path(path).name) if self.clips_manager.config.get("clips", "show_notifications") else None
        self.set_clips_state(self._clips_state)

    def on_clip_error(self, message):
        self._clips_notice = ("clips.external", "") if message == "Tampon démarré hors MichiLive : arrêt refusé." else ("clips.error", message)
        self.set_clips_state(self._clips_state)

    def _open_clip_target(self, folder=False):
        if not self._clips_last or not Path(self._clips_last).is_file():
            self.on_clip_error(tr("clips.missing"))
            return
        path = Path(self._clips_last)
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent if folder else path))):
            self.on_clip_error(tr("clips.open_failed"))

    def open_last_clip(self):
        self._open_clip_target(folder=True)

    def play_last_clip(self):
        self._open_clip_target()

    def retranslate_ui(self):
        """Translate visible UI controls without touching command data or connections."""
        from PySide6.QtWidgets import QAbstractButton, QLabel, QGroupBox, QLineEdit, QComboBox
        for widget in self.findChildren(QWidget):
            if not isValid(widget):
                continue
            if isinstance(widget, (QLabel, QAbstractButton, QGroupBox)):
                old = widget.text() if hasattr(widget, 'text') else widget.title()
                key = COMMAND_UI_LOOKUP.get(old)
                if key:
                    if isinstance(widget, QGroupBox):
                        widget.setTitle(tr(key))
                    else:
                        widget.setText(tr(key))
            if isinstance(widget, QLineEdit):
                old = widget.placeholderText()
                key = COMMAND_UI_LOOKUP.get(old)
                if key:
                    widget.setPlaceholderText(tr(key))
            if isinstance(widget, QComboBox):
                for i in range(widget.count()):
                    key = COMMAND_UI_LOOKUP.get(widget.itemText(i))
                    if key:
                        widget.setItemText(i, tr(key))
        for i in range(self.tabs.count()):
            key = COMMAND_UI_LOOKUP.get(self.tabs.tabText(i))
            if key:
                self.tabs.setTabText(i, tr(key))
        self.retranslate_event_reactions()
        # Fixed translation keys: avoid relying on the previous visible text.
        if hasattr(self, 'rewards_description_label'):
            self.rewards_description_label.setText(tr('commands.076'))
        if hasattr(self, 'reward_enabled'):
            self.reward_enabled.setText(tr('commands.081'))
        self.refresh_obs_controls()
        self.refresh_commands()
        self._update_automation_status()
        self.set_clips_state(self._clips_state)

    def create_event_reactions_tab(self):
        scroll, layout = self._scroll_page()
        self.event_reactions_intro = QLabel(tr('event_reactions.intro'))
        self.event_reactions_intro.setWordWrap(True)
        layout.addWidget(self.event_reactions_intro)
        self.event_reaction_fields = {}
        self.event_reaction_service = None
        for kind, variables in VARIABLES.items():
            card = CommandCard(tr('event_reactions.' + kind))
            body = QVBoxLayout(card)
            toggle = ToggleSwitch(tr('event_reactions.enabled'))
            message = QLineEdit()
            message.setPlaceholderText(tr('event_reactions.message'))
            hint = QLabel(tr('event_reactions.variables') + ' ' + ', '.join('{' + v + '}' for v in variables))
            hint.setWordWrap(True)
            body.addWidget(toggle)
            body.addWidget(message)
            body.addWidget(hint)
            card.finish()
            layout.addWidget(card)
            self.event_reaction_fields[kind] = (card, toggle, message, hint)
        self.event_reaction_save = self._button(tr('common.save'), enabled=True)
        self.event_reaction_save.setEnabled(False)
        self.event_reaction_save.clicked.connect(self.save_event_reactions)
        layout.addWidget(self.event_reaction_save)
        layout.addStretch(1)
        return scroll

    def bind_event_reactions(self, service):
        self.event_reaction_service = service
        for kind, (_, toggle, message, _) in self.event_reaction_fields.items():
            rule = service.event_reactions.rules[kind]
            toggle.setChecked(rule['enabled'])
            message.setText(rule['message'])
        self.event_reaction_save.setEnabled(True)

    def save_event_reactions(self):
        if self.event_reaction_service is None:
            return
        rules = {}
        for kind, (_, toggle, message, _) in self.event_reaction_fields.items():
            text = message.text().strip()
            enabled = toggle.isChecked()
            if enabled and (not text or len(text.encode('utf-8')) > 500 or
                            any(v not in VARIABLES[kind] for v in TOKEN.findall(text))):
                QMessageBox.warning(self, tr('event_reactions.tab'),
                                    tr('event_reactions.invalid') + ' ' + tr('event_reactions.' + kind))
                return
            rules[kind] = {'enabled': enabled, 'message': text}
        try:
            self.event_reaction_service.set_event_reactions(rules)
        except (OSError, ValueError):
            QMessageBox.warning(self, tr('event_reactions.tab'), tr('event_reactions.error'))
            return
        QMessageBox.information(self, tr('event_reactions.tab'), tr('event_reactions.saved'))

    def retranslate_event_reactions(self):
        self.tabs.setTabText(self.tabs.indexOf(self.event_reactions_tab), tr('event_reactions.tab'))
        self.event_reactions_intro.setText(tr('event_reactions.intro'))
        self.event_reaction_save.setText(tr('common.save'))
        for kind, (card, toggle, message, hint) in self.event_reaction_fields.items():
            card.setTitle(tr('event_reactions.' + kind))
            toggle.setText(tr('event_reactions.enabled'))
            message.setPlaceholderText(tr('event_reactions.message'))
            hint.setText(tr('event_reactions.variables') + ' ' + ', '.join('{' + v + '}' for v in VARIABLES[kind]))

    def _on_commands_tab_changed(self, index):
        if index == 2 and not self.rewards_loaded and self.rewards_refresh_button.isEnabled():
            self.request_rewards_refresh()

    def load_reward_reactions(self):
        try:
            data = json.loads(self.reward_reactions_path.read_text(encoding='utf-8'))
            if isinstance(data, dict):
                return {str(k): {'enabled': v.get('enabled') is True,
                                 'message': str(v.get('message', ''))}
                        for k, v in data.items() if isinstance(v, dict)}
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as exc:
            show_warning(self, tr('commands.005'), f'Configuration illisible : {exc}')
        return {}

    def create_rewards_tab(self):
        scroll, layout = self._scroll_page()
        info = QLabel(tr('commands.076'))
        self.rewards_description_label = info
        info.setWordWrap(True)
        layout.addWidget(info)
        row = QHBoxLayout()
        self.rewards_status = QLabel(tr('commands.077'))
        self.rewards_status.setWordWrap(True)
        row.addWidget(self.rewards_status, 1)
        self.rewards_refresh_button = self._button(tr('commands.078'), 'commandPrimaryButton', True)
        self.rewards_refresh_button.clicked.connect(self.request_rewards_refresh)
        row.addWidget(self.rewards_refresh_button)
        layout.addLayout(row)
        group = CommandCard(tr('commands.079'))
        form = QFormLayout(group)
        self.reward_selector = QComboBox()
        self.reward_selector.currentIndexChanged.connect(self.show_reward_settings)
        form.addRow(tr('commands.080'), self.reward_selector)
        self.reward_enabled = ToggleSwitch(tr('commands.081'))
        form.addRow(self.reward_enabled)
        self.reward_message = QTextEdit()
        self.reward_message.setPlaceholderText('Merci {user} pour {reward} ({cost} points) !')
        self.reward_message.setMaximumHeight(100)
        form.addRow(tr('commands.082'), self.reward_message)
        note = QLabel(tr('commands.083'))
        note.setWordWrap(True)
        form.addRow(note)
        self.reward_save_button = self._button(tr('commands.084'), 'commandPrimaryButton', True)
        self.reward_save_button.clicked.connect(self.save_reward_reaction)
        form.addRow(self.reward_save_button)
        layout.addWidget(group)
        layout.addStretch()
        self.show_reward_settings()
        return scroll

    def request_rewards_refresh(self):
        self.rewards_refresh_button.setEnabled(False)
        self.rewards_status.setText(tr('commands.085'))
        self.rewards_refresh_requested.emit()

    def set_rewards(self, rewards):
        selected = self.reward_selector.currentData()
        self.available_rewards = list(rewards)
        self.rewards_loaded = True
        self.reward_selector.blockSignals(True)
        self.reward_selector.clear()
        for reward in sorted(rewards, key=lambda r: r.get('title', '').casefold()):
            state = '' if reward.get('enabled') else ' · désactivée sur Twitch'
            self.reward_selector.addItem(f"{reward['title']} · {reward['cost']} points{state}", reward['id'])
        if selected:
            index = self.reward_selector.findData(selected)
            if index >= 0:
                self.reward_selector.setCurrentIndex(index)
        self.reward_selector.blockSignals(False)
        self.rewards_refresh_button.setEnabled(True)
        self.rewards_status.setText(f'{len(rewards)} récompense(s) récupérée(s).')
        self.show_reward_settings()

    def set_rewards_error(self, error):
        self.rewards_refresh_button.setEnabled(True)
        self.rewards_status.setText(error)

    def show_reward_settings(self, *_):
        reward_id = self.reward_selector.currentData()
        rule = self.reward_reactions.get(reward_id, {})
        self.reward_enabled.setChecked(rule.get('enabled') is True)
        self.reward_message.setPlainText(rule.get('message', ''))
        active = bool(reward_id)
        self.reward_enabled.setEnabled(active)
        self.reward_message.setEnabled(active)
        self.reward_save_button.setEnabled(active)

    def save_reward_reaction(self):
        reward_id = self.reward_selector.currentData()
        if not reward_id:
            return
        message = self.reward_message.toPlainText().strip()
        if self.reward_enabled.isChecked() and not message:
            show_warning(self, tr('commands.005'), 'Saisis un message pour activer la réaction.')
            return
        if len(message.encode('utf-8')) > 500:
            show_warning(self, tr('commands.005'), 'Message trop long (500 octets UTF-8 maximum).')
            return
        updated = dict(self.reward_reactions)
        updated[reward_id] = {'enabled': self.reward_enabled.isChecked(), 'message': message}
        try:
            self.reward_reactions_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.reward_reactions_path.with_suffix('.tmp')
            tmp.write_text(json.dumps(updated, ensure_ascii=False, indent=2), encoding='utf-8')
            os.replace(tmp, self.reward_reactions_path)
        except OSError as exc:
            show_warning(self, tr('commands.005'), f'Sauvegarde impossible : {exc}')
            return
        self.reward_reactions = updated
        self.reward_reactions_changed.emit(updated.copy())
        self.rewards_status.setText(tr('commands.086'))

    @staticmethod
    def _scroll_page():
        scroll = QScrollArea()
        scroll.setObjectName("commandsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)
        scroll.setWidget(content)
        return scroll, layout

    @staticmethod
    def _button(label, style_name="commandActionButton", enabled=False):
        button = QPushButton(label)
        button.setObjectName(style_name)
        button.setMinimumHeight(42)
        button.setCursor(Qt.PointingHandCursor)
        button.setEnabled(enabled)
        if not enabled:
            button.setToolTip("Exécution disponible lors d'une prochaine étape")
        return button

    def create_execution_tab(self):
        scroll, layout = self._scroll_page()
        self.execution_scroll = scroll
        scroll.viewport().installEventFilter(self)
        info = QLabel(tr('commands.007'))
        info.setWordWrap(True)
        layout.addWidget(info)

        # Carte principale, toujours pleine largeur au-dessus des colonnes.
        self.stream_group = CommandCard(tr('commands.008'))
        stream_layout = QVBoxLayout(self.stream_group)
        stream_description = QLabel(tr('commands.009'))
        stream_description.setWordWrap(True)
        stream_layout.addWidget(stream_description)
        self.stream_edit_button = self._button(tr('commands.010'), 'commandPrimaryButton', True)
        self.stream_edit_button.clicked.connect(self.stream_edit_requested.emit)
        stream_layout.addWidget(self.stream_edit_button)
        layout.addWidget(self.stream_group)

        self.execution_grid = QGridLayout()
        self.execution_grid.setSpacing(12)
        layout.addLayout(self.execution_grid)

        self.obs_group = CommandCard(tr('commands.011'))
        scenes_layout = QVBoxLayout(self.obs_group)
        self.obs_active_label = QLabel(tr('commands.012'))
        scenes_layout.addWidget(self.obs_active_label)
        self.obs_favorite_grid = QGridLayout()
        self.obs_favorite_grid.setSpacing(6)
        scenes_layout.addLayout(self.obs_favorite_grid)
        row = QHBoxLayout()
        self.obs_scene_combo = QComboBox()
        self.obs_scene_combo.setMinimumWidth(0)
        row.addWidget(self.obs_scene_combo, 1)
        self.obs_scene_activate = self._button(tr('commands.013'), 'commandPrimaryButton', False)
        self.obs_scene_activate.clicked.connect(lambda: self.obs_scene_requested.emit(self.obs_scene_combo.currentText()))
        row.addWidget(self.obs_scene_activate)
        scenes_layout.addLayout(row)
        self.obs_manage_favorites = self._button(tr('commands.014'), 'commandActionButton', True)
        self.obs_manage_favorites.clicked.connect(self.manage_obs_favorites)
        scenes_layout.addWidget(self.obs_manage_favorites)

        self.twitch_group = CommandCard(tr('commands.015'))
        actions_layout = QVBoxLayout(self.twitch_group)
        shoutout_row = QHBoxLayout()
        self.shoutout_username = QLineEdit()
        self.shoutout_username.setPlaceholderText(tr('commands.016'))
        self.shoutout_username.setMaxLength(25)
        shoutout_row.addWidget(self.shoutout_username, 1)
        self.shoutout_button = self._button('Shoutout', 'commandPrimaryButton', True)
        self.shoutout_button.clicked.connect(self.request_shoutout)
        self.shoutout_username.returnPressed.connect(self.request_shoutout)
        shoutout_row.addWidget(self.shoutout_button)
        actions_layout.addLayout(shoutout_row)
        self.poll_button = self._button(tr('commands.017'), 'commandPrimaryButton', True)
        self.poll_button.clicked.connect(self.request_poll)
        actions_layout.addWidget(self.poll_button)
        self.custom_group = CommandCard(tr('commands.018'))
        self.execution_commands_layout = QVBoxLayout(self.custom_group)
        self._update_execution_columns(1000)
        layout.addStretch()
        return scroll

    def request_poll(self):
        dialog = PollDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            question, choices, duration = dialog.result_data()
            self.poll_requested.emit(question, choices, duration)

    def request_shoutout(self):
        username = self.shoutout_username.text().strip().lstrip('@')
        if not re.fullmatch(r'[A-Za-z0-9_]{4,25}', username):
            show_warning(self, 'Shoutout', tr('commands.116'))
            return
        self.shoutout_requested.emit(username)

    def eventFilter(self, obj, event):
        if hasattr(self, 'execution_scroll') and obj is self.execution_scroll.viewport():
            if event.type() == QEvent.Type.Resize:
                self._update_execution_columns(event.size().width())
        return super().eventFilter(obj, event)

    def _update_execution_columns(self, width):
        narrow = width < 680
        if getattr(self, '_execution_narrow', None) == narrow:
            return
        self._execution_narrow = narrow
        for widget in (self.obs_group, self.custom_group, self.twitch_group):
            self.execution_grid.removeWidget(widget)
        if narrow:
            self.execution_grid.addWidget(self.custom_group, 0, 0)
            self.execution_grid.addWidget(self.obs_group, 1, 0)
            self.execution_grid.addWidget(self.twitch_group, 2, 0)
            self.execution_grid.setColumnStretch(0, 1)
            self.execution_grid.setColumnStretch(1, 0)
        else:
            self.execution_grid.addWidget(self.obs_group, 0, 0, 2, 1)
            self.execution_grid.addWidget(self.custom_group, 0, 1)
            self.execution_grid.addWidget(self.twitch_group, 1, 1)
            self.execution_grid.setColumnStretch(0, 1)
            self.execution_grid.setColumnStretch(1, 1)
        self.execution_grid.setAlignment(Qt.AlignmentFlag.AlignTop)

    def create_configuration_tab(self):
        scroll, layout = self._scroll_page()
        info = QLabel(tr('commands.019'))
        info.setWordWrap(True)
        layout.addWidget(info)
        commands = CommandCard(tr('commands.001'))
        commands_layout = QVBoxLayout(commands)
        self.command_rows = QVBoxLayout()
        commands_layout.addLayout(self.command_rows)
        add_button = self._button(tr('commands.020'), "commandPrimaryButton", True)
        add_button.clicked.connect(self.add_command)
        commands_layout.addWidget(add_button)
        layout.addWidget(commands)

        raids = CommandCard(tr('commands.021'))
        raids_layout = QVBoxLayout(raids)
        self.auto_shoutout = ToggleSwitch(tr('commands.022'))
        self.auto_shoutout.setChecked(self.raid_settings["enabled"])
        raids_layout.addWidget(self.auto_shoutout)
        minimum_row = QHBoxLayout()
        minimum_row.addWidget(QLabel(tr('commands.023')))
        self.raid_minimum = QComboBox()
        for value in (1, 5, 10, 20):
            self.raid_minimum.addItem(str(value), value)
        index = self.raid_minimum.findData(self.raid_settings["minimum"])
        self.raid_minimum.setCurrentIndex(max(0, index))
        minimum_row.addWidget(self.raid_minimum)
        minimum_row.addStretch()
        raids_layout.addLayout(minimum_row)
        self.raid_welcome_message = ToggleSwitch(tr('commands.024'))
        self.raid_welcome_message.setChecked(self.raid_settings["welcome_enabled"])
        raids_layout.addWidget(self.raid_welcome_message)
        self.raid_welcome_text = QLineEdit(self.raid_settings["welcome_text"])
        self.raid_welcome_text.setPlaceholderText("Merci @{user} pour le raid de {viewers} viewers !")
        self.raid_welcome_text.setToolTip(tr('commands.025'))
        raids_layout.addWidget(self.raid_welcome_text)
        self.update_raid_controls()
        self.auto_shoutout.toggled.connect(self.update_raid_controls)
        self.raid_welcome_message.toggled.connect(self.update_raid_controls)
        self.auto_shoutout.toggled.connect(self.save_raid_settings)
        self.raid_minimum.currentIndexChanged.connect(self.save_raid_settings)
        self.raid_welcome_message.toggled.connect(self.save_raid_settings)
        self.raid_welcome_text.editingFinished.connect(self.save_raid_settings)
        layout.addWidget(raids)
        note = QLabel(tr('commands.026'))
        note.setObjectName("pageSubtitle")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()
        return scroll

    @staticmethod
    def _clear_layout(layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                CommandsPage._clear_layout(item.layout())

    def refresh_commands(self):
        self._clear_layout(self.command_rows)
        self._clear_layout(self.execution_commands_layout)
        if not self.commands:
            self.command_rows.addWidget(QLabel(tr('commands.092')))
        shown = 0
        action_names = {"message": tr('commands.087'), "obs_scene": tr('commands.088'), "poll": tr('commands.089')}
        for command in self.commands:
            row = QHBoxLayout()
            name = QLabel(command.get("trigger", "?"))
            name.setMinimumWidth(110)
            row.addWidget(name)
            detail = QLabel(action_names.get(command.get("action"), "Action") +
                            (tr('commands.096') if not command.get("enabled", True) else ""))
            detail.setObjectName("pageSubtitle")
            row.addWidget(detail, 1)
            edit = self._button(tr('commands.090'), "commandActionButton", True)
            edit.setProperty("commandDesignIcon", "edit")
            edit.setIcon(self._action_icon("edit"))
            edit.setIconSize(QSize(16, 16))
            edit.clicked.connect(lambda checked=False, cid=command["id"]: self.edit_command(cid))
            row.addWidget(edit)
            delete = self._button(tr('commands.091'), "commandActionButton", True)
            delete.setProperty("commandDesignIcon", "trash")
            delete.setIcon(self._action_icon("trash"))
            delete.setIconSize(QSize(16, 16))
            delete.clicked.connect(lambda checked=False, cid=command["id"]: self.delete_command(cid))
            row.addWidget(delete)
            self.command_rows.addLayout(row)
            if command.get("show_execution") and command.get("enabled", True):
                button = self._button(command.get("trigger", "?"), "commandActionButton", command.get("action") == "message")
                if command.get("action") == "message":
                    button.clicked.connect(lambda checked=False, cid=command["id"]: self.local_command_requested.emit(cid))
                self.execution_commands_layout.addWidget(button)
                shown += 1
        if not shown:
            self.execution_commands_layout.addWidget(QLabel(tr('commands.093')))

    def add_command(self):
        dialog = CommandDialog(self, existing_triggers=[x.get("trigger", "") for x in self.commands], obs_scenes=self.obs_scenes)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            new = dialog.result_data()
            self.commands.append(new)
            if not self.save_commands():
                self.commands.pop()
            self.refresh_commands()

    def edit_command(self, command_id):
        index = next((i for i, x in enumerate(self.commands) if x.get("id") == command_id), None)
        if index is None:
            return
        old = self.commands[index]
        dialog = CommandDialog(self, old, [x.get("trigger", "") for x in self.commands], obs_scenes=self.obs_scenes)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.commands[index] = dialog.result_data()
            if not self.save_commands():
                self.commands[index] = old
            self.refresh_commands()

    def delete_command(self, command_id):
        index = next((i for i, x in enumerate(self.commands) if x.get("id") == command_id), None)
        if index is None:
            return
        command = self.commands[index]
        answer = QMessageBox.question(self, "Supprimer la commande",
                                      f"Supprimer {command.get('trigger', '')} ?",
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes:
            self.commands.pop(index)
            if not self.save_commands():
                self.commands.insert(index, command)
            self.refresh_commands()

COMMAND_UI_LOOKUP = {'Commandes': 'commands.001', 'Commands': 'commands.001', 'Déclenche tes actions et configure les commandes de MichiLive.': 'commands.002', 'Trigger actions and configure MichiLive commands.': 'commands.002', 'Exécution': 'commands.003', 'Execution': 'commands.003', 'Configuration': 'commands.004', 'Récompenses': 'commands.005', 'Rewards': 'commands.005', 'Automatisations': 'commands.006', 'Automations': 'commands.006', 'Déclenche ici les actions que tu souhaites garder à portée de clic.': 'commands.007', 'Trigger the actions you want at your fingertips.': 'commands.007', 'Informations du stream': 'commands.008', 'Stream information': 'commands.008', 'Modifie le titre et la catégorie de ton live Twitch.': 'commands.009', 'Edit your Twitch stream title and category.': 'commands.009', 'Modifier le stream': 'commands.010', 'Edit stream': 'commands.010', 'Scènes OBS': 'commands.011', 'OBS scenes': 'commands.011', 'Scène active : Aucune': 'commands.012', 'Active scene: None': 'commands.012', 'Activer': 'commands.013', 'Activate': 'commands.013', '☆ Gérer les favoris': 'commands.014', '☆ Manage favorites': 'commands.014', 'Actions Twitch': 'commands.015', 'Twitch actions': 'commands.015', 'Pseudo Twitch à mettre en avant': 'commands.016', 'Twitch username to shout out': 'commands.016', 'Lancer un sondage': 'commands.017', 'Start poll': 'commands.017', 'Commandes personnalisées': 'commands.018', 'Custom commands': 'commands.018', 'Crée des commandes personnalisées et choisis qui peut les utiliser.': 'commands.019', 'Create custom commands and choose who can use them.': 'commands.019', '+ Ajouter une commande': 'commands.020', '+ Add command': 'commands.020', 'Shoutout automatique après un raid': 'commands.021', 'Automatic shoutout after a raid': 'commands.021', "Activer le shoutout automatique à la réception d'un raid": 'commands.022', 'Enable automatic shoutout when a raid arrives': 'commands.022', 'Spectateurs minimum :': 'commands.023', 'Minimum viewers:': 'commands.023', 'Envoyer aussi un message de bienvenue dans le chat': 'commands.024', 'Also send a welcome message in chat': 'commands.024', 'Variables : {user} et {viewers}': 'commands.025', 'Variables: {user} and {viewers}': 'commands.025', 'Les réglages de raid sont enregistrés localement. Les actions de raid utilisent la connexion Twitch active.': 'commands.026', 'Raid settings are stored locally. Raid actions use the active Twitch connection.': 'commands.026', 'Envoyer un message': 'commands.027', 'Send a message': 'commands.027', 'Changer une scène OBS': 'commands.028', 'Switch OBS scene': 'commands.028', 'Commande :': 'commands.029', 'Command:': 'commands.029', 'Action :': 'commands.030', 'Action:': 'commands.030', 'Texte :': 'commands.031', 'Text:': 'commands.031', 'Scène OBS :': 'commands.032', 'OBS scene:': 'commands.032', 'Question :': 'commands.033', 'Question:': 'commands.033', 'Réponses :': 'commands.034', 'Answers:': 'commands.034', 'Durée :': 'commands.035', 'Duration:': 'commands.035', 'Autorisation :': 'commands.036', 'Permission:': 'commands.036', 'Cooldown :': 'commands.037', 'Cooldown:': 'commands.037', 'Tout le monde': 'commands.038', 'Everyone': 'commands.038', 'Modérateurs et propriétaire': 'commands.039', 'Moderators and broadcaster': 'commands.039', 'Propriétaire uniquement': 'commands.040', 'Broadcaster only': 'commands.040', 'Afficher un bouton dans Exécution': 'commands.041', 'Show button in Execution': 'commands.041', 'Commande activée': 'commands.042', 'Command enabled': 'commands.042', 'Modifier une commande': 'commands.043', 'Edit command': 'commands.043', 'Ajouter une commande': 'commands.044', 'Add command': 'commands.044', 'Message envoyé dans le chat…': 'commands.045', 'Message sent in chat…': 'commands.045', 'Sélectionne une scène OBS ou saisis son nom si OBS est fermé': 'commands.046', 'Select an OBS scene or enter its name if OBS is closed': 'commands.046', 'Une réponse par ligne': 'commands.047', 'One answer per line': 'commands.047', ' secondes': 'commands.048', ' seconds': 'commands.048', 'Quelle activité pour ce soir ?': 'commands.049', 'What are we doing tonight?': 'commands.049', 'Gérer les favoris OBS': 'commands.050', 'Manage OBS favorites': 'commands.050', 'Les favoris absents d’OBS sont conservés et resteront désactivés.': 'commands.051', 'Favorites missing from OBS are kept and remain disabled.': 'commands.051', 'Aucune scène disponible. Connecte OBS.': 'commands.052', 'No scenes available. Connect OBS.': 'commands.052', 'Enregistrer': 'commands.053', 'Save': 'commands.053', 'Annuler': 'commands.054', 'Cancel': 'commands.054', ' (indisponible)': 'commands.055', ' (unavailable)': 'commands.055', 'Cliquer pour activer · Glisser sur un autre favori pour déplacer': 'commands.056', 'Click to activate · Drag onto another favorite to reorder': 'commands.056', 'Lancer un sondage Twitch': 'commands.057', 'Start a Twitch poll': 'commands.057', 'Quel jeu pour la prochaine session ?': 'commands.058', 'Which game for the next session?': 'commands.058', 'Une réponse par ligne (2 à 5 réponses)': 'commands.059', 'One answer per line (2 to 5 answers)': 'commands.059', 'Question : 60 caractères max. · Réponses : 25 caractères max. chacune.': 'commands.060', 'Question: max 60 characters · Answers: max 25 characters each.': 'commands.060', 'Lancer': 'commands.061', 'Start': 'commands.061', 'Automatise les sources audio OBS lors des changements de scène. Les réglages sont locaux et restent désactivés par défaut.': 'commands.062', 'Automate OBS audio sources when changing scenes. Settings are local and disabled by default.': 'commands.062', 'Activer les automatisations audio OBS': 'commands.063', 'Enable OBS audio automations': 'commands.063', 'OBS déconnecté — règles conservées': 'commands.064', 'OBS disconnected — rules preserved': 'commands.064', 'OBS connecté': 'commands.065', 'OBS connected': 'commands.065', 'Règles par scène': 'commands.066', 'Rules per scene': 'commands.066', 'Scène :': 'commands.067', 'Scene:': 'commands.067', 'Ignorer conserve l’état actuel. Les sources absentes sont conservées dans les réglages.': 'commands.068', 'Ignore keeps the current state. Missing sources remain in settings.': 'commands.068', 'Actualiser les sources OBS': 'commands.069', 'Refresh OBS sources': 'commands.069', 'Connecte OBS pour récupérer les scènes.': 'commands.070', 'Connect OBS to retrieve scenes.': 'commands.070', 'Aucune source audio détectée. Clique sur Actualiser.': 'commands.071', 'No audio sources detected. Click Refresh.': 'commands.071', 'Ignorer': 'commands.072', 'Ignore': 'commands.072', 'Actif': 'commands.073', 'On': 'commands.073', 'Muet': 'commands.074', 'Muted': 'commands.074', ' (absente)': 'commands.075', ' (missing)': 'commands.075', 'Associe un message de Maya à une récompense Twitch. Les raccourcis VTube Studio seront configurés séparément.': 'commands.076', 'Associate a Maya message with a Twitch reward. VTube Studio shortcuts will be configured separately.': 'commands.076', 'Ouvre cet onglet pour synchroniser les récompenses Twitch.': 'commands.077', 'Open this tab to sync Twitch rewards.': 'commands.077', 'Actualiser': 'commands.078', 'Refresh': 'commands.078', 'Récompenses Twitch': 'commands.079', 'Twitch rewards': 'commands.079', 'Récompense :': 'commands.080', 'Reward:': 'commands.080', 'Envoyer une réaction de Maya': 'commands.081', 'Send a Maya reaction': 'commands.081', 'Message :': 'commands.082', 'Message:': 'commands.082', 'Variables : {user}, {reward}, {cost}. Maximum 500 octets UTF-8 après remplacement.': 'commands.083', 'Variables: {user}, {reward}, {cost}. Maximum 500 UTF-8 bytes after substitution.': 'commands.083', 'Enregistrer la réaction': 'commands.084', 'Save reaction': 'commands.084', 'Synchronisation avec Twitch…': 'commands.085', 'Syncing with Twitch…': 'commands.085', 'Réaction enregistrée.': 'commands.086', 'Reaction saved.': 'commands.086', 'Message': 'commands.087', 'Scène OBS': 'commands.088', 'OBS scene': 'commands.088', 'Sondage': 'commands.089', 'Poll': 'commands.089', 'Modifier': 'commands.090', 'Edit': 'commands.090', 'Supprimer': 'commands.091', 'Delete': 'commands.091', 'Aucune commande personnalisée configurée pour le moment.': 'commands.092', 'No custom commands configured yet.': 'commands.092', 'Aucun raccourci configuré pour le moment.': 'commands.093', 'No shortcuts configured yet.': 'commands.093', 'Aucun favori. Clique sur Gérer les favoris.': 'commands.094', 'No favorites. Click Manage favorites.': 'commands.094', 'Aucune': 'commands.095', 'None': 'commands.095', ' · Désactivée': 'commands.096', ' · Disabled': 'commands.096', 'Scène active : ': 'commands.097', 'Active scene: ': 'commands.097', 'Scène active · Glisser pour déplacer': 'commands.098', 'Active scene · Drag to reorder': 'commands.098', 'Commande invalide': 'commands.099', 'Invalid command': 'commands.099', 'Utilise un déclencheur commençant par !, sans espace (ex. !discord).': 'commands.100', 'Use a trigger starting with !, without spaces (e.g. !discord).': 'commands.100', 'Doublon': 'commands.101', 'Duplicate': 'commands.101', 'Cette commande existe déjà.': 'commands.102', 'This command already exists.': 'commands.102', 'Texte manquant': 'commands.103', 'Missing text': 'commands.103', 'Renseigne le message à envoyer.': 'commands.104', 'Enter the message to send.': 'commands.104', 'Scène manquante': 'commands.105', 'Missing scene': 'commands.105', 'Renseigne le nom de la scène OBS.': 'commands.106', 'Enter the OBS scene name.': 'commands.106', 'Sondage incomplet': 'commands.107', 'Incomplete poll': 'commands.107', 'Renseigne une question et entre 2 et 5 réponses.': 'commands.108', 'Enter a question and 2 to 5 answers.': 'commands.111', 'Réponses invalides': 'commands.109', 'Invalid answers': 'commands.109', 'Chaque réponse doit faire au maximum 25 caractères et être unique.': 'commands.110', 'Each answer must be unique and at most 25 characters.': 'commands.110', 'Saisis une question et entre 2 et 5 réponses.': 'commands.111', 'Réponse trop longue': 'commands.112', 'Answer too long': 'commands.112', 'Chaque réponse doit faire au maximum 25 caractères.': 'commands.113', 'Each answer must be at most 25 characters.': 'commands.113', 'Réponses en double': 'commands.114', 'Duplicate answers': 'commands.114', 'Les réponses doivent être différentes.': 'commands.115', 'Answers must be different.': 'commands.115', 'Saisis un pseudo Twitch valide (4 à 25 caractères).': 'commands.116', 'Enter a valid Twitch username (4 to 25 characters).': 'commands.116'}
