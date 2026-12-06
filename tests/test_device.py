import ctypes
from dataclasses import replace

import numpy as np
import pytest

from wfs_driver.device import DeviceWfs, Frame, model_family


@pytest.mark.parametrize(("name", "family"), [
    ("Thorlabs WFS40-5C/M", "WFS40"), ("WFS20-7AR", "WFS20"),
    ("WFS 30", "WFS30"), ("WFS300", "WFS150"), ("Unknown", None),
])
def test_model_family(name, family):
    assert model_family(name) == family


class StubDevice(DeviceWfs):
    def find_wfs_library(self):
        return None

    def _set_exposure_time(self, value):
        if value == 6:
            return -1, 0
        return 0, round(value, 2)

    def _set_pupil(self, *values):
        self.requested_pupil = values
        return 0

    def _get_pupil(self):
        return 0, *self.requested_pupil


def test_exposure_setting_is_read_back_and_failure_keeps_previous_setting():
    device = StubDevice()
    device.update_settings({"exposure": 2.123})
    assert device.settings.exposure == 2.12
    with pytest.raises(RuntimeError, match="exposure"):
        device.update_settings({"exposure": 6})
    assert device.settings.exposure == 2.12


def test_circular_pupil_applies_one_diameter():
    device = StubDevice()
    device.update_settings({"circular": True, "pupil": (0.25, -0.5, 3.0, 4.0)})
    assert device.settings.pupil == (0.25, -0.5, 3.0, 3.0)


def test_rejects_high_speed_on_wfs40():
    device = StubDevice()
    device.family = "WFS40"
    with pytest.raises(ValueError, match="High-speed"):
        device.update_settings({"highspeed": True})
    assert not device.settings.highspeed


def test_load_profile_validates_line_against_requested_resolution():
    class ResolutionDevice(StubDevice):
        def _write_settings(self, old, target, updated, recover=False):
            return target

    device = ResolutionDevice()
    device.family = 'WFS20'
    device.cam_resolution_y.value = 180
    device.settings = replace(device.settings, resolution=9)
    device.update_settings({'resolution': 0, 'line': 700})
    assert device.settings.line == 700
    with pytest.raises(ValueError, match='Selected row'):
        device.update_settings({'resolution': 9, 'line': 700})


def test_sdk_status_preserves_high_bits_and_camera_buffers_fit_largest_model():
    device = StubDevice()

    class Library:
        def WFS_GetStatus(self, _, status):
            ctypes.cast(status, ctypes.POINTER(ctypes.c_int32))[0] = 0x11200
            return 0

    device.lib = Library()
    assert device._get_status() == (0, 0x11200)
    assert len(device.array_line_min) >= 2048
    assert len(device.array_line_max) >= 2048
    assert len(device.array_line_selected) >= 2048
    assert ctypes.sizeof(device.array_zernike_reconstructed) == 67 * 4
    assert device.cam_res_id['WFS30'][6] == (968, 608, 2)


class AnalysisDevice(StubDevice):
    def __init__(self):
        super().__init__()
        self.native = []
        self.pending_frames = 0
        self.spots_x.value = self.spots_y.value = 2
        self.array_zernike_um[1] = 0.75

    def _take_spotfield_image(self):
        return 0

    def _get_status(self):
        return 0, 0

    def _average_image(self, count):
        self.pending_frames = (self.pending_frames + 1) % count
        return 0, self.pending_frames == 0

    def _average_image_rolling(self, count, reset):
        self.native.append(('rolling', count, reset))
        return 0

    def _cut_image_noise_floor(self, limit):
        return 0

    def _get_exposure_time(self):
        return 0, self.settings.exposure

    def _get_master_gain(self):
        return 0, self.settings.gain

    def _calc_spots_centroid_diameter_intensity(self, dynamic, diameters):
        self.native.append(('centroids', dynamic, diameters))
        return 0

    def _get_spot_centroids(self):
        return 0, self.array_centroid_x, self.array_centroid_y

    def _get_spot_reference_positions(self):
        return 0, self.array_reference_x, self.array_reference_y

    def _get_spot_deviations(self):
        return 0, self.array_deviations_x, self.array_deviations_y

    def _get_xy_scale(self):
        return 0, self.array_scale_x, self.array_scale_y

    def _calc_spot_to_reference_deviations(self, cancel_tilt):
        self.native.append(('deviations', cancel_tilt))
        return 0

    def _zernike_lsf(self, order):
        self.native.append(('fit', order))
        return 0, 25., order or 4, self.array_zernike_um, self.array_zernike_orders_um

    def _calc_fourier_optometric(self, fitted, fourier):
        self.native.append(('fourier', fitted, fourier))
        return 0, 0., 0., 0., 0., 0., 0.

    def _calc_reconstructed_deviations(self, fitted, flags, do_spherical_reference):
        self.native.append(('reconstruction', fitted, flags, do_spherical_reference))
        return 0, 0., 0.

    def _calc_wavefront(self, wavefront_type, limit):
        self.native.append(('wavefront', wavefront_type, limit))
        return 0, self.array_wavefront


def test_capture_resends_auto_order_and_copies_only_valid_zernike_modes():
    device = AnalysisDevice()
    device.settings = replace(device.settings, zernike_order=0, modes=(2,), cancel_tilt=True, extra_data=False)
    frame = device.capture(False)
    second = device.capture(False)
    assert isinstance(frame, Frame) and isinstance(second, Frame)
    assert frame.values['Zernike order'] == 4 and len(frame.arrays['zernike']) == 15
    device.array_zernike_um[1] = 0.25
    assert np.isclose(frame.arrays['zernike'][0], 0.75)
    assert device.native.count(('fit', 0)) == 2
    assert ('fourier', 4, 4) in device.native and ('wavefront', 1, 1) in device.native
    mask = next(call[2] for call in device.native if call[0] == 'reconstruction')
    assert mask[:3] == [0, 1, 0] and sum(mask) == 1
    assert ('rolling', 3, 1) in device.native and ('rolling', 3, 0) in device.native
    assert tuple(frame.arrays['pupil_mm']) == device.settings.pupil


def test_exposure_edit_discards_a_partially_averaged_block():
    device = AnalysisDevice()
    device.settings = replace(device.settings, averaging='Block', average_count=3, extra_data=False)
    assert device.capture(False) == 'Averaging (1 frames)'
    device.update_settings({'exposure': 0.5})
    assert device.capture(False) == 'Clearing previous averaging block'
    assert device.capture(False) == 'Clearing previous averaging block'
    assert device.capture(False) == 'Averaging (1 frames)'
    assert device.capture(False) == 'Averaging (2 frames)'
    assert device.capture(False).values['Exposure (ms)'] == 0.5
