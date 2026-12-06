"""WavefrontSensor application entry point."""

import csv
import json
import logging
import sys
from dataclasses import asdict
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QThread, QTimer, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QDesktopServices, QPainter
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QMainWindow, QMessageBox, QPushButton, QTabWidget, QToolBar,
)

if __package__:
    from . import __version__
    from .design import MeasurementViews, image_from_array
    from .device import DeviceWfs, Frame
    from .settings_panel import SettingsPanel
else:
    from __init__ import __version__
    from design import MeasurementViews, image_from_array
    from device import DeviceWfs, Frame
    from settings_panel import SettingsPanel


class DeviceWorker(QObject):
    complete = Signal(str, object, str)

    def __init__(self, factory):
        super().__init__()
        self.factory = factory
        self.device = None

    @Slot(str, object)
    def execute(self, command, argument):
        payload = None
        error = ''
        try:
            if command == 'connect':
                device = self.factory()
                device.connect()
                self.device = device
                payload = device.state()
            elif command == 'disconnect':
                device, self.device = self.device, None
                if device is not None:
                    device.disconnect()
            elif self.device is None:
                raise RuntimeError('Connect a sensor first.')
            elif command == 'capture':
                payload = self.device.capture(argument)
            elif command == 'settings':
                self.device.update_settings(argument)
                payload = self.device.state()
            elif command == 'calibration':
                self.device.calibration(argument)
                payload = self.device.state()
            elif command == 'self_test':
                code, message = self.device.checked('Instrument self-test', self.device._self_test())
                payload = f'{message.decode(errors="replace")} (result {code})'
            elif command == 'info':
                driver, firmware = self.device.checked('Read revisions', self.device._revision_query())
                payload = (f'{self.device.model}\nSerial: {self.device.serial}\n'
                           f'SDK: {driver.decode(errors="replace")}\nFirmware: {firmware.decode(errors="replace")}')
            else:
                raise ValueError(f'Unknown command: {command}')
        except Exception as exc:
            logging.getLogger('WFS').debug('Command %s failed', command, exc_info=True)
            error = str(exc)
            if self.device is not None and not self.device.instrument_handle.value:
                self.device = None
            if command in ('settings', 'calibration') and self.device is not None:
                payload = self.device.state()
        self.complete.emit(command, payload, error)


