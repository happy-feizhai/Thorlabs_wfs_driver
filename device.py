"""Model-aware configuration and acquisition using the Thorlabs SDK."""

from dataclasses import dataclass, fields, replace
from math import isfinite

import numpy as np

if __package__:
    from .wfs import WFS, model_family
else:
    from wfs import WFS, model_family


@dataclass(frozen=True)
class Settings:
    mla: int = 0
    resolution: int = 0
    pixel_format: int = 0
    auto_exposure: bool = False
    exposure: float = 0.2
    gain: float = 1.0
    black_level: int = 0
    trigger: int = 0
    trigger_delay: int = 0
    averaging: str = 'Rolling'
    average_count: int = 3
    noise_auto: bool = False
    noise_cut: int = 50
    retry_exposure: bool = False
    highspeed: bool = False
    adapt_centroids: bool = True
    subtract_offset: int = 50
    pupil: tuple[float, ...] = (0., 0., 11., 11.)
    circular: bool = True
    beam_center: bool = False
    beam_width: bool = False
    full_aoi: bool = True
    aoi: tuple[float, ...] = (0., 0., 3., 3.)
    limit_to_pupil: bool = True
    reference: int = 0
    wavefront_type: int = 1
    unit: str = 'µm'
    wavelength: float = 532.
    cancel_tilt: bool = False
    zernike_order: int = 10
    fourier_order: int = 6
    modes: tuple[int, ...] = tuple(range(1, 67))
    extra_data: bool = True
    graphics: bool = True
    line: int = 0


@dataclass
class Frame:
    values: dict
    arrays: dict[str, np.ndarray]
    messages: tuple[str, ...]


