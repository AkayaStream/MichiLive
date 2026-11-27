from PySide6.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QComboBox, QSpinBox, QProgressBar, QLabel, QPushButton, QDialogButtonBox)
from PySide6.QtCore import Qt
from i18n import tr
from themes.component_colors import component_qss
from ui.dialog_chrome import prepare_dialog, style_dialog_buttons


class AudioCalibration(QDialog):
    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle(tr('audio.configure'))
        self.setMinimumWidth(420)
        window_layout = QVBoxLayout(self)
        layout = QVBoxLayout()
        layout.setContentsMargins(*window_layout.getContentsMargins())
        layout.setSpacing(window_layout.spacing())
        window_layout.setContentsMargins(0, 0, 0, 0)
        window_layout.setSpacing(0)
        window_layout.addWidget(prepare_dialog(self))
        window_layout.addLayout(layout)
        form = QFormLayout()
        layout.addLayout(form)
        self.source = QComboBox()
        self.source.setEditable(True)
        self.source.addItem('')
        source, threshold, duration, cooldown = controller.settings()
        if source:
            self.source.addItem(source)
            self.source.setCurrentText(source)
        self.threshold = QSpinBox(); self.threshold.setRange(-100, 0); self.threshold.setSuffix(' dBFS'); self.threshold.setValue(threshold)
        self.duration = QSpinBox(); self.duration.setRange(50, 10000); self.duration.setSingleStep(50); self.duration.setSuffix(' ms'); self.duration.setValue(duration)
        self.cooldown = QSpinBox(); self.cooldown.setRange(1, 3600); self.cooldown.setSuffix(' s'); self.cooldown.setValue(cooldown)
        for key, widget in [('source',self.source),('threshold',self.threshold),('duration',self.duration),('cooldown',self.cooldown)]:
            form.addRow(tr('audio.'+key), widget)
        self.bar = QProgressBar(); self.bar.setRange(-100,0); self.bar.setValue(-100); self.bar.setFormat('%v dBFS')
        self.bar.setMinimumHeight(26)
        self.bar.setAlignment(Qt.AlignCenter)
        self.bar.setStyleSheet(component_qss("""
            QProgressBar {
                background-color: #17131F;
                border: 1px solid #514264;
                border-radius: 7px;
                color: #FFFFFF;
                font-weight: 600;
                text-align: center;
            }
            QProgressBar::chunk {
                border-radius: 6px;
                background-color: #69499B;
            }
        """))
        form.addRow(tr('audio.level'), self.bar)
        self.peak = -100.
        self.peak_label = QLabel('-100.0 dBFS'); form.addRow(tr('audio.peak'),self.peak_label)
        reset = QPushButton(tr('audio.reset'))
        reset.setObjectName('commandActionButton')
        reset.setMinimumHeight(42)
        reset.clicked.connect(self.reset)
        layout.addWidget(reset)
        self.notice = QLabel(tr('audio.test_note')); self.notice.setWordWrap(True); layout.addWidget(self.notice)
        self.status = QLabel(); layout.addWidget(self.status)
        self.count = 0
        self.result_label = QLabel(); layout.addWidget(self.result_label)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText(tr('common.save'))
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr('common.cancel'))
        style_dialog_buttons(buttons)
        buttons.accepted.connect(self.save); buttons.rejected.connect(self.reject); layout.addWidget(buttons)
        self.source.currentTextChanged.connect(self.update_params)
        for w in (self.threshold,self.duration,self.cooldown): w.valueChanged.connect(self.update_params)
        controller.meter.connect(self.on_meter); controller.simulated.connect(self.on_simulated); controller.changed.connect(self.update_status)
        self.finished.connect(self.cleanup)
        self.update_params(); self.update_status()

    def params(self):
        return (self.source.currentText().strip(),self.threshold.value(),self.duration.value(),self.cooldown.value())

    def update_params(self, *_):
        self.reset(); self.count = 0; self.result_label.clear()
        self.controller.begin_test(self.params())

    def reset(self):
        self.peak = -100.; self.peak_label.setText('-100.0 dBFS')

    def on_meter(self, levels):
        current = self.source.currentText()
        self.source.blockSignals(True)
        for name in sorted(levels):
            if self.source.findText(name) < 0: self.source.addItem(name)
        self.source.setCurrentText(current)
        self.source.blockSignals(False)
        level = levels.get(current.strip(), -100.)
        self.bar.setValue(round(level)); self.peak = max(self.peak,level)
        self.peak_label.setText(f'{self.peak:.1f} dBFS')

    def on_simulated(self, level):
        self.count += 1
        self.result_label.setText(tr('audio.simulated', count=self.count, level=f'{level:.1f}'))

    def update_status(self):
        self.status.setText(tr('audio.status.'+self.controller.status))

    def save(self):
        for key, value in zip(('audio_source','audio_threshold','audio_duration','audio_cooldown'),self.params()):
            self.controller.config.set('clips',key,value)
        self.controller.config.save(); self.accept()

    def cleanup(self, *_):
        self.controller.meter.disconnect(self.on_meter)
        self.controller.simulated.disconnect(self.on_simulated)
        self.controller.changed.disconnect(self.update_status)
        self.controller.end_test()
