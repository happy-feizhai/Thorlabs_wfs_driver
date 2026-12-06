"""Editable controls for camera and analysis settings."""

from contextlib import ExitStack

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QPushButton, QScrollArea, QSpinBox,
    QTabWidget, QVBoxLayout, QWidget,
)


class SettingsPanel(QTabWidget):
    edit = Signal(object)
    action = Signal(str)

    def __init__(self):
        super().__init__()
        self.editors = {}

        camera = self._page('Camera')
        self.camera_form = camera
        self._combo(camera, 'mla', 'Microlens array')
        self._combo(camera, 'resolution', 'Camera image size')
        self._combo(camera, 'pixel_format', 'Pixel format', [('Mono8', 0), ('Mono16 (SDK-dependent)', 1)])
        self._check(camera, 'auto_exposure', 'Automatic exposure and gain')
        self._spin(camera, 'exposure', 'Exposure (ms)', 0.001, 1000, decimals=5)
        self._spin(camera, 'gain', 'Master gain', 1, 10, decimals=3)
        self._spin(camera, 'black_level', 'Black level offset', 0, 255)
        self._check(camera, 'noise_auto', 'Automatic noise cut')
        self._spin(camera, 'noise_cut', 'Noise cut level (0 = off)', 0, 256)
        self._combo(camera, 'trigger', 'Trigger', [
            ('Continuous', 0), ('Falling edge', 1), ('Rising edge', 2), ('Software', 3),
        ])
        self._spin(camera, 'trigger_delay', 'Trigger delay (µs)', 0, 10000000)
        self._combo(camera, 'averaging', 'Image averaging', [(x, x) for x in ('Off', 'Block', 'Rolling')])
        self._spin(camera, 'average_count', 'Number of frames', 1, 256)
        self._check(camera, 'retry_exposure', 'Retry on poor illumination')
        self._check(camera, 'highspeed', 'High-speed centroid mode')
        self._check(camera, 'adapt_centroids', 'Adapt high-speed centroid windows')
        self._spin(camera, 'subtract_offset', 'High-speed noise subtraction', 0, 255)
        self.camera_defaults = QPushButton('Restore camera defaults')
        self.camera_defaults.clicked.connect(lambda: self.action.emit('camera_defaults'))
        camera.addRow(self.camera_defaults)

        pupil = self._page('Pupil & AOI')
        self._check(pupil, 'circular', 'Circular pupil')
        self._check(pupil, 'beam_center', 'Use beam centroid')
        self._check(pupil, 'beam_width', 'Use beam width')
        self._rectangle(pupil, 'pupil', ('Centre X (mm)', 'Centre Y (mm)', 'Diameter X (mm)', 'Diameter Y (mm)'))
        self._check(pupil, 'limit_to_pupil', 'Limit wavefront calculation to pupil interior')
        self._check(pupil, 'full_aoi', 'Full-size area of interest')
        self._rectangle(pupil, 'aoi', ('AOI centre X (mm)', 'AOI centre Y (mm)', 'AOI width (mm)', 'AOI height (mm)'))
        self.pupil_readback = QLabel()
        pupil.addRow('Active pupil', self.pupil_readback)
        self._buttons(pupil, [
            ('Centre at origin', 'center_pupil'), ('Restore pupil defaults', 'pupil_defaults'),
        ])

        wavefront = self._page('Wavefront')
        self._combo(wavefront, 'reference', 'Reference plane', [('Internal', 0), ('User calibration', 1)])
        self._combo(wavefront, 'wavefront_type', 'Wavefront', [
            ('Measured', 0), ('Reconstructed', 1), ('Measured − reconstructed', 2),
        ])
        self._combo(wavefront, 'unit', 'Wavefront unit', [('Micrometres', 'µm'), ('Waves', 'waves')])
        self._spin(wavefront, 'wavelength', 'Wavelength (nm)', 300, 1100, decimals=2)
        self._check(wavefront, 'cancel_tilt', 'Cancel average wavefront tilt')
        self._buttons(wavefront, [
            ('Calibrate planar / arbitrary', 'planar'), ('Calibrate spherical', 'spherical'),
        ])
        self._buttons(wavefront, [
            ('Copy internal reference', 'factory'), ('Load user reference', 'load'),
            ('Save user reference', 'save'),
        ])

        zernike = self._page('Zernike')
        self._combo(zernike, 'zernike_order', 'Fit through radial order',
                    [('Auto', 0), *((str(n), n) for n in range(2, 11))])
        self._combo(zernike, 'fourier_order', 'Highest Fourier order', [(str(n), n) for n in (2, 4, 6)])
        modes = QListWidget()
        for n in range(1, 67):
            entry = QListWidgetItem(f'Z{n:02}')
            entry.setData(Qt.ItemDataRole.UserRole, n)
            entry.setCheckState(Qt.CheckState.Checked)
            modes.addItem(entry)
        modes.itemChanged.connect(lambda _: self._emit_modes())
        self.editors['modes'] = modes
        zernike.addRow('Reconstruction modes', modes)
        self._buttons(zernike, [
            ('Select all', 'select_modes'), ('Clear all', 'clear_modes'), ('Omit Z1–Z3', 'omit_modes'),
        ])

        other = self._page('Options')
        self._check(other, 'extra_data', 'Calculate image, spot and wavefront statistics')
        self._check(other, 'graphics', 'Update graphics during measurements')
        self._spin(other, 'line', 'Line view camera row', 0, 2047)
        self._buttons(other, [('Instrument information', 'info'), ('Run instrument self-test', 'self_test')])

    def _page(self, name):
        widget = QWidget()
        widget.setMaximumWidth(780)
        form = QFormLayout(widget)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        contents = QWidget()
        layout = QVBoxLayout(contents)
        layout.addWidget(widget, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addStretch()
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(contents)
        self.addTab(area, name)
        return form

    def _check(self, form, key, label):
        widget = QCheckBox(label)
        widget.toggled.connect(lambda value: self.edit.emit({key: value}))
        self.editors[key] = widget
        form.addRow(widget)

    def _combo(self, form, key, label, options=()):
        widget = QComboBox()
        for caption, value in options:
            widget.addItem(caption, value)
        widget.activated.connect(lambda _: self.edit.emit({key: widget.currentData()}))
        self.editors[key] = widget
        form.addRow(label, widget)

    def _spin(self, form, key, label, lower, upper, *, decimals=0, commit=None):
        widget = QDoubleSpinBox() if decimals else QSpinBox()
        if decimals:
            widget.setDecimals(decimals)
            widget.setSingleStep(10 ** -min(decimals, 2))
        widget.setRange(lower, upper)
        widget.setKeyboardTracking(False)
        widget.editingFinished.connect(commit or (lambda: self.edit.emit({key: widget.value()})))
        self.editors[key] = widget
        form.addRow(label, widget)

    def _rectangle(self, form, key, labels):
        axes = tuple(f'{key}_{index}' for index in range(4))

        def commit():
            self.edit.emit({key: tuple(self.editors[axis].value() for axis in axes)})

        for index, (axis, label) in enumerate(zip(axes, labels, strict=True)):
            self._spin(form, axis, label, -20 if index < 2 else 0.1, 40, decimals=3, commit=commit)

    def _buttons(self, form, definitions):
        row = QHBoxLayout()
        for caption, action in definitions:
            button = QPushButton(caption)
            button.clicked.connect(lambda _checked=False, action=action: self.action.emit(action))
            row.addWidget(button)
        form.addRow(row)

    def _emit_modes(self):
        widget = self.editors['modes']
        modes = tuple(i + 1 for i in range(widget.count())
                      if widget.item(i).checkState() == Qt.CheckState.Checked)
        self.edit.emit({'modes': modes})

    def show_state(self, state):
        settings = state['settings']
        widgets = self.editors
        with ExitStack() as blockers:
            for widget in widgets.values():
                blockers.enter_context(QSignalBlocker(widget))
            widgets['mla'].clear()
            for index, name in enumerate(state['lenslets']):
                widgets['mla'].addItem(name, index)
            widgets['resolution'].clear()
            for index, (width, height, factor) in state['resolutions'].items():
                suffix = (' · Bin2' if state['family'] == 'WFS20' else ' · Sub2') if factor == 2 else ''
                widgets['resolution'].addItem(f'{width} × {height}{suffix}', index)
            exposure_min, exposure_max, step = state['exposure_range']
            widgets['exposure'].setRange(exposure_min, exposure_max)
            widgets['exposure'].setSingleStep(max(step, 0.00001))
            widgets['gain'].setRange(*state['gain_range'])
            if state['delay_range']:
                minimum, maximum, increment = state['delay_range']
                widgets['trigger_delay'].setRange(minimum, maximum)
                widgets['trigger_delay'].setSingleStep(max(1, increment))
            widgets['line'].setMaximum(max(0, state['image_height'] - 1))
            width, height = state['physical_size']
            for group in ('pupil', 'aoi'):
                for index, limit in enumerate((width / 2, height / 2, width, height)):
                    widget = widgets[f'{group}_{index}']
                    widget.setRange(-limit if index < 2 else 0.1, limit)
            for key, widget in widgets.items():
                if key == 'modes':
                    for index in range(widget.count()):
                        checked = index + 1 in settings.modes
                        widget.item(index).setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
                elif key.rsplit('_', 1)[-1] in ('0', '1', '2', '3'):
                    group, axis = key.rsplit('_', 1)
                    widget.setValue(getattr(settings, group)[int(axis)])
                else:
                    value = getattr(settings, key)
                    if isinstance(widget, QCheckBox):
                        widget.setChecked(value)
                    elif isinstance(widget, QComboBox):
                        widget.setCurrentIndex(widget.findData(value))
                    else:
                        widget.setValue(value)
        supports_highspeed = state['family'] in ('WFS10', 'WFS20')
        for key in ('highspeed', 'adapt_centroids', 'subtract_offset'):
            self.camera_form.setRowVisible(widgets[key], supports_highspeed)
        widgets['exposure'].setEnabled(not settings.auto_exposure)
        widgets['gain'].setEnabled(not settings.auto_exposure and state['gain_range'][0] < state['gain_range'][1])
        widgets['trigger_delay'].setEnabled(bool(state['delay_range']) and settings.trigger in (1, 2))
        widgets['noise_cut'].setEnabled(not settings.noise_auto and not settings.highspeed)
        widgets['noise_auto'].setEnabled(not settings.highspeed)
        widgets['averaging'].setEnabled(not settings.highspeed)
        widgets['average_count'].setEnabled(settings.averaging != 'Off' and not settings.highspeed)
        widgets['beam_center'].setEnabled(not settings.highspeed)
        widgets['beam_width'].setEnabled(not settings.highspeed)
        for index in range(4):
            enable_pupil = not (settings.beam_center if index < 2 else settings.beam_width)
            widgets[f'pupil_{index}'].setEnabled(enable_pupil and (index != 3 or not settings.circular))
            widgets[f'aoi_{index}'].setEnabled(not settings.full_aoi)
        widgets['wavelength'].setEnabled(settings.unit == 'waves')
        widgets['line'].setEnabled(settings.extra_data and not settings.highspeed)
        self.show_pupil(settings.pupil)

    def show_pupil(self, pupil):
        x, y, dx, dy = pupil
        self.pupil_readback.setText(f'({x:.3f}, {y:.3f}) mm · {dx:.3f} × {dy:.3f} mm')
