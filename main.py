# -*- coding: utf-8 -*-

"""
GUI for Thorlabs Shack-Hartmann Wavefront Sensor Wrapper
"""
import matplotlib.pyplot as plt
import logging
import logging.config
import os
import sys

import numpy as np
import yaml

from wfs_driver.wfs import WFS
from wfs_driver.vi import Vi

from scipy.interpolate import griddata

def setup_logging(path='logging.yaml', level=logging.INFO, env_key='LOG_CFG'):
    """Setup logging configuration

    Uses logging.yaml for the default configuration

    Args:
        path:
        level:
        env_key:
    """
    path = path
    value = os.getenv(env_key, None)
    if value:
        path = value
    if os.path.exists(path):
        with open(path, 'rt') as f:
            config = yaml.load(f, Loader=yaml.FullLoader)
        logging.config.dictConfig(config)
    else:
        logging.basicConfig(level=level)


setup_logging()
log_ui = logging.getLogger('UI')

abs_path = os.path.dirname(os.path.abspath(__file__))
gui_path = os.path.join(abs_path, 'gui')
design_path = os.path.join(gui_path, 'design.ui')

from PySide6.QtCore import QThread, Signal, Slot, QFile, Qt
from PySide6.QtWidgets import QApplication, QMainWindow, QWidget, QStackedLayout, QVBoxLayout
from PySide6 import QtCore
from PySide6.QtGui import QImage, QPixmap
from PySide6 import QtWidgets



from design import Ui_Form

import pyqtgraph as pg
# 设置全局背景为白色，字体为黑色
pg.setConfigOption('background', 'w')  # 背景白色
pg.setConfigOption('foreground', 'k')  # 字体黑色

from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure


