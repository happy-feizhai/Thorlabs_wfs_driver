import sys
from PySide6.QtWidgets import QApplication, QWidget, QPushButton, QVBoxLayout, QHBoxLayout
import pyqtgraph as pg




class WFS_window(QWidget):
    def __init__(self):
        super().__init__()
        # 初始化UI
        self.initUI()

    def initUI(self):
        # 创建垂直布局
        main_layout = QHBoxLayout()

        # ===== 左列布局 =====
        left_column = QVBoxLayout()

        # 添加4个按钮
        self.btn1 = QPushButton("按钮1")
        self.btn2 = QPushButton("按钮2")
        self.btn3 = QPushButton("按钮3")
        self.btn4 = QPushButton("按钮4")

        left_column.addWidget(self.btn1)
        left_column.addWidget(self.btn2)
        left_column.addWidget(self.btn3)
        left_column.addWidget(self.btn4)

        # 添加3个绘图部件
        self.plot1 = pg.PlotWidget()
        self.plot2 = pg.PlotWidget()
        self.plot3 = pg.PlotWidget()

        left_column.addWidget(self.plot1)
        left_column.addWidget(self.plot2)
        left_column.addWidget(self.plot3)

        # ===== 中间列布局 =====
        self.center_plot = pg.PlotWidget()

        # ===== 右边列布局 =====
        self.right_plot = pg.PlotWidget()

        # 将三列添加到主布局
        main_layout.addLayout(left_column, stretch=2)  # 左列占2份宽度
        main_layout.addWidget(self.center_plot, stretch=3)  # 中间占3份
        main_layout.addWidget(self.right_plot, stretch=3)  # 右边占3份

        self.setLayout(main_layout)

        # 窗口设置
        self.setWindowTitle("三列布局窗口")
        self.resize(1200, 800)



if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = WFS_window()
    window.show()
    sys.exit(app.exec())
