# WavefrontSensor 0.3

Run `uv run --locked python main.py` from this directory, or
`uv run --locked python -m wfs_driver.main` from the WavefrontSensor root.
The toolbar displays the Thorlabs model after connection and shows the serial
number on hover. The app opens the first available sensor.

## Live settings

Edit a number and press Enter or leave the field to apply it. Checkboxes
and menus apply when changed. The acquisition thread serializes settings
changes with capture and reports errors in the status bar.

| Tab | Controls |
| --- | --- |
| Camera | MLA, image size, pixel format where supported, exposure and gain, black level offset, automatic or manual noise cut, hardware/software trigger and delay, block or rolling averages, exposure retry, high-speed options on supported cameras |
| Pupil & AOI | Circular or elliptical pupil, manual centre and size or beam tracking, limit-to-pupil, full or custom AOI |
| Wavefront | Internal or user reference, measured/reconstructed/difference, units and wavelength, mean tilt removal, planar or spherical user reference, reference load/save |
| Zernike | Automatic or fixed fit order, Fourier order and per-mode reconstruction selection |
| Options | Extra statistics, live graphics, line view row, instrument information and self-test |

Select **Start Measurement** for continuous capture or **Single** for one
measurement. **Pause Measurement** keeps the last results and graph visible.
The numerical results are shown in the scrollable pane beside the graphs.
Acquire a frame
with the internal reference before creating a planar or spherical user
reference. Use **Single** or leave the **Spotfield** view selected when you
want a frame with exportable images. The raw image export uses the native
dimensions and bit depth before manual noise cut, with the selected
averaging applied.

Settings profiles use JSON. The File menu exports numerical results,
centroids and irradiance as CSV, images as PNG, and data arrays as NPZ.
Thorlabs `.cfg` interchange, its proprietary measurement file format, and
NI DataSocket streaming are outside this release.

The feature list is based on the [bundled Thorlabs manual](../WFS20-5C-Manual.pdf),
chapter 5. Device-specific acquisition, gain, trigger and calibration
behaviour still requires verification with the physical sensor.

```powershell
# Run from the WavefrontSensor root
uv run --locked python -m pytest -q wfs_driver/tests
```
