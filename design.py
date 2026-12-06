"""Measurement views for the PySide6 application."""

import numpy as np
import pyqtgraph as pg
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QFontDatabase, QImage
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel, QPlainTextEdit, QSplitter,
    QTabWidget, QVBoxLayout, QWidget,
)


def image_from_array(data):
    data = np.ascontiguousarray(data)
    height, width = data.shape
    fmt = QImage.Format.Format_Grayscale16 if data.dtype == np.uint16 else QImage.Format.Format_Grayscale8
    return QImage(data.data, width, height, data.strides[0], fmt).copy()


class MeasurementViews(QWidget):
    def __init__(self):
        super().__init__()
        self.frame = None
        self.model = QLabel('Disconnected')

        self.tabs = QTabWidget()
        self.spot = self._plot('Spotfield', 'Camera X (px)', 'Camera Y (px)')
        self.spot.setAspectLocked()
        self.spot.invertY(True)
        self.spot_image = pg.ImageItem(axisOrder='row-major')
        self.spot.addItem(self.spot_image)
        self.centroids = pg.ScatterPlotItem(pen=pg.mkPen('#ff725b'), brush=None, symbol='+', size=9)
        self.reference = pg.ScatterPlotItem(pen=pg.mkPen('#6bd7f3'), brush=None, symbol='x', size=8)
        self.deviations = pg.PlotDataItem(pen='#ead927', connect='finite')
        self.pupil_outline = pg.PlotDataItem(pen=pg.mkPen('#79e78f', width=2))
        self.aoi_outline = pg.PlotDataItem(pen='#ffa25a')
        self.selected_row = pg.PlotDataItem(pen='#6bd7f3')
        for item in (self.centroids, self.reference, self.deviations, self.pupil_outline, self.aoi_outline,
                     self.selected_row):
            self.spot.addItem(item)
        self.raw = QCheckBox('Raw image')
        self.show_centroids = QCheckBox('Centroids')
        self.show_reference = QCheckBox('Reference')
        self.show_deviations = QCheckBox('Deviations')
        self.show_regions = QCheckBox('Pupil / AOI')
        self.show_row = QCheckBox('Selected row')
        self.show_centroids.setChecked(True)
        self.show_regions.setChecked(True)
        self._options(self.spot, self.raw, self.show_centroids, self.show_reference,
                      self.show_deviations, self.show_regions, self.show_row)

        self.line = self._plot('Line view', 'Pixel column', 'Intensity')
        self.line.addLegend()
        self.line_curves = {
            key: self.line.plot(pen=color, name=name)
            for key, color, name in (
                ('line_min', '#2677b5', 'Minimum'), ('line_max', '#55a374', 'Maximum'),
                ('line', '#df7c34', 'Selected row'),
            )
        }
        self.beam = self._plot('Beam', 'X (mm)', 'Y (mm)')
        self.beam.setAspectLocked()
        self.beam_image = pg.ImageItem(axisOrder='row-major')
        self.beam.addItem(self.beam_image)
        self.zernike = self._plot('Zernike', 'Mode', 'Coefficient (µm)')
        self.bars = pg.BarGraphItem(x=[], height=[], width=0.8, brush='#2677b5')
        self.zernike.addItem(self.bars)
        self.rms = QCheckBox('RMS by radial order')
        self._options(self.zernike, self.rms)

        self.figure = Figure(layout='constrained')
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.axes = self.figure.add_subplot(projection='3d')
        wave_panel = QWidget()
        wave_layout = QVBoxLayout(wave_panel)
        wave_layout.addWidget(self.canvas)
        row = QHBoxLayout()
        self.color = QComboBox()
        self.color.addItems(['viridis', 'magma', 'turbo', 'gray'])
        self.contours = QCheckBox('Contour view')
        row.addWidget(QLabel('Colour map'))
        row.addWidget(self.color)
        row.addWidget(self.contours)
        row.addStretch()
        wave_layout.addLayout(row)
        self.tabs.addTab(wave_panel, 'Wavefront')
        self.tabs.setCurrentWidget(wave_panel)
        self.tabs.currentChanged.connect(lambda _: self.redraw())
        self.color.currentTextChanged.connect(lambda _: self.redraw())
        self.contours.toggled.connect(lambda _: self.redraw())

        results_panel = QWidget()
        results_layout = QVBoxLayout(results_panel)
        results_layout.setContentsMargins(0, 0, 0, 0)
        results_label = QLabel('Measurement Results')
        self.results_text = QPlainTextEdit(readOnly=True)
        self.results_text.setAccessibleName(results_label.text())
        self.results_text.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.results_text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.results_text.setPlaceholderText('Start a measurement to see the results.')
        results_layout.addWidget(results_label)
        results_layout.addWidget(self.results_text, 1)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(results_panel)
        splitter.addWidget(self.tabs)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([320, 900])
        layout = QVBoxLayout(self)
        layout.addWidget(splitter)

    def _plot(self, tab, x, y):
        plot = pg.PlotWidget()
        plot.setLabel('bottom', x)
        plot.setLabel('left', y)
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.addWidget(plot, 1)
        self.tabs.addTab(panel, tab)
        return plot

    def _options(self, plot, *widgets):
        row = QHBoxLayout()
        for widget in widgets:
            row.addWidget(widget)
            widget.toggled.connect(lambda _: self.redraw())
        row.addStretch()
        plot.parentWidget().layout().addLayout(row)

    def show_frame(self, frame, graphics):
        self.frame = frame
        self._show_results(frame)
        if graphics:
            self.redraw()

    def reset(self):
        self.frame = None
        self.results_text.clear()
        self.spot_image.clear()
        self.beam_image.clear()
        self.centroids.setData([], [])
        self.reference.setData([], [])
        self.deviations.clear()
        self.pupil_outline.clear()
        self.aoi_outline.clear()
        self.selected_row.clear()
        for curve in self.line_curves.values():
            curve.clear()
        self.bars.setOpts(x=[], height=[])
        self.axes.clear()
        self.canvas.draw_idle()

    def _show_results(self, frame):
        values = frame.values.copy()
        unit = values.pop('Wavefront unit', 'µm')
        for key in ('Model', 'Serial'):
            values.pop(key, None)

        sections = []

        def add_section(title, rows):
            lines = []
            for name, value in rows:
                rendered = f'{value:.6g}' if isinstance(value, (float, np.floating)) else str(value)
                lines.append(f'{name:<22}  {rendered:>10}')
            if lines:
                sections.append('\n'.join([title, *lines]))

        groups = (
            ('Beam', ('Beam X (mm)', 'Beam Y (mm)', 'Beam diameter X (mm)', 'Beam diameter Y (mm)')),
            (f'Wavefront ({unit})', ('Wavefront min', 'Wavefront max', 'Wavefront PV', 'Wavefront mean',
                                    'Wavefront RMS', 'Weighted RMS')),
            ('Fourier', ('M (D)', 'J0 (D)', 'J45 (D)')),
            ('Optometric', ('Sphere (D)', 'Cylinder (D)', 'Axis (°)', 'RoC (mm)')),
        )
        for title, keys in groups:
            add_section(title, ((key, values.pop(key)) for key in keys if key in values))

        add_section('Zernike RMS (µm)', ((f'Radial order {n}', value)
                                         for n, value in enumerate(frame.arrays.get('zernike_rms', ()), 1)))
        add_section('Zernike coefficients (µm)', ((f'Z{n:02}', value)
                                                  for n, value in enumerate(frame.arrays.get('zernike', ()), 1)))
        add_section('Acquisition and fit', values.items())

        scrollbar = self.results_text.verticalScrollBar()
        position = scrollbar.value()
        self.results_text.setPlainText('\n\n'.join(sections))
        scrollbar.setValue(position)

    def redraw(self):
        if self.frame is None:
            return
        panel = self.tabs.currentWidget()
        arrays = self.frame.arrays
        if panel is self.spot.parentWidget():
            self._draw_spots(arrays)
        elif panel is self.line.parentWidget():
            for key, curve in self.line_curves.items():
                curve.setData(arrays.get(key, []))
        elif panel is self.beam.parentWidget():
            self._draw_beam(arrays)
        elif panel is self.zernike.parentWidget():
            use_rms = self.rms.isChecked()
            values = arrays.get('zernike_rms' if use_rms else 'zernike', [])
            self.bars.setOpts(x=np.arange(1, len(values) + 1), height=values)
            self.zernike.setLabel('bottom', 'Radial order' if use_rms else 'Mode')
        else:
            self._draw_wavefront(arrays)

    def _draw_spots(self, arrays):
        data = arrays.get('raw' if self.raw.isChecked() else 'spotfield')
        if data is None:
            self.spot_image.clear()
        else:
            self.spot_image.setImage(data, autoLevels=True)
        coords = {}
        for key, widget, option in (
            ('centroid', self.centroids, self.show_centroids),
            ('reference', self.reference, self.show_reference),
        ):
            x = arrays.get(key + '_x', np.array([])).ravel()
            y = arrays.get(key + '_y', np.array([])).ravel()
            valid = np.isfinite(x) & np.isfinite(y) & (x > 0) & (y > 0)
            coords[key] = (x, y, valid)
            if option.isChecked():
                widget.setData(x[valid], y[valid])
            else:
                widget.setData([], [])
        self.deviations.clear()
        if self.show_deviations.isChecked() and 'deviation_x' in arrays:
            _, _, valid = coords['centroid']
            rx, ry, ref_valid = coords['reference']
            dx, dy = arrays['deviation_x'].ravel(), arrays['deviation_y'].ravel()
            mask = valid & ref_valid & np.isfinite(dx) & np.isfinite(dy)
            ends = np.full(mask.sum(), np.nan)
            self.deviations.setData(
                np.column_stack((rx[mask], rx[mask] + dx[mask], ends)).ravel(),
                np.column_stack((ry[mask], ry[mask] + dy[mask], ends)).ravel(),
            )
        self.pupil_outline.clear()
        self.aoi_outline.clear()
        self.selected_row.clear()
        line = self.frame.values.get('Selected row')
        if data is not None and line is not None and self.show_row.isChecked():
            height, width = data.shape
            pixel_y = height - 1 - line
            self.selected_row.setData([0, width - 1], [pixel_y, pixel_y])
        if data is not None and self.show_regions.isChecked() and 'pupil_mm' in arrays:
            height, width = data.shape
            width_mm, height_mm = arrays['camera_mm']
            x, y, dx, dy = arrays['pupil_mm']
            angle = np.linspace(0, 2 * np.pi, 96)
            def to_pixel(x_mm, y_mm):
                return width * (0.5 + x_mm / width_mm), height * (0.5 - y_mm / height_mm)
            self.pupil_outline.setData(*to_pixel(x + dx / 2 * np.cos(angle), y + dy / 2 * np.sin(angle)))
            if 'aoi_mm' in arrays:
                x, y, w, h = arrays['aoi_mm']
                self.aoi_outline.setData(*to_pixel(
                    x + w / 2 * np.array([-1, 1, 1, -1, -1]),
                    y + h / 2 * np.array([-1, -1, 1, 1, -1]),
                ))

    def _draw_beam(self, arrays):
        if 'irradiance' not in arrays:
            self.beam_image.clear()
            return
        x, y = arrays['x_mm'], arrays['y_mm']
        data = arrays['irradiance']
        if len(x) < 2 or len(y) < 2:
            self.beam_image.clear()
            return
        x_step, y_step = (x[1] - x[0]), (y[1] - y[0])
        if x_step < 0:
            data, x, x_step = data[:, ::-1], x[::-1], -x_step
        if y_step < 0:
            data, y, y_step = data[::-1], y[::-1], -y_step
        self.beam_image.setImage(data, autoLevels=True)
        self.beam_image.setRect(QRectF(x[0] - x_step / 2, y[0] - y_step / 2, len(x) * x_step, len(y) * y_step))

    def _draw_wavefront(self, arrays):
        contour = self.contours.isChecked()
        elev, azim = getattr(self.axes, 'elev', 30), getattr(self.axes, 'azim', -60)
        self.figure.clear()
        self.axes = self.figure.add_subplot(projection=None if contour else '3d')
        z = arrays.get('wavefront')
        self.axes.set(xlabel='X (mm)', ylabel='Y (mm)')
        unit = self.frame.values['Wavefront unit']
        if z is not None and min(z.shape) >= 2 and np.isfinite(z).any():
            x, y = np.meshgrid(arrays['x_mm'], arrays['y_mm'])
            if contour:
                surface = self.axes.contourf(x, y, z, levels=20, cmap=self.color.currentText())
                self.axes.set_aspect('equal')
            else:
                surface = self.axes.plot_surface(x, y, z, cmap=self.color.currentText())
            self.figure.colorbar(surface, ax=self.axes, shrink=0.75, label=unit)
        if not contour:
            self.axes.set_zlabel(f'Wavefront ({unit})')
            self.axes.view_init(elev=elev, azim=azim)
        self.canvas.draw_idle()
