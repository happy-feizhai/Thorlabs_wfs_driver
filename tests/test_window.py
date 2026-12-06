import os
from dataclasses import replace
from threading import get_ident

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import numpy as np
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from wfs_driver.device import Frame, Settings
from wfs_driver.main import WfsWindow


def camera_state():
    return {
        'model': 'WFS40-5C', 'serial': '42', 'family': 'WFS40',
        'settings': Settings(exposure=0.25), 'lenslets': ('MLA150',),
        'resolutions': {0: (2048, 2048, 1)}, 'physical_size': (11.26, 11.26),
        'exposure_range': (0.1, 150., 0.01), 'gain_range': (1., 4.),
        'delay_range': None, 'image_height': 2048,
    }


def test_model_and_camera_ranges_are_presented_without_sending_edits():
    app = QApplication.instance() or QApplication([])
    window = WfsWindow(start_worker=False)
    edited = []
    window.command.connect(lambda name, payload: edited.append((name, payload)))
    state = camera_state()
    window.handle_result('connect', state, '')
    assert 'WFS40-5C' in window.model_label.text()
    exposure = window.settings_panel.editors['exposure']
    assert (exposure.minimum(), exposure.maximum(), exposure.value()) == (0.1, 150., 0.25)
    assert edited == []
    exposure.setValue(0.5)
    exposure.editingFinished.emit()
    assert edited == [('settings', {'exposure': 0.5})]
    window.close()
    app.processEvents()


def test_acquisition_applies_settings_in_worker_thread_and_closes_cleanly():
    app = QApplication.instance() or QApplication([])
    calls = []

    class Camera:
        def __init__(self):
            self.settings = camera_state()['settings']

        def connect(self):
            calls.append(('connect', get_ident()))

        def state(self):
            return {**camera_state(), 'settings': self.settings}

        def capture(self, need_image):
            calls.append(('capture', get_ident()))
            return Frame(
                {'Wavefront unit': 'µm', 'Exposure (ms)': self.settings.exposure, 'RoC (mm)': 20.},
                {}, (),
            )

        def update_settings(self, changes):
            calls.append(('settings', get_ident()))
            self.settings = replace(self.settings, **changes)

        def disconnect(self):
            calls.append(('disconnect', get_ident()))

    def wait_for(condition):
        for _ in range(150):
            if condition():
                return True
            QTest.qWait(20)
        return False

    window = WfsWindow(factory=Camera)
    window.show()
    try:
        window.connect_device()
        assert wait_for(lambda: window.state is not None)
        window.start(False)
        assert wait_for(lambda: window.views.frame is not None)
        window.apply_settings({'exposure': 0.65})
        assert wait_for(lambda: window.views.frame.values['Exposure (ms)'] == 0.65)
        assert {thread for _, thread in calls}.isdisjoint({get_ident()})
        assert len({thread for _, thread in calls}) == 1
    finally:
        window.close()
        assert wait_for(lambda: not window.thread.isRunning())
        app.processEvents()
    assert calls[-1][0] == 'disconnect'


def test_pause_preserves_display_and_start_resumes_capture():
    app = QApplication.instance() or QApplication([])
    window = WfsWindow(start_worker=False)
    window.handle_result('connect', camera_state(), '')
    captures = []
    window.command.connect(lambda command, argument: captures.append(command))

    def frame(roc):
        return Frame({'Wavefront unit': 'µm', 'RoC (mm)': roc}, {}, ())

    assert window.start_button.text() == 'Start Measurement'
    assert window.pause_button.text() == 'Pause Measurement'
    window.start_button.click()
    window.handle_result('capture', frame(20), '')
    window.request_capture()
    assert captures == ['capture', 'capture']

    window.pause_button.click()
    window.handle_result('capture', frame(30), '')
    app.processEvents()
    assert window.views.frame.values['RoC (mm)'] == 20
    assert not window.timer.isActive()
    assert captures == ['capture', 'capture']
    assert window.statusBar().currentMessage() == 'Measurement paused'
    assert window.start_button.isEnabled() and not window.pause_button.isEnabled()

    window.start_button.click()
    assert captures == ['capture', 'capture', 'capture']
    window.handle_result('capture', frame(40), '')
    assert window.views.frame.values['RoC (mm)'] == 40
    window.pause_button.click()
    window.close()


def test_all_views_render_calibrated_axes_and_native_arrays():
    app = QApplication.instance() or QApplication([])
    window = WfsWindow(start_worker=False)
    arrays = {
        'x_mm': np.array([-1., 1.]), 'y_mm': np.array([1., -1.]),
        'wavefront': np.array([[0., 1.], [1., 0.]]), 'irradiance': np.ones((2, 2)),
        'zernike': np.array([1., 2.]), 'zernike_rms': np.array([2.]),
        'raw': np.arange(48, dtype=np.uint8).reshape((6, 8)),
        'spotfield': np.arange(48, dtype=np.uint8).reshape((6, 8)),
        'pupil_mm': np.array([0., 0., 1., 1.]), 'camera_mm': np.array([4., 3.]),
        'line': np.arange(8), 'line_min': np.arange(8), 'line_max': np.arange(8),
    }
    window.views.show_frame(Frame({'Wavefront unit': 'µm', 'RoC (mm)': 10.}, arrays, ()), True)
    for tab in range(window.views.tabs.count()):
        window.views.tabs.setCurrentIndex(tab)
        window.views.redraw()
        app.processEvents()
    text = window.views.results_text
    assert text.isReadOnly()
    assert 'RoC (mm)' in text.toPlainText()
    assert 'Zernike RMS' in text.toPlainText() and 'Z01' in text.toPlainText()
    assert window.views.tabs.count() == 5
    window.views.show_frame(Frame({'Wavefront unit': 'µm', 'RoC (mm)': 42.5}, {}, ()), False)
    assert '42.5' in text.toPlainText()
    assert 'Z01' not in text.toPlainText()
    assert window.views.pupil_outline.getData()[0].size == 96
    assert window.views.beam_image.image.shape == (2, 2)
    window.close()
