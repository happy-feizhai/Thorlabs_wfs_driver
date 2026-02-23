import sys
from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QVBoxLayout, QHBoxLayout, QCheckBox, QRadioButton
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtWidgets import QAbstractSpinBox




class Ui_Form(QWidget):
    def __init__(self,parent=None):
        super().__init__()
        self.main_layout = QHBoxLayout()

        # ===== 左列布局 =====
        self.left_column = QVBoxLayout()

        self.btn_layout1 = QHBoxLayout()
        self.btn_layout2 = QHBoxLayout()
        self.btn_layout3 = QHBoxLayout()
        self.show_option= QHBoxLayout()
        self.set_pupil_layout1 = QHBoxLayout()
        self.set_pupil_layout2 = QHBoxLayout()
        self.set_pupil_layout3 = QVBoxLayout()
        self.set_pupil_layout4 = QVBoxLayout()
        self.set_pupil_layout5 = QVBoxLayout()
        self.set_pupil_layout6 = QVBoxLayout()
        self.set_exposure_layout = QHBoxLayout()


        self.connect_btn = QPushButton("connect")
        self.disconnect_btn = QPushButton("disconnect")
        self.startcontinous_btn = QPushButton("start")
        self.stopcontinous_btn = QPushButton("stop")
        self.single_box=QCheckBox("single")
        self.retry_box=QCheckBox("retry")
        self.image_box=QCheckBox("image")

        self.set_pupil_button = QPushButton("set pupil")
        self.set_pupil_center_x = QtWidgets.QDoubleSpinBox()
        self.set_pupil_center_y = QtWidgets.QDoubleSpinBox()
        self.set_pupil_diameter_x = QtWidgets.QDoubleSpinBox()
        self.set_pupil_diameter_y = QtWidgets.QDoubleSpinBox()
        self.label_pupil_center_x = QtWidgets.QLabel("center_x:")
        self.label_pupil_center_y = QtWidgets.QLabel("center_y:")
        self.label_pupil_diameter_x = QtWidgets.QLabel("diameter_x:")
        self.label_pupil_diameter_y = QtWidgets.QLabel("diameter_y:")
        self.set_pupil_center_x.setRange(-5, 5)
        self.set_pupil_center_y.setRange(-5, 5)
        self.set_pupil_diameter_x.setRange(0.1, 5.4)
        self.set_pupil_diameter_y.setRange(0.1, 5.4)
        self.set_pupil_center_x.setStepType(QAbstractSpinBox.AdaptiveDecimalStepType)
        self.set_pupil_center_y.setStepType(QAbstractSpinBox.AdaptiveDecimalStepType)
        self.set_pupil_diameter_x.setStepType(QAbstractSpinBox.AdaptiveDecimalStepType)
        self.set_pupil_diameter_y.setStepType(QAbstractSpinBox.AdaptiveDecimalStepType)
        self.set_pupil_diameter_x.setValue(5.4)
        self.set_pupil_diameter_y.setValue(5.4)


        self.set_autoExposure_btn = QPushButton("auto exposure")
        self.set_exposure_btn  = QPushButton("set exposure time")
        self.set_exposure_time  = QtWidgets.QDoubleSpinBox()
        self.set_exposure_time.setRange(0.01, 699)
        self.set_exposure_time.setStepType(QAbstractSpinBox.AdaptiveDecimalStepType)
        self.set_exposure_time.setValue(0.05)


        # self.singlemea_btn = QPushButton("single measurement")

        self.spotfield_btn = QRadioButton("spotfield", parent)
        self.zernike_btn = QRadioButton("zernike", parent)
        self.wavefront_btn = QRadioButton("wavefront", parent)
        self.lineview_btn = QRadioButton("lineview", parent)

        self.text_brower = QtWidgets.QTextBrowser()
        self.imagelabel = QtWidgets.QLabel()



        # 初始化UI
        self.initUI()

    def initUI(self):

        self.disconnect_btn.setEnabled(False)
        self.startcontinous_btn.setEnabled(False)
        self.stopcontinous_btn.setEnabled(False)
        # self.singlemea_btn.setEnabled(False)

        self.btn_layout1.addWidget(self.connect_btn)
        self.btn_layout1.addWidget(self.disconnect_btn)
        self.btn_layout2.addWidget(self.startcontinous_btn)
        self.btn_layout2.addWidget(self.stopcontinous_btn)
        self.btn_layout3.addWidget(self.single_box)
        self.btn_layout3.addWidget(self.retry_box)
        self.btn_layout3.addWidget(self.image_box)
        self.set_pupil_layout3.addWidget(self.label_pupil_center_x)
        self.set_pupil_layout3.addWidget(self.set_pupil_center_x)
        self.set_pupil_layout4.addWidget(self.label_pupil_center_y)
        self.set_pupil_layout4.addWidget(self.set_pupil_center_y)
        self.set_pupil_layout5.addWidget(self.label_pupil_diameter_x)
        self.set_pupil_layout5.addWidget(self.set_pupil_diameter_x)
        self.set_pupil_layout6.addWidget(self.label_pupil_diameter_y)
        self.set_pupil_layout6.addWidget(self.set_pupil_diameter_y)
        self.set_pupil_layout2.addLayout(self.set_pupil_layout3)
        self.set_pupil_layout2.addLayout(self.set_pupil_layout4)
        self.set_pupil_layout2.addLayout(self.set_pupil_layout5)
        self.set_pupil_layout2.addLayout(self.set_pupil_layout6)
        self.set_pupil_layout1.addWidget(self.set_pupil_button)
        self.set_pupil_layout1.addLayout(self.set_pupil_layout2)
        self.set_exposure_layout.addWidget(self.set_autoExposure_btn)
        self.set_exposure_layout.addWidget(self.set_exposure_btn)
        self.set_exposure_layout.addWidget(self.set_exposure_time)
        self.left_column.addLayout(self.btn_layout1)
        self.left_column.addLayout(self.btn_layout2)
        self.left_column.addLayout(self.btn_layout3)
        self.left_column.addLayout(self.set_pupil_layout1)
        self.left_column.addLayout(self.set_exposure_layout)

        self.show_option.addWidget(self.spotfield_btn)
        self.show_option.addWidget(self.zernike_btn)
        self.show_option.addWidget(self.wavefront_btn)
        self.show_option.addWidget(self.lineview_btn)

        self.left_column.addWidget(self.text_brower)

        self.main_layout.addLayout(self.left_column, stretch= 1)
        # self.main_layout.addWidget(self.imagelabel, stretch= 2)

        self.setLayout(self.main_layout)

        # 窗口设置
        self.setWindowTitle("WFS")
        self.resize(1200, 800)