class Matplotlib3DWidget(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        # 创建Matplotlib画布
        self.figure = Figure(figsize=(8, 6), dpi=100)
        self.canvas = FigureCanvas(self.figure)

        # 创建3D坐标轴
        self.ax = self.figure.add_subplot(111, projection='3d')

        # 初始化坐标网格
        self.x_grid = np.linspace(-5.5, 5.5, 73)
        self.y_grid = np.linspace(-5.5, 5.5, 73)
        self.X, self.Y = np.meshgrid(self.x_grid, self.y_grid)

        # 设置默认视图参数
        self.ax.view_init(elev=30, azim=45)  # 初始视角

        self.color_bar = None

        # 创建布局
        layout = QtWidgets.QVBoxLayout()
        layout.addWidget(self.canvas)
        self.setLayout(layout)

    def plot_wavefront(self, z_data):
        self.ax.clear()

        rows, cols = z_data.shape
        x_grid = np.linspace(-5.5, 5.5, cols)
        y_grid = np.linspace(-5.5, 5.5, rows)
        X, Y = np.meshgrid(x_grid, y_grid)

        surf = self.ax.plot_surface(
            X, Y, z_data,
            cmap='magma',
            edgecolor='none',
            rstride=1, cstride=1,
            alpha=1, linewidth=0, antialiased=True
        )

        valid = np.isfinite(z_data)
        if np.any(valid):
            zmin = np.nanmin(z_data)
            zmax = np.nanmax(z_data)
            if np.isclose(zmin, zmax):
                zmin -= 1e-3
                zmax += 1e-3
            self.ax.set_zlim(zmin, zmax)

        self.canvas.draw()


class Device_Wfs(WFS):
    def __init__(self):
        super().__init__()
        self.__retry_exposure=False
        self.__update_spotfield=False
        self.__maxtry=20
        self._rolling_avg_initialized = False

    def setMaxTry(self, maxtry):
        self.__maxtry=maxtry

    def setRetryExposure(self, filter):
        self.__retry_exposure = filter

    def RetryExposure(self):
        return self.__retry_exposure

    def setUpdateSpotfield(self, update):
        self.__update_spotfield = update

    def UpdateSpotfield(self):
        return self.__update_spotfield

    def connect(self):
        """Connect to the WFS automatically."""
        self._get_instrument_list_len()
        self._get_instrument_list_info()
        self._init(id_query=1, reset_device=1)
        if self.in_use.value == 1:
            self.log_wfs.error('Instrument is being used!')
            raise ConnectionError
        if self.instrument_handle.value == Vi.NULL:
            self.log_wfs.error('Instrument not found!')
            raise ConnectionError
        self._revision_query()
        self._get_instrument_info()
        self._get_mla_count()
        self._get_mla_data()
        self._get_status()
        return self.device_status.value

    def config(self):
        """Configure default WFS settings."""
        self._select_mla(0)
        self._configure_cam(0)
        self.intensity_limit.value = 50
        self.allow_auto_exposure = Vi.int32(0)
        self._get_aoi()
        self._get_black_level_offset()
        self._get_exposure_time_range()
        self._get_exposure_time()
        self._get_master_gain_range()
        self._get_master_gain()
        self._get_trigger_delay_range()
        self._set_trigger_delay(self.trigger_delay_min.value)
        self._get_trigger_mode()
        self._set_pupil(0, 0, 11,11)
        self._get_pupil()
        self._set_aoi(0, 0, 0, 0)
        self._get_aoi()
        self._set_master_gain(1)
        self._set_black_level_offset(0)
        self._set_reference_plane(0)
        self._get_status()
        return self.device_status.value

    # def update(self):
    #     """Update the WFS and calculate values and RoC."""
    #     # if self.allow_auto_exposure.value == 1:
    #     #     self._take_spotfield_image_auto_exposure()
    #     # else:
    #     #     self._take_spotfield_image()
    #     i = 0
    #     while i < self.__maxtry:
    #         i+= 1
    #         self.log_wfs.info("Tried: %d times"%i)
    #         if self.allow_auto_exposure.value == 1:
    #             self._take_spotfield_image_auto_exposure()
    #         else:
    #             self._take_spotfield_image()
    #         status, value = self._get_status()
    #         # if value & 0x00000002:
    #         #     self.log_wfs.info("Power too high")
    #         # elif value & 0x00000004:
    #         #     self.log_wfs.info("Power too low")
    #         # elif value & 0x00000008:
    #         #     self.log_wfs.info("High ambient light")
    #         # error and retry
    #         if (value & 0x00000002 or value & 0x00000004 or value & 0x00000008) and self.__retry_exposure:
    #             continue
    #         else:
    #             break
    #
    #     # self._get_status()
    #     self._cut_image_noise_floor(180)
    #     if self.__update_spotfield:
    #         status, buf_ref, rows, cols = self._get_spotfield_image()
    #         if status != 0:
    #             raise RuntimeError(f"_get_spotfield_image failed: {status}")
    #
    #         # 4) 解析成“真实像素缓冲”的 numpy 视图（零拷贝）
    #         img = self._spotfield_numpy_view_from_ref(buf_ref, rows, cols)
    #         self.latest_image_view = img
    #     self._calc_spots_centroid_diameter_intensity()
    #     self._get_spot_centroids()
    #     self._calc_beam_centroid_diameter()
    #     self._calc_spot_to_reference_deviations()
    #     self._get_spot_deviations()
    #     self._zernike_lsf()
    #     self._calc_reconstructed_deviations()
    #     self._calc_wavefront(wavefront_type = 1, limit_to_pupil = 1)
    #     self._calc_wavefront_statistics()
    #     self._get_line_view()
    #
    #     self._calc_fourier_optometric()
    #     return self.roc_mm.value

    def update(self):
        """按官方截图对齐的测量流程：
        - 连续采图
        - 3 roll rolling average
        - Noise Cut = 180（或 self.intensity_limit.value）
        - 先算 beam centroid，再用其更新 pupil center（直径10mm）
        - 再做 deviations / zernike / wavefront / optometric
        """
        # ========= 1) 采图（带可选重试曝光） =========
        i = 0
        while i < self.__maxtry:
            i += 1
            self.log_wfs.info("Tried: %d times" % i)

            if self.allow_auto_exposure.value == 1:
                self._take_spotfield_image_auto_exposure()
            else:
                self._take_spotfield_image()

            status, value = self._get_status()

            # 仅在启用 retry_exposure 时，遇到功率过高/过低/环境光高时重试
            if (value & 0x00000002 or value & 0x00000004 or value & 0x00000008) and self.__retry_exposure:
                continue
            break

        # ========= 2) 官方 Image Averages = 3 roll =========
        # 第一次调用时 rolling_reset=1，后续 rolling_reset=0
        try:
            if not getattr(self, "_rolling_avg_initialized", False):
                self._average_image_rolling(average_count=3, rolling_reset=1)
                self._rolling_avg_initialized = True
            else:
                self._average_image_rolling(average_count=3, rolling_reset=0)
        except Exception as e:
            # 某些模式/状态下平均可能失败，不阻断主流程，但记日志
            self.log_wfs.warning(f"Rolling average skipped/failed: {e}")

        # ========= 3) Noise Cut Level =========
        # 官方截图是 180；如果你想走UI参数，就用 self.intensity_limit.value
        self._cut_image_noise_floor(int(getattr(self.intensity_limit, "value", 180)))

        # ========= 4) 如需更新 spotfield 图像（显示用） =========
        if self.__update_spotfield:
            status, buf_ref, rows, cols = self._get_spotfield_image()
            if status != 0:
                raise RuntimeError(f"_get_spotfield_image failed: {status}")
            img = self._spotfield_numpy_view_from_ref(buf_ref, rows, cols)

            #
            # # 把中间 10% 区域设为黑色
            # h, w = img.shape[:2]
            # center_h = int(h * 0.1)
            # center_w = int(w * 0.1)
            #
            # y1 = (h - center_h) // 2
            # y2 = y1 + center_h
            # x1 = (w - center_w) // 2
            # x2 = x1 + center_w
            #
            # img[y1:y2, x1:x2] = 0

            self.latest_image_view = img

        # ========= 5) 先算 spots / centroids =========
        self._calc_spots_centroid_diameter_intensity()
        self._get_spot_centroids()

        # ========= 6) 先算 beam centroid（官方勾选 Use Beam Centroid） =========
        self._calc_beam_centroid_diameter()

        # 用 beam centroid 更新 pupil center，直径固定 10mm（对齐官方截图）
        # pupil_diam_mm = 10.0
        # cx = float(self.beam_centroid_x_mm.value)
        # cy = float(self.beam_centroid_y_mm.value)
        #
        #
        #
        # self._set_pupil(cx, cy, pupil_diam_mm, pupil_diam_mm)
        # self._get_pupil()

        # ========= 7) deviations / zernike / wavefront =========
        self._calc_spot_to_reference_deviations()
        self._get_spot_deviations()

        self._zernike_lsf()
        self._calc_reconstructed_deviations()

        # 官方截图当前看起来在 “Measured” 视图，先用 0 对齐
        # 如果你要对齐官方的 Reconstructed 按钮显示，就改成 wavefront_type=1
        self._calc_wavefront(wavefront_type=1, limit_to_pupil=1)

        self._calc_wavefront_statistics()
        self._get_line_view()

        # ========= 8) Fourier / Optometric / RoC =========
        self._calc_fourier_optometric(self.zernike_orders.value, fourier_orders=6)

        return self.roc_mm.value


    def set_pupil(self, center_x, center_y, diameter_x, diameter_y):
        self._set_pupil(center_x, center_y, diameter_x, diameter_y)
        self._get_pupil()

    def set_auto_exposure(self):
        if self.allow_auto_exposure.value == 0:
            self.allow_auto_exposure.value = 1
        self._get_exposure_time()

    def set_exposure(self, time):
        if self.allow_auto_exposure.value == 1:
            self.allow_auto_exposure.value = 0
        self._get_exposure_time_range()
        self._set_exposure_time(time)
        self._get_exposure_time()

    def disconnect(self):
        """Disconnect from the WFS."""
        return self._close()

    def RoC(self):
        return self.roc_mm.value

    def Zernike(self):
        return self.array_zernike_um

    def FourierM(self):
        return self.fourier_m.value

    def FourierJ0(self):
        return self.fourier_j0.value

    def FourierJ45(self):
        return self.fourier_j45.value

    def Spotfield(self):
        return self.array_image_buffer

    def SpotfieldRows(self):
        return self.spotfield_rows.value

    def SpotfieldColumns(self):
        return self.spotfield_columns.value

    def Wavefront(self):
        return self.array_wavefront

    def SpotsX(self):
        return self.spots_x.value

    def SpotsY(self):
        return self.spots_y.value

    def LineMin(self):
        return self.array_line_min

    def LineMax(self):
        return self.array_line_max

class WFSThread(QThread):
    """Separate thread for WFS updating"""
    roc_ready = Signal(tuple)

    def __init__(self, parent=None, wfs=Device_Wfs()):
        super().__init__(parent)
        self.wfs = wfs

    def __del__(self):
        self.wait()

    def run(self):
        """Run and update on the WFS"""
        # roc = str(self.wfs.update())
        self.roc_ready.emit(self.wfs.update())

class WFSApp(Ui_Form):
    """
    main Gui
    """
    def __init__(self, parent = None, wfs = Device_Wfs()):
        # super(WFSApp, self).__init__(parent)
        super().__init__(self)


        self.wfs = wfs

        self.zernike_plot = pg.PlotWidget()
        # self.left_column.addWidget(self.zernike_plot)
        self.zernike_plot.setXRange(0, 66)
        self.zernike_plot_xrange = np.linspace(0.5, 65.5, 66)

        self.roc_plot = pg.PlotWidget()
        self.left_column.addWidget(self.roc_plot)
        self.roc_list = [0] * 100
        self.roc_list_X = [x for x in range(-100, 0)]

        self.line_view_plot = pg.PlotWidget()
        # self.left_column.addWidget(self.line_view_plot)

        self.wavefront_plot = Matplotlib3DWidget()
        # self.main_layout.addWidget(self.plot_widget, stretch= 2)

        self.show_area=QStackedLayout()
        self.show_area.addWidget(self.zernike_plot)
        self.show_area.addWidget(self.line_view_plot)
        self.show_area.addWidget(self.wavefront_plot)
        self.show_area.addWidget(self.imagelabel)

        self.rightpart=QVBoxLayout()
        self.rightpart.addLayout(self.show_area)
        self.rightpart.addLayout(self.show_option)

        self.zernike_btn.clicked.connect(self.on_zernike_btn_clicked)
        self.spotfield_btn.clicked.connect(self.on_spotfield_btn_clicked)
        self.wavefront_btn.clicked.connect(self.on_wavefront_btn_clicked)
        self.lineview_btn.clicked.connect(self.on_lineview_btn_clicked)

        self.main_layout.addLayout(self.rightpart)


        self.connect_btn.clicked.connect(self.on_connect_click)
        self.disconnect_btn.clicked.connect(self.on_disconnect_click)
        self.startcontinous_btn.clicked.connect(self.on_start_click)
        self.stopcontinous_btn.clicked.connect(self.on_stop_click)
        self.set_pupil_button.clicked.connect(self.on_set_pupil_click)
        self.set_autoExposure_btn.clicked.connect(self.on_set_autoexpo_click)
        self.set_exposure_btn.clicked.connect(self.on_set_expo_click)
        # self.singlemea_btn.clicked.connect(self.on_single_click)

        self.retry_box.checkStateChanged.connect(self.on_retry_box_checkStateChanged)
        self.image_box.checkStateChanged.connect(self.on_image_box_checkStateChanged)
        # self.single_box.checkStateChanged.connect(self.on_single_box_checkStateChanged)

        self.running = False
        self.wfs_thread = WFSThread(wfs=self.wfs)
        self.wfs_thread.roc_ready.connect(self.on_wfs_thread_update)
        self.wfs_thread.finished.connect(self.on_wfs_thread_finished)


    def closeEvent(self, event):
        """

        Args:
            event:
        """
        self.running = False
        self.wfs_thread.wait()
        self.wfs.disconnect()
        event.accept()

    def on_wfs_thread_update(self):
        """Update the GUI when the WFS Thread updates

        Args:
            roc (str): Radius of Curvature in mm
        """
        self.text_brower.append(str(self.wfs.RoC()))
        self.text_brower.append(f"M0 : {self.wfs.FourierM()} \n J0 : {self.wfs.FourierJ0()} \n "
                                f"J45 : {self.wfs.FourierJ45()} \n")
        self.plot_zernike_coefficients()
        self.plot_roc()
        self.plot_line_view()
        self.plot_wavefront()
        if self.wfs.UpdateSpotfield():
            self.show_image()

    def on_wfs_thread_finished(self):
        """Restart WFS Thread when finished"""
        if self.running and not self.single_box.isChecked():
            self.wfs_thread.start()


    def on_connect_click(self):
        """Connect to the WFS"""
        self.wfs.connect()
        self.wfs.config()
        self.disconnect_btn.setEnabled(True)
        self.startcontinous_btn.setEnabled(True)
        # self.singlemea_btn.setEnabled(True)
        self.connect_btn.setEnabled(False)


    def on_disconnect_click(self):
        """Disconnect from the WFS"""
        self.on_stop_click()
        self.wfs_thread.wait()
        if self.wfs.disconnect() == 0:
            self.connect_btn.setEnabled(True)
            self.disconnect_btn.setEnabled(False)
            self.startcontinous_btn.setEnabled(False)
            self.stopcontinous_btn.setEnabled(False)
            # self.singlemea_btn.setEnabled(False)


    def on_start_click(self):
        """Start the thread to update the WFS"""
        if self.wfs.instrument_handle.value != 0:
            self.running = True
            self.wfs_thread.start()
            if not self.single_box.isChecked():
                self.stopcontinous_btn.setEnabled(True)
                self.startcontinous_btn.setEnabled(False)
            # self.singlemea_btn.setEnabled(False)

    def on_stop_click(self):
        """Stop the thread to update the WFS"""
        self.running = False
        self.startcontinous_btn.setEnabled(True)
        self.stopcontinous_btn.setEnabled(False)
        # self.singlemea_btn.setEnabled(True)

    def on_retry_box_checkStateChanged(self,state):
        if state == Qt.CheckState.Checked:
            self.wfs.setRetryExposure(True)
        else:
            self.wfs.setRetryExposure(False)

    def on_image_box_checkStateChanged(self,state):
        if state == Qt.CheckState.Checked:
            self.wfs.setUpdateSpotfield(True)
        else:
            self.wfs.setUpdateSpotfield(False)

    def on_set_pupil_click(self):
        if self.wfs.instrument_handle.value != 0:
            self.wfs.set_pupil(self.set_pupil_center_x.value(), self.set_pupil_center_y.value(),
                                    self.set_pupil_diameter_x.value(), self.set_pupil_diameter_y.value())

    def on_set_autoexpo_click(self):
        if self.wfs.instrument_handle.value != 0:
            self.wfs.set_auto_exposure()

    def on_set_expo_click(self):
        if self.wfs.instrument_handle.value != 0:
            self.wfs.set_exposure(self.set_exposure_time.value())
            self.set_exposure_time.setValue(self.wfs.exposure_time_actual.value)






    def on_zernike_btn_clicked(self):
        self.show_area.setCurrentWidget(self.zernike_plot)

    def on_spotfield_btn_clicked(self):
        self.show_area.setCurrentWidget(self.imagelabel)

    def on_wavefront_btn_clicked(self):
        self.show_area.setCurrentWidget(self.wavefront_plot)

    def on_lineview_btn_clicked(self):
        self.show_area.setCurrentWidget(self.line_view_plot)


    def plot_line_view(self):
        """改进的线视图绘图"""
        # line_min = np.ctypeslib.as_array(self.wfs.array_line_min)
        # line_max = np.ctypeslib.as_array(self.wfs.array_line_max)
        # line_min = self.wfs.array_line_min
        # line_max = self.wfs.array_line_max
        self.line_view_plot.clear()
        self.line_view_plot.plot(y=self.wfs.LineMin(), pen=pg.mkPen(color='b', width=2, style=QtCore.Qt.DashLine),
                                 name="Min Line")
        self.line_view_plot.plot(y=self.wfs.LineMax(), pen=pg.mkPen(color='g', width=2), name="Max Line")
        self.line_view_plot.setTitle("Line View (Min & Max)")
        self.line_view_plot.setLabel('bottom', "Pixel Index")
        self.line_view_plot.setLabel('left', "Intensity")
        self.line_view_plot.showGrid(x=True, y=True)
        self.line_view_plot.addLegend()



    def plot_wavefront(self):
        z = np.ctypeslib.as_array(self.wfs.Wavefront())[:self.wfs.SpotsY(), :self.wfs.SpotsX()]
        self.wavefront_plot.plot_wavefront(z)

    def plot_roc(self):
        """改进的 RoC 曲线图"""
        self.roc_list.pop(0)
        self.roc_list.append(self.wfs.RoC())
        self.roc_plot.clear()
        self.roc_plot.plot(x=self.roc_list_X, y=self.roc_list, pen=pg.mkPen(color='r', width=2))
        self.roc_plot.setTitle("Radius of Curvature (RoC)")
        self.roc_plot.setLabel('bottom', "Measurement Index")
        self.roc_plot.setLabel('left', "RoC (mm)")
        self.roc_plot.showGrid(x=True, y=True)

    def plot_zernike_coefficients(self):
        """改进的 Zernike 系数条形图"""
        # z = np.ctypeslib.as_array(self.wfs.Zernike())
        z=self.wfs.Zernike()
        self.zernike_plot.clear()
        bar_graph = pg.BarGraphItem(x=self.zernike_plot_xrange, height=z[0:66], width=0.8,
                                    brush=pg.mkBrush(0, 0, 255, 150), pen=pg.mkPen('w'))
        self.zernike_plot.addItem(bar_graph)
        self.zernike_plot.setTitle("Zernike Coefficients")
        self.zernike_plot.setLabel('bottom', "Coefficient Index")
        self.zernike_plot.setLabel('left', "Amplitude (um)")
        self.zernike_plot.showGrid(x=True, y=True)

    def show_image(self):

        """
                显示 wfs.latest_image_view（来自 _get_spotfield_image 的零拷贝视图）。
                支持 MONO8 / MONO16。
                """
        # 1) 取到最新图像视图
        if self.wfs.latest_image_view is None:
            return
        img = self.wfs.latest_image_view
        rows, cols = img.shape[0], img.shape[1]

        # 2) 根据 dtype 选择 QImage 格式
        if img.dtype == np.uint8:
            bytes_per_line = cols  # 8位：每行字节数 = 列数
            qimage = QImage(img.data, cols, rows, bytes_per_line, QImage.Format_Grayscale8)
        elif img.dtype == np.uint16:
            bytes_per_line = cols * 2  # 16位：每行字节数 = 列数 * 2
            # 需要 PySide6 支持 Grayscale16
            qimage = QImage(img.data, cols, rows, bytes_per_line, QImage.Format_Grayscale16)
        else:
            # 不期望的类型，简单转成 8 位显示
            img8 = np.clip(img, 0, 255).astype(np.uint8)
            bytes_per_line = cols
            qimage = QImage(img8.data, cols, rows, bytes_per_line, QImage.Format_Grayscale8)

        # 3) 显示到 QLabel
        pixmap = QPixmap.fromImage(qimage)
        scaled_pix = pixmap.scaled(
            self.imagelabel.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )
        self.imagelabel.setPixmap(scaled_pix)


def main(wfs):
    """Main running function

    Args:
        wfs:
    """
    app = QApplication(sys.argv)
    form = WFSApp(wfs=wfs)
    form.show()
    exit_code = app.exec()
    # Add final cleanup here
    print(f'Process unfinished with exit code {exit_code}')  # BUG PySide2 will not correctly call sys.exit()
    sys.exit(exit_code)

if __name__ == '__main__':
    _wfs = Device_Wfs()
    main(_wfs)