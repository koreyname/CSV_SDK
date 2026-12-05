"""Read-only RGB/Depth display. Raw depth arrays and sensor stamps are retained."""
from pathlib import Path

import numpy as np
from PyQt5.QtCore import Qt, QRectF, pyqtSignal
from PyQt5.QtGui import QColor, QImage, QPainter
from PyQt5.QtWidgets import (QDialog, QDoubleSpinBox, QFileDialog, QFrame, QHBoxLayout,
                            QLabel, QPushButton, QVBoxLayout, QWidget)


class ImageCanvas(QWidget):
    pixel_hover = pyqtSignal(int, int)

    def __init__(self, placeholder, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumSize(240, 180)
        self.image = QImage()
        self.placeholder = placeholder
        self.target = QRectF()

    def set_pixels(self, pixels):
        data = np.ascontiguousarray(pixels)
        self.image = QImage(data.data, data.shape[1], data.shape[0], data.strides[0], QImage.Format_RGB888).copy()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor('#09111f'))
        if self.image.isNull():
            painter.setPen(QColor('#8190a5'))
            painter.drawText(self.rect(), Qt.AlignCenter, self.placeholder)
            return
        scale = min(self.width() / self.image.width(), self.height() / self.image.height())
        w, h = self.image.width() * scale, self.image.height() * scale
        self.target = QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawImage(self.target, self.image)

    def mouseMoveEvent(self, event):
        if self.target.contains(event.pos()) and not self.image.isNull():
            x = int((event.x() - self.target.x()) * self.image.width() / self.target.width())
            y = int((event.y() - self.target.y()) * self.image.height() / self.target.height())
            self.pixel_hover.emit(x, y)
        else:
            self.pixel_hover.emit(-1, -1)


class CameraViewer(QDialog):
    closed = pyqtSignal()
    def __init__(self, backend, config, parent=None):
        super().__init__(parent)
        self.backend = backend
        self.setWindowTitle(backend.config['camera']['name'] + ' · RGB-D 实时测试')
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(1320, 650)
        self.cache = {}
        self.is_closing = False
        self.canvases, self.labels = {}, {}
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel('RGB-D 实时预览'))
        top.addStretch()
        top.addWidget(QLabel('深度显示范围（米）'))
        self.low, self.high = QDoubleSpinBox(), QDoubleSpinBox()
        for widget, value in ((self.low, config['depth_min']), (self.high, config['depth_max'])):
            widget.setRange(0, 100)
            widget.setDecimals(2)
            widget.setSingleStep(.1)
            widget.setValue(value)
            top.addWidget(widget)
            widget.valueChanged.connect(self.range_changed)
        save = QPushButton('保存 RGB / 原始深度')
        save.clicked.connect(self.save_images)
        top.addWidget(save)
        root.addLayout(top)
        images = QHBoxLayout()
        for key, title in (('rgb', 'RGB · 彩色图像'), ('depth', 'Depth · 伪彩色深度')):
            box = QFrame()
            box.setObjectName('card')
            layout = QVBoxLayout(box)
            layout.addWidget(QLabel(title))
            canvas = ImageCanvas('等待 ' + key.upper() + ' 有效图像')
            self.canvases[key] = canvas
            layout.addWidget(canvas, 1)
            self.labels[key] = QLabel('分辨率 —  ·  接收频率 —  ·  消息时间戳 —')
            self.labels[key].setWordWrap(True)
            layout.addWidget(self.labels[key])
            images.addWidget(box, 1)
        root.addLayout(images, 1)
        self.depth_value = QLabel('移动鼠标到深度图上，查看像素位置与实际深度（米）。无效像素显示黑色。')
        root.addWidget(self.depth_value)
        self.canvases['depth'].pixel_hover.connect(self.hover)
        self.backend.images_ready.connect(self.set_images)
        self.backend.submit('viewer', True)

    def range_changed(self):
        if self.high.value() > self.low.value():
            self.backend.submit('depth_range', [self.low.value(), self.high.value()])
            self.depth_value.setText('显示范围已调整；原始深度数据保持原样。')
        else:
            self.depth_value.setText('深度上限必须大于下限。')

    def set_images(self, images):
        self.cache = images
        for key, item in images.items():
            self.canvases[key].set_pixels(item['rgb'])

    def update_status(self, streams):
        for key in self.labels:
            data = streams[key]
            extra = (' · 有效深度 %.1f%%' % (100 * self.cache[key]['valid_fraction'])) if key == 'depth' and key in self.cache else ''
            self.labels[key].setText('%d × %d · %.2f Hz · stamp %s%s%s' %
                (data['width'], data['height'], data['hz'], data['stamp'], extra,
                 ' · 数据已超时' if data['age'] > 3 else ''))

    def hover(self, x, y):
        if 'depth' not in self.cache:
            return
        meters = self.cache['depth']['meters']
        if not (0 <= x < meters.shape[1] and 0 <= y < meters.shape[0]):
            self.depth_value.setText('鼠标位于图像范围之外')
            return
        value = float(meters[y, x])
        self.depth_value.setText('像素 (%d, %d) · %s' % (x, y, ('%.4f 米' % value) if np.isfinite(value) and value > 0 else '无效深度'))

    def save_images(self):
        directory = QFileDialog.getExistingDirectory(self, '保存 RGB 与原始深度', str(Path.home() / 'Pictures'))
        if directory:
            self.backend.submit('save_images', directory)

    def closeEvent(self, event):
        if not self.is_closing:
            self.is_closing = True
            self.backend.submit('viewer', False)
            self.backend.images_ready.disconnect(self.set_images)
            self.closed.emit()
        super().closeEvent(event)