class DeviceWfs(WFS):
    def __init__(self):
        super().__init__()
        self.settings = Settings()
        self.model = ''
        self.family = None
        self.serial = ''
        self.lenslets = []
        self.exposure_range = (0.001, 1000., 0.001)
        self.gain_range = (1., 10.)
        self.delay_range = None
        self.physical_size = (11., 11.)
        self._block_target = None
        self._discard_block = False
        self._reset_average()
        self._reference_frame = False

    def checked(self, operation, result):
        status = result[0] if isinstance(result, tuple) else result
        if status < 0:
            message = self.error_message.value.decode(errors='replace')
            details = f': {message}' if message and message != 'No errors' else ''
            raise RuntimeError(f'{operation}{details} (SDK {status})')
        return result[1:] if isinstance(result, tuple) else ()

    def _reset_average(self):
        self._discard_block = self._block_target is not None
        self._rolling_reset = True
        self._batch_count = 0
        self._exposure_attempts = 0

    def connect(self):
        _, count = self.checked('Enumerate sensors', self._get_instrument_list_len())
        if not count:
            raise RuntimeError('No Thorlabs WFS detected.')
        for index in range(count):
            self.instrument_index.value = index
            self.checked('Read sensor identity', self._get_instrument_list_info())
            if not self.in_use.value:
                break
        else:
            raise RuntimeError('All detected WFS devices are in use.')

        try:
            self.checked('Open sensor', self._init(id_query=1, reset_device=1))
            if not self.instrument_handle.value:
                raise RuntimeError('The driver returned an empty sensor handle.')
            _, name, serial, _ = self.checked('Identify sensor', self._get_instrument_info())
            self.model = name.decode(errors='replace').strip()
            self.serial = serial.decode(errors='replace').strip()
            self.family = model_family(self.model)
            if self.family not in self.cam_res_id:
                raise RuntimeError(f'No camera resolution table for {self.model or "this model"}.')
            self.checked('Read MLA count', self._get_mla_count())
            self.lenslets = [
                self.checked(f'Read MLA {i + 1}', self._get_mla_data(i))[0].decode(errors='replace')
                for i in range(self.mla_count.value)
            ]
            if not self.lenslets:
                raise RuntimeError('The sensor reported no calibrated microlens arrays.')
            self._configure_geometry(0, 0, self.PIXEL_FORMAT_MONO8)
            self._read_camera_ranges()
            exposure, = self.checked('Read exposure', self._get_exposure_time())
            gain, = self.checked('Read gain', self._get_master_gain())
            black_level, = self.checked('Read black level', self._get_black_level_offset())
            trigger, = self.checked('Read trigger', self._get_trigger_mode())
            diameter = min(11., *self.physical_size)
            if self.family != 'WFS40':
                diameter = min(5.4, diameter)
            diameter = int(diameter * 100) / 100
            try:
                pupil = self._write_pupil((0., 0., diameter, diameter))
            except RuntimeError:
                pupil = self._write_pupil((0., 0., min(diameter, 3.), min(diameter, 3.)))
            self.checked('Set full AOI', self._set_aoi(0, 0, 0, 0))
            self.checked('Use internal reference', self._set_reference_plane(0))
            self.settings = replace(
                Settings(), pupil=pupil, exposure=exposure, gain=gain, black_level=black_level,
                trigger=trigger, trigger_delay=self.delay_range[0] if self.delay_range else 0,
            )
            self._reset_average()
        except Exception:
            self.disconnect()
            raise

    def disconnect(self):
        try:
            if self.instrument_handle.value:
                self.checked('Close sensor', self._close())
        finally:
            self._reference_frame = False

    def _configure_geometry(self, mla, resolution, pixel_format):
        self.checked('Select MLA', self._select_mla(mla))
        _, pitch, *_ = self.checked('Read active MLA', self._get_mla_data(mla))
        self.checked('Configure camera', self._configure_cam(resolution, pixel_format))
        width, height, factor = self.cam_res_id[self.family][resolution]
        self.physical_size = (width * pitch * factor / 1000, height * pitch * factor / 1000)
        self._block_target = None

    def _read_camera_ranges(self):
        self.exposure_range = self.checked('Read exposure range', self._get_exposure_time_range())
        self.gain_range = self.checked('Read gain range', self._get_master_gain_range())
        delay = self._get_trigger_delay_range()
        self.delay_range = tuple(map(int, delay[1:])) if delay[0] >= 0 else None

    def state(self):
        return {
            'model': self.model, 'family': self.family, 'serial': self.serial,
            'settings': self.settings, 'lenslets': tuple(self.lenslets),
            'resolutions': self.cam_res_id.get(self.family, {}).copy(),
            'physical_size': self.physical_size, 'exposure_range': self.exposure_range,
            'gain_range': self.gain_range, 'delay_range': self.delay_range,
            'image_height': self.cam_resolution_y.value,
        }

    def update_settings(self, changes):
        """Validate edits, apply them in the SDK thread, then publish readback."""
        old = self.settings
        changes = changes.copy()
        for key in ('pupil', 'aoi', 'modes'):
            if key in changes:
                changes[key] = tuple(changes[key])
        target = replace(old, **changes)
        updated = {field.name for field in fields(old)
                   if getattr(old, field.name) != getattr(target, field.name)}
        self._validate(target, updated, 'line' in changes)
        if not updated:
            return
        try:
            self.settings = self._write_settings(old, target, updated)
        except RuntimeError as error:
            try:
                self.settings = self._write_settings(target, old, updated, recover=True)
            except RuntimeError as rollback_error:
                self.disconnect()
                raise RuntimeError(f'{error}. Camera settings could not be restored: {rollback_error}') from error
            raise
        finally:
            self._reset_average()
            self._reference_frame = False

    def _validate(self, settings, updated, validate_line):
        if settings.highspeed and self.family not in ('WFS10', 'WFS20'):
            raise ValueError('High-speed mode is unavailable on this sensor.')
        if settings.highspeed and (settings.beam_center or settings.beam_width):
            raise ValueError('Use a manual pupil in high-speed mode.')
        if settings.highspeed and settings.pixel_format != self.PIXEL_FORMAT_MONO8:
            raise ValueError('Use Mono8 for high-speed mode.')
        if settings.highspeed and settings.averaging != 'Off':
            raise ValueError('Set image averaging to Off before enabling high-speed mode.')
        if not 0 <= settings.mla < max(1, len(self.lenslets)):
            raise ValueError('MLA is unavailable on this sensor.')
        if self.family and settings.resolution not in self.cam_res_id[self.family]:
            raise ValueError('Resolution is unavailable on this sensor.')
        geometry_changes = bool(updated & {'mla', 'resolution', 'pixel_format'})
        if not settings.auto_exposure and not geometry_changes:
            if not self.exposure_range[0] <= settings.exposure <= self.exposure_range[1]:
                raise ValueError('Exposure is outside the camera range.')
            if not self.gain_range[0] <= settings.gain <= self.gain_range[1]:
                raise ValueError('Gain is outside the camera range.')
        if (self.delay_range and not geometry_changes and
                not self.delay_range[0] <= settings.trigger_delay <= self.delay_range[1]):
            raise ValueError('Trigger delay is outside the camera range.')
        if not all(len(rect) == 4 and all(isfinite(x) for x in rect) and min(rect[2:]) > 0
                   for rect in (settings.pupil, settings.aoi)):
            raise ValueError('Pupil and AOI need finite coordinates and positive diameters.')
        if (settings.zernike_order not in (0, *range(2, 11)) or
                settings.fourier_order not in (2, 4, 6) or
                any(type(mode) is not int or not 1 <= mode <= 66 for mode in settings.modes)):
            raise ValueError('Invalid Zernike or Fourier selection.')
        if (settings.averaging not in ('Off', 'Block', 'Rolling') or
                not 1 <= settings.average_count <= 256 or
                not all(0 <= value <= 255 for value in (settings.black_level, settings.subtract_offset)) or
                not 0 <= settings.noise_cut <= 256 or
                settings.trigger not in range(4) or settings.pixel_format not in (0, 1) or
                not 300 <= settings.wavelength <= 1100 or settings.unit not in ('µm', 'waves') or
                settings.wavefront_type not in (0, 1, 2) or settings.reference not in (0, 1)):
            raise ValueError('One or more settings are outside the allowed range.')
        image_height = self.cam_res_id[self.family][settings.resolution][1] if self.family else 1
        if validate_line and not 0 <= settings.line < image_height:
            raise ValueError('Selected row is outside the camera image.')

    def _write_pupil(self, pupil):
        self.checked('Set pupil', self._set_pupil(*pupil))
        return self.checked('Read pupil', self._get_pupil())

    def _write_settings(self, old, target, updated, recover=False):
        geometry = bool(updated & {'mla', 'resolution', 'pixel_format'})
        highspeed = bool(updated & {'highspeed', 'adapt_centroids', 'subtract_offset', 'auto_exposure'})
        if old.highspeed and (geometry or highspeed or recover):
            self.checked('Disable high-speed mode', self._set_highspeed_mode(0))
        if geometry:
            self._configure_geometry(target.mla, target.resolution, target.pixel_format)
            self._read_camera_ranges()
            target = replace(target, line=min(target.line, self.cam_resolution_y.value - 1))
        if geometry or updated & {'pupil', 'circular', 'beam_center', 'beam_width'}:
            x, y, dx, dy = target.pupil
            if target.circular:
                dy = dx
            if geometry and not updated & {'pupil', 'circular'} and not recover:
                width, height = self.physical_size
                if target.circular:
                    dx = dy = min(dx, width, height)
                else:
                    dx, dy = min(dx, width), min(dy, height)
                x = min(max(x, -(width - dx) / 2), (width - dx) / 2)
                y = min(max(y, -(height - dy) / 2), (height - dy) / 2)
            target = replace(target, pupil=self._write_pupil((x, y, dx, dy)))
        if geometry or updated & {'full_aoi', 'aoi'}:
            if geometry and not updated & {'aoi'} and not recover:
                width, height = self.physical_size
                x, y, w, h = target.aoi
                w, h = min(w, width), min(h, height)
                x = min(max(x, -(width - w) / 2), (width - w) / 2)
                y = min(max(y, -(height - h) / 2), (height - h) / 2)
                target = replace(target, aoi=(x, y, w, h))
            region = (0, 0, 0, 0) if target.full_aoi else target.aoi
            self.checked('Set AOI', self._set_aoi(*region))
            if not target.full_aoi:
                target = replace(target, aoi=self.checked('Read AOI', self._get_aoi()))
        if geometry or 'black_level' in updated:
            self.checked('Set black level', self._set_black_level_offset(target.black_level))
            actual, = self.checked('Read black level', self._get_black_level_offset())
            target = replace(target, black_level=actual)
        if geometry or 'trigger' in updated:
            self.checked('Set trigger mode', self._set_trigger_mode(target.trigger))
            actual, = self.checked('Read trigger mode', self._get_trigger_mode())
            target = replace(target, trigger=actual)
        if self.delay_range and (geometry or 'trigger_delay' in updated):
            delay = min(max(target.trigger_delay, self.delay_range[0]), self.delay_range[1])
            actual, = self.checked('Set trigger delay', self._set_trigger_delay(delay))
            target = replace(target, trigger_delay=actual)
        if not target.auto_exposure:
            if geometry or updated & {'exposure', 'auto_exposure'}:
                exposure = min(max(target.exposure, self.exposure_range[0]), self.exposure_range[1])
                actual, = self.checked('Set exposure', self._set_exposure_time(exposure))
                target = replace(target, exposure=actual)
            if geometry or updated & {'gain', 'auto_exposure'}:
                gain = min(max(target.gain, self.gain_range[0]), self.gain_range[1])
                if self.gain_range[0] < self.gain_range[1]:
                    gain, = self.checked('Set gain', self._set_master_gain(gain))
                target = replace(target, gain=gain)
        if geometry or 'reference' in updated:
            self._select_reference(target.reference)
        if target.highspeed and (geometry or highspeed or recover):
            if target.adapt_centroids:
                self.checked('Prepare high-speed exposure', self._take_frame(target))
                self.checked('Prepare high-speed centroids', self._calc_spots_centroid_diameter_intensity(1, 0))
            self.checked('Enable high-speed mode', self._set_highspeed_mode(
                1, int(target.adapt_centroids), target.subtract_offset, int(target.auto_exposure),
            ))
        return target

    def _select_reference(self, reference):
        if reference == 1:
            status, = self.checked('Read reference availability', self._get_status())
            if not status & self.WFS_STATBIT_URF:
                self.checked('Load stored user reference', self._load_user_reference_file())
        self.checked('Select reference', self._set_reference_plane(reference))

    def calibration(self, action):
        if action in ('planar', 'spherical'):
            if self.settings.reference != 0 or not self._reference_frame:
                raise ValueError('Acquire a valid frame with the internal reference first.')
            if action == 'planar':
                self.checked('Calibrate planar reference', self._set_spots_to_user_reference())
            else:
                self.checked('Calculate spherical deviations', self._calc_reconstructed_deviations(
                    array_zernike_reconstructed=list(self._reconstruction_mask()), do_spherical_reference=1,
                ))
                self.checked('Calibrate spherical reference', self._do_spherical_reference())
        elif action == 'factory':
            self.checked('Create copy of internal reference', self._create_default_user_reference())
        elif action == 'load':
            self.checked('Load user reference', self._load_user_reference_file())
        elif action == 'save':
            self.checked('Save user reference', self._save_user_reference_file())
            return
        else:
            raise ValueError(f'Unknown calibration action: {action}')
        self.checked('Activate user reference', self._set_reference_plane(1))
        self.settings = replace(self.settings, reference=1)
        self._reference_frame = False
        self._reset_average()

    def _take_frame(self, settings):
        if settings.auto_exposure:
            return self._take_spotfield_image_auto_exposure()[0]
        return self._take_spotfield_image()

    def capture(self, need_image):
        """Acquire at most one camera exposure per request."""
        settings = self.settings
        self._reference_frame = False
        capture_status = self._take_frame(settings)
        if capture_status == self.WFS_ERROR_AWAITING_TRIGGER:
            return 'Waiting for hardware trigger'
        self.checked('Capture spotfield', capture_status)
        status, = self.checked('Read sensor status', self._get_status())
        if status & self.WFS_STATBIT_CON:
            raise RuntimeError('USB connection lost.')
        bad_exposure = status & (self.WFS_STATBIT_PTH | self.WFS_STATBIT_PTL | self.WFS_STATBIT_HAL)
        if settings.retry_exposure and bad_exposure:
            self._exposure_attempts += 1
            if self._exposure_attempts < 20:
                return f'Retrying exposure ({self._exposure_attempts}/20)'
            self._exposure_attempts = 0
            raise RuntimeError('Exposure failed after 20 attempts.')
        self._exposure_attempts = 0

        if not settings.highspeed:
            if self._discard_block and self._block_target is not None:
                ready, = self.checked('Clear previous averaging block', self._average_image(self._block_target))
                if ready:
                    self._block_target = None
                    self._discard_block = False
                return 'Clearing previous averaging block'
            if settings.averaging == 'Rolling' and settings.average_count > 1:
                self.checked('Rolling average', self._average_image_rolling(
                    settings.average_count, int(self._rolling_reset),
                ))
                self._rolling_reset = False
            elif settings.averaging == 'Block' and settings.average_count > 1:
                ready, = self.checked('Block average', self._average_image(settings.average_count))
                self._block_target = None if ready else settings.average_count
                self._batch_count += 1
                if not ready:
                    return f'Averaging ({self._batch_count} frames)'
                self._batch_count = 0
        return self._analyse(settings, status, need_image)

    def _reconstruction_mask(self):
        return tuple(int(mode in self.settings.modes) for mode in range(1, 67))

    def _analyse(self, settings, status, need_image):
        arrays = {'camera_mm': np.asarray(self.physical_size), 'pupil_mm': np.asarray(settings.pupil)}
        if not settings.full_aoi:
            arrays['aoi_mm'] = np.asarray(settings.aoi)
        values = {'Model': self.model, 'Serial': self.serial, 'Wavefront unit': settings.unit}
        illumination = self.WFS_STATBIT_PTH | self.WFS_STATBIT_PTL | self.WFS_STATBIT_HAL
        messages = self._describe_status(status & illumination)
        rows, cols = self.spots_y.value, self.spots_x.value

        def grid(array):
            return np.ctypeslib.as_array(array)[:rows, :cols].copy()

        def add(names, items):
            values.update(zip(names, items, strict=True))

        if not settings.highspeed:
            if need_image:
                ref, height, width = self.checked('Read raw image', self._get_spotfield_image())
                arrays['raw'] = self._spotfield_numpy_view_from_ref(ref, height, width).copy()
            if not settings.noise_auto and settings.noise_cut:
                self.checked('Cut noise floor', self._cut_image_noise_floor(settings.noise_cut))
            self.checked('Find spot centroids', self._calc_spots_centroid_diameter_intensity(
                int(settings.noise_auto), int(settings.extra_data),
            ))
            if need_image:
                ref, height, width = self.checked('Read spotfield', self._get_spotfield_image())
                arrays['spotfield'] = self._spotfield_numpy_view_from_ref(ref, height, width).copy()
            if settings.extra_data:
                width = self.cam_resolution_x.value
                low, high = self.checked('Get line envelope', self._get_line_view())
                line, = self.checked('Get camera row', self._get_line(settings.line))
                values['Selected row'] = settings.line
                for key, data in zip(('line_min', 'line_max', 'line'), (low, high, line), strict=True):
                    arrays[key] = np.ctypeslib.as_array(data)[:width].copy()
                add(('Image min', 'Image max', 'Saturated pixels (%)'),
                    self.checked('Image statistics', self._calc_image_min_max()))
                add(('Image mean', 'Image RMS noise'), self.checked('Image noise', self._calc_mean_rms_noise()))
        else:
            self.checked('Check high-speed centroid windows', self._check_highspeed_centroids())
        add(('Exposure (ms)',), self.checked('Read actual exposure', self._get_exposure_time()))
        add(('Master gain',), self.checked('Read actual gain', self._get_master_gain()))
        if settings.extra_data or settings.beam_center or settings.beam_width:
            if not settings.highspeed:
                try:
                    beam = self.checked('Beam centroid and diameter', self._calc_beam_centroid_diameter())
                    add(('Beam X (mm)', 'Beam Y (mm)', 'Beam diameter X (mm)', 'Beam diameter Y (mm)'), beam)
                    if settings.beam_center or settings.beam_width:
                        x, y, dx, dy = settings.pupil
                        if settings.beam_center:
                            x, y = beam[:2]
                        if settings.beam_width:
                            dx, dy = beam[2:]
                        if settings.circular:
                            dy = dx
                        actual_pupil = self._write_pupil((x, y, dx, dy))
                        arrays['pupil_mm'] = np.asarray(actual_pupil)
                except RuntimeError as error:
                    messages.append(str(error))
                    if settings.beam_center or settings.beam_width:
                        return Frame(values, arrays, tuple(messages))
        cx, cy = self.checked('Read centroids', self._get_spot_centroids())
        rx, ry = self.checked('Read reference spots', self._get_spot_reference_positions())
        arrays.update(centroid_x=grid(cx), centroid_y=grid(cy), reference_x=grid(rx), reference_y=grid(ry))
        if settings.extra_data and not settings.highspeed:
            intensity, = self.checked('Read spot intensities', self._get_spot_intensities())
            arrays['irradiance'] = grid(intensity)
            add(('Spot diameter min', 'Spot diameter max', 'Spot diameter mean'),
                self.checked('Spot diameter statistics', self._get_spot_diameters_statistics()))
        x, y = self.checked('Read physical spot axes', self._get_xy_scale())
        arrays.update(x_mm=np.ctypeslib.as_array(x)[:cols].copy(), y_mm=np.ctypeslib.as_array(y)[:rows].copy())
        self.checked('Calculate spot deviations', self._calc_spot_to_reference_deviations(int(settings.cancel_tilt)))
        dx, dy = self.checked('Read spot deviations', self._get_spot_deviations())
        arrays.update(deviation_x=grid(dx), deviation_y=grid(dy))
        try:
            roc, fitted, coefficients, orders = self.checked('Zernike fit', self._zernike_lsf(settings.zernike_order))
        except RuntimeError as error:
            fitted = None
            messages.append(str(error))
        if fitted is not None:
            add(('RoC (mm)', 'Zernike order'), (roc, fitted))
            modes = self.zernike_modes_per_order[fitted]
            arrays['zernike'] = np.ctypeslib.as_array(coefficients)[1:modes + 1].copy()
            arrays['zernike_rms'] = np.ctypeslib.as_array(orders)[1:fitted + 1].copy()
            fourier = min(settings.fourier_order, fitted - fitted % 2)
            try:
                add(('M (D)', 'J0 (D)', 'J45 (D)', 'Sphere (D)', 'Cylinder (D)', 'Axis (°)'),
                    self.checked('Fourier and optometric fit', self._calc_fourier_optometric(fitted, fourier)))
                values['Fourier order'] = fourier
            except RuntimeError as error:
                messages.append(str(error))

        if settings.wavefront_type == 0 or fitted is not None:
            try:
                if settings.wavefront_type != 0:
                    add(('Fit mean', 'Fit SD'), self.checked('Reconstruct spot deviations',
                        self._calc_reconstructed_deviations(
                            fitted, list(self._reconstruction_mask()), do_spherical_reference=0)))
                wavefront, = self.checked('Calculate wavefront', self._calc_wavefront(
                    settings.wavefront_type, int(settings.limit_to_pupil)))
                if settings.unit == 'waves':
                    wavefront, = self.checked('Convert wavefront to waves',
                                             self._convert_wavefront_waves(settings.wavelength))
                arrays['wavefront'] = grid(wavefront)
                if settings.extra_data:
                    statistics = self.checked('Wavefront statistics', self._calc_wavefront_statistics())
                    if settings.unit == 'waves':
                        statistics = tuple(value * 1000 / settings.wavelength for value in statistics)
                    add(('Wavefront min', 'Wavefront max', 'Wavefront PV', 'Wavefront mean',
                         'Wavefront RMS', 'Weighted RMS'), statistics)
            except RuntimeError as error:
                messages.append(str(error))
        analysed_status, = self.checked('Read analysis status', self._get_status())
        analysis_flags = self.WFS_STATBIT_SCL | self.WFS_STATBIT_MIS | self.WFS_STATBIT_LOS | self.WFS_STATBIT_FIL
        messages.extend(self._describe_status(analysed_status & analysis_flags))
        invalid_reference = illumination | self.WFS_STATBIT_SCL | self.WFS_STATBIT_MIS | self.WFS_STATBIT_FIL
        self._reference_frame = fitted is not None and not (status | analysed_status) & invalid_reference
        return Frame(values, arrays, tuple(messages))

    def _describe_status(self, flags):
        return [text.decode() for bit, text in self.WFS_DRIVER_STATUS.items() if flags & bit]