class WfsWindow(QMainWindow):
    command = Signal(str, object)

    def __init__(self, *, start_worker=True, factory=DeviceWfs):
        super().__init__()
        self.setWindowTitle(f'WavefrontSensor {__version__}')
        self.resize(1240, 850)
        self.state = None
        self.running = False
        self.single = False
        self.capture_pending = False
        self.command_pending = False
        self.closing = False

        self.views = MeasurementViews()
        self.settings_panel = SettingsPanel()
        self.settings_panel.edit.connect(self.apply_settings)
        self.settings_panel.action.connect(self.handle_action)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.views, 'Measurements')
        self.tabs.addTab(self.settings_panel, 'Settings')
        self.setCentralWidget(self.tabs)

        toolbar = QToolBar('Acquisition')
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        self.connect_button = self._button(toolbar, 'Connect', self.connect_device)
        self.disconnect_button = self._button(toolbar, 'Disconnect', self.disconnect_device)
        toolbar.addSeparator()
        self.start_button = self._button(toolbar, 'Start Measurement', lambda: self.start(False))
        self.pause_button = self._button(toolbar, 'Pause Measurement', self.pause)
        self.single_button = self._button(toolbar, 'Single', lambda: self.start(True))
        toolbar.addSeparator()
        self.model_label = self.views.model
        toolbar.addWidget(self.model_label)
        for button, key in ((self.start_button, 'F2'), (self.pause_button, 'F3')):
            button.setShortcut(key)
        self._create_menu()
        self.statusBar().showMessage('Connect a Thorlabs WFS')

        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.request_capture)
        self.thread = None
        if start_worker:
            self.thread = QThread(self)
            self.worker = DeviceWorker(factory)
            self.worker.moveToThread(self.thread)
            self.command.connect(self.worker.execute, Qt.ConnectionType.QueuedConnection)
            self.worker.complete.connect(self.handle_result)
            self.thread.finished.connect(self.worker.deleteLater)
            self.thread.finished.connect(self.close)
            self.thread.start()
        self.refresh_controls()

    @staticmethod
    def _button(toolbar, label, slot):
        button = QPushButton(label)
        button.clicked.connect(slot)
        toolbar.addWidget(button)
        return button

    def _create_menu(self):
        menu = self.menuBar().addMenu('&File')
        menu.addAction('Load settings…', self.load_settings)
        menu.addAction('Save settings…', self.save_settings)
        menu.addSeparator()
        menu.addAction('Export measurements…', 'Ctrl+S', lambda: self.export('results'))
        menu.addAction('Export centroid data…', lambda: self.export('centroids'))
        menu.addAction('Export irradiance…', lambda: self.export('irradiance'))
        menu.addAction('Export data arrays…', lambda: self.export('arrays'))
        menu.addAction('Save raw spotfield…', lambda: self.export('raw'))
        menu.addAction('Save processed spotfield…', lambda: self.export('spotfield'))
        menu.addSeparator()
        menu.addAction('Print window…', 'Ctrl+P', lambda: self.print_view(self))
        menu.addAction('Print selected graph…', lambda: self.print_view(self.views.tabs.currentWidget()))
        menu.addAction('Quit', self.close)
        help_menu = self.menuBar().addMenu('&Help')
        help_menu.addAction('Thorlabs WFS manual', self.open_manual)
        help_menu.addAction('About', lambda: QMessageBox.information(
            self, 'WavefrontSensor', f'WavefrontSensor {__version__}\nThorlabs Shack–Hartmann WFS',
        ))

    def refresh_controls(self):
        connected = self.state is not None
        idle = not self.command_pending and not self.closing
        acquiring = self.running or self.capture_pending
        self.connect_button.setEnabled(idle and not connected)
        self.disconnect_button.setEnabled(idle and connected)
        self.start_button.setEnabled(idle and connected and not acquiring)
        self.single_button.setEnabled(idle and connected and not acquiring)
        self.pause_button.setEnabled(connected and self.running)
        self.settings_panel.setEnabled(connected and idle)

    def send(self, command, argument=None):
        self.command_pending = True
        self.refresh_controls()
        self.command.emit(command, argument)

    def connect_device(self):
        self.views.reset()
        self.statusBar().showMessage('Searching for a Thorlabs WFS…')
        self.send('connect')

    def disconnect_device(self):
        self.stop()
        self.send('disconnect')

    def start(self, single):
        if self.capture_pending or self.running or self.state is None:
            return
        self.single = single
        self.running = True
        self.statusBar().showMessage('Taking a single measurement…' if single else 'Measuring…')
        self.refresh_controls()
        self.request_capture()

    def pause(self):
        self.stop()
        self.statusBar().showMessage('Measurement paused')

    def stop(self):
        self.running = False
        self.timer.stop()
        self.refresh_controls()

    def request_capture(self):
        if not self.running or self.command_pending or self.capture_pending or self.closing:
            return
        self.capture_pending = True
        # A stopped single shot preserves both image variants for export.
        need_image = self.single or self.views.tabs.currentWidget() is self.views.spot.parentWidget()
        self.command.emit('capture', need_image)

    def apply_settings(self, changes):
        if self.state is None or self.command_pending or self.closing:
            return
        self.send('settings', changes)

    def handle_action(self, action):
        if self.state is None or self.command_pending:
            return
        current = self.state['settings']
        if action in ('info', 'self_test'):
            if action == 'self_test':
                self.stop()
            self.send(action)
        elif action == 'camera_defaults':
            black_level = 100 if self.state['family'] in ('WFS150', 'WFS10') else 0
            defaults = {'auto_exposure': True, 'black_level': black_level, 'noise_auto': True, 'trigger': 0}
            self.apply_settings(defaults)
        elif action == 'center_pupil':
            self.apply_settings({'beam_center': False, 'pupil': (0., 0., *current.pupil[2:])})
        elif action == 'pupil_defaults':
            diameter = min(3., *self.state['physical_size'])
            self.apply_settings({'circular': True, 'beam_width': False, 'beam_center': not current.highspeed,
                                 'pupil': (0., 0., diameter, diameter), 'limit_to_pupil': False, 'full_aoi': True})
        elif action in ('select_modes', 'clear_modes', 'omit_modes'):
            self.apply_settings({'modes': {'select_modes': tuple(range(1, 67)), 'clear_modes': (),
                                          'omit_modes': tuple(range(4, 67))}[action]})
        else:
            if action in ('planar', 'spherical'):
                self.stop()
                answer = QMessageBox.question(
                    self, 'User reference',
                    'Use the most recent valid frame acquired with the internal reference?',
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
            if action == 'save':
                answer = QMessageBox.question(
                    self, 'Save user reference',
                    'Store this reference in the Thorlabs reference folder for this sensor, MLA and resolution?',
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return
            self.send('calibration', action)

    @Slot(str, object, str)
    def handle_result(self, command, payload, error):
        if command == 'capture':
            self.capture_pending = False
            if error:
                self.stop()
                self.statusBar().showMessage(error)
            elif isinstance(payload, Frame):
                if self.running and self.state is not None and not self.closing:
                    self.views.show_frame(payload, self.state['settings'].graphics)
                    if 'pupil_mm' in payload.arrays:
                        self.settings_panel.show_pupil(payload.arrays['pupil_mm'])
                    exposure = payload.values.get('Exposure (ms)')
                    self.statusBar().showMessage(' · '.join(payload.messages)
                        or (f'Exposure {exposure:.4g} ms' if exposure is not None else 'Frame acquired'))
                if self.single:
                    self.stop()
            elif payload and self.running and not self.closing:
                self.statusBar().showMessage(payload)
        else:
            self.command_pending = False
            if command in ('connect', 'disconnect', 'settings', 'calibration'):
                self.state = payload
                if payload is None:
                    self.model_label.setText('Disconnected')
                    self.model_label.setToolTip('')
                    self.stop()
                else:
                    self.model_label.setText(payload['model'])
                    self.model_label.setToolTip(f"Serial: {payload['serial']}")
                    self.settings_panel.show_state(payload)
            if payload and command in ('info', 'self_test') and not self.closing:
                QMessageBox.information(self, 'Instrument', payload)
            self.statusBar().showMessage(error or {
                'connect': 'Ready', 'disconnect': 'Disconnected', 'settings': 'Settings applied',
                'calibration': 'Reference operation complete',
            }.get(command, 'Ready'))
        self.refresh_controls()
        if self.closing and command == 'disconnect':
            self.thread.quit()
        elif self.running and not self.command_pending and not self.capture_pending:
            self.timer.start(25)

    def save_settings(self):
        if self.state is None:
            self.statusBar().showMessage('Connect a sensor before saving settings.')
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Save settings', 'wavefront-settings.json', 'JSON (*.json)')
        if path:
            try:
                content = {'family': self.state['family'], 'settings': asdict(self.state['settings'])}
                Path(path).write_text(json.dumps(content, indent=2), encoding='utf-8')
            except OSError as error:
                self.statusBar().showMessage(str(error))

    def load_settings(self):
        if self.state is None:
            self.statusBar().showMessage('Connect a sensor before loading settings.')
            return
        path, _ = QFileDialog.getOpenFileName(self, 'Load settings', '', 'JSON (*.json)')
        if path:
            try:
                data = json.loads(Path(path).read_text(encoding='utf-8'))
                if data['family'] != self.state['family']:
                    raise ValueError('This profile was saved for a different camera family.')
                self.apply_settings(data['settings'])
            except (OSError, KeyError, TypeError, ValueError) as error:
                self.statusBar().showMessage(f'Cannot load settings: {error}')

    def export(self, kind):
        frame = self.views.frame
        needed = {'raw': 'raw', 'spotfield': 'spotfield', 'centroids': 'centroid_x', 'irradiance': 'irradiance'}
        if frame is None or (kind in needed and needed[kind] not in frame.arrays):
            self.statusBar().showMessage('No matching data. Acquire a frame in the relevant view first.')
            return
        suffix, filter_text = {
            'raw': ('png', 'PNG (*.png)'), 'spotfield': ('png', 'PNG (*.png)'),
            'arrays': ('npz', 'NumPy archive (*.npz)'),
        }.get(kind, ('csv', 'CSV (*.csv)'))
        path, _ = QFileDialog.getSaveFileName(self, 'Export measurement', f'{kind}.{suffix}', filter_text)
        if not path:
            return
        try:
            if kind in ('raw', 'spotfield'):
                if not image_from_array(frame.arrays[kind]).save(path, 'PNG'):
                    raise OSError('Could not write the PNG file.')
            elif kind == 'arrays':
                np.savez_compressed(path, **frame.arrays, metadata=json.dumps(frame.values))
            else:
                self._write_csv(path, frame, kind)
        except (OSError, ValueError) as error:
            self.statusBar().showMessage(f'Export failed: {error}')
        else:
            self.statusBar().showMessage(f'Saved {Path(path).name}')

    @staticmethod
    def _write_csv(path, frame, kind):
        with open(path, 'w', newline='', encoding='utf-8-sig') as file:
            writer = csv.writer(file)
            if kind == 'results':
                writer.writerow(('Measurement', 'Value'))
                writer.writerows(frame.values.items())
                writer.writerows((f'Zernike Z{i} (µm)', value)
                                 for i, value in enumerate(frame.arrays.get('zernike', []), start=1))
            else:
                arrays = frame.arrays
                x, y = np.meshgrid(arrays['x_mm'], arrays['y_mm'])
                keys = ('centroid_x', 'centroid_y', 'reference_x', 'reference_y',
                        'deviation_x', 'deviation_y') if kind == 'centroids' else ('irradiance',)
                fields = [key for key in keys if key in arrays]
                writer.writerow(('X (mm)', 'Y (mm)', *fields))
                writer.writerows(zip(x.ravel(), y.ravel(), *(arrays[key].ravel() for key in fields), strict=True))

    def print_view(self, widget):
        printer = QPrinter()
        if QPrintDialog(printer, self).exec() == QPrintDialog.DialogCode.Accepted:
            canvas = widget.grab()
            painter = QPainter(printer)
            viewport = painter.viewport()
            size = canvas.size().scaled(viewport.size(), Qt.AspectRatioMode.KeepAspectRatio)
            painter.setViewport(viewport.x(), viewport.y(), size.width(), size.height())
            painter.setWindow(canvas.rect())
            painter.drawPixmap(0, 0, canvas)
            painter.end()

    def open_manual(self):
        manual = Path(__file__).resolve().parent.parent / 'WFS20-5C-Manual.pdf'
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(manual))):
            self.statusBar().showMessage('The bundled manual could not be opened.')

    def closeEvent(self, event):
        if self.thread is None or not self.thread.isRunning():
            event.accept()
            return
        event.ignore()
        if not self.closing:
            self.closing = True
            self.stop()
            self.send('disconnect')


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('WavefrontSensor')
    window = WfsWindow()
    window.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
