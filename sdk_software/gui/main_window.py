import datetime
import copy
import html
from pathlib import Path
import shutil

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont, QIcon
from PyQt5.QtWidgets import (QApplication, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QComboBox, QLabel, QMainWindow, QMessageBox, QPushButton, QScrollArea, QSplitter, QTextEdit,
    QVBoxLayout, QWidget)

from core.config_manager import ROOT
from core.camera_profiles import CAMERA_MODELS
from core.device_manager import COLORS
from core.ros_manager import RosManager
from .camera_viewer import CameraViewer
from .settings_window import SettingsWindow

STYLE = '''
QWidget { background: #101827; color: #dae5f4; font-family: "Noto Sans CJK SC", "DejaVu Sans"; font-size: 13px; }
QMainWindow, QDialog { background: #101827; }
QFrame#card { background: #192437; border: 1px solid #2a3951; border-radius: 13px; }
QFrame#card QLabel { background: transparent; border: none; }
QLabel#muted { color: #91a2bc; font-size: 12px; }
QLabel#title { font-size: 26px; font-weight: 700; color: #f2f7ff; }
QLabel#cardTitle { font-size: 19px; font-weight: 650; }
QPushButton { background: #26364f; border: 1px solid #3a4c69; padding: 9px 15px; border-radius: 7px; }
QPushButton:hover { background: #354c6e; border-color: #5a7ba7; }
QPushButton:disabled { color: #65748b; background: #202c3f; border-color: #2a3951; }
QPushButton#primary { background: #2979e8; border-color: #3a8aff; color: white; font-weight: 600; }
QPushButton#primary:hover { background: #368cff; }
QPushButton#primary:disabled { background: #203550; border-color: #2a466a; color: #6e8bae; }
QPushButton#danger { color: #ffadb4; }
QTextEdit, QPlainTextEdit { background: #0c1422; border: 1px solid #2a3951; border-radius: 6px; padding: 7px; font-family: monospace; }
QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox { background: #0f1b2d; border: 1px solid #3a4c69; border-radius: 5px; padding: 7px; selection-background-color: #2979e8; }
QComboBox QAbstractItemView { background: #192437; color: #dae5f4; selection-background-color: #2979e8; }
QTabWidget::pane { border: 1px solid #2a3951; }
QTabBar::tab { background: #192437; padding: 9px; }
QTabBar::tab:selected { background: #2d4566; }
QScrollArea { border: none; }
QScrollBar:vertical { background: #152033; width: 10px; }
QScrollBar::handle:vertical { background: #3a4c69; min-height: 20px; border-radius: 5px; }
QSplitter::handle { background: #101827; height: 9px; }
QToolTip { background: #26364f; color: #f2f7ff; border: 1px solid #5a7ba7; }
'''


def button(text, callback, kind=''):
    result = QPushButton(text)
    result.setObjectName(kind)
    result.clicked.connect(callback)
    return result


class DeviceCard(QFrame):
    def __init__(self, name, subtitle, connect, disconnect, test, fields):
        super().__init__()
        self.setObjectName('card')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        self.title = QLabel(name)
        self.title.setObjectName('cardTitle')
        layout.addWidget(self.title)
        description = QLabel(subtitle)
        description.setObjectName('muted')
        layout.addWidget(description)
        self.state = QLabel('● 未连接')
        self.state.setWordWrap(True)
        layout.addWidget(self.state)
        self.owner = QLabel('管理方式：—')
        self.owner.setObjectName('muted')
        layout.addWidget(self.owner)
        grid = QGridLayout()
        grid.setVerticalSpacing(10)
        self.values = {}
        for i, (key, label) in enumerate(fields):
            caption = QLabel(label)
            caption.setObjectName('muted')
            grid.addWidget(caption, i, 0)
            value = QLabel('—')
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            value.setWordWrap(True)
            grid.addWidget(value, i, 1)
            self.values[key] = value
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid, 1)
        controls = QHBoxLayout()
        self.connect_button = button('连接设备', connect, 'primary')
        self.disconnect_button = button('断开设备', disconnect)
        self.test_button = button('测试连接', test)
        for widget in (self.connect_button, self.disconnect_button, self.test_button):
            controls.addWidget(widget)
        # Keep connect/disconnect visible above the scrollable stream details.
        layout.insertLayout(4, controls)

    def set_state(self, state, process_running):
        self.state.setText('● ' + state['text'])
        self.state.setStyleSheet('color: %s;' % COLORS[state['state']])
        self.owner.setText('管理方式：' + state['owner'])
        self.connect_button.setEnabled(state['state'] not in ('connecting', 'connected') and not process_running)
        self.disconnect_button.setEnabled(state['state'] != 'disconnected' or process_running)


class MainWindow(QMainWindow):
    def __init__(self, config_manager, simulation=False):
        super().__init__()
        self.config_manager = config_manager
        self.config = config_manager.data
        self.camera_view = None
        self.closing = False
        self.shutdown_complete = False
        self.camera_switch_pending = False
        self.backend = RosManager(self.config, simulation)
        self.setWindowTitle('Korey ROS SDK · 传感器管理')
        self.setWindowIcon(QIcon(str(ROOT / 'packaging/icons/korey-ros-sdk.svg')))
        self.resize(1280, 980)
        self.setMinimumSize(930, 680)
        self.setStyleSheet(STYLE)
        outer = QWidget()
        self.setCentralWidget(outer)
        layout = QVBoxLayout(outer)
        layout.setContentsMargins(28, 22, 28, 18)
        layout.setSpacing(18)
        header = QHBoxLayout()
        branding = QVBoxLayout()
        title = QLabel('Korey ROS SDK')
        title.setObjectName('title')
        branding.addWidget(title)
        subtitle = QLabel('传感器管理工作台  /  ROS Noetic  ·  v1.1.0  ·  by korey' + ('  ·  模拟数据' if simulation else ''))
        subtitle.setObjectName('muted')
        branding.addWidget(subtitle)
        header.addLayout(branding)
        header.addStretch()
        header.addWidget(button('设置', self.open_settings))
        layout.addLayout(header)
        self.banner = QLabel('模拟测试模式：当前数据来自合成 ROS 消息，不代表真实设备连接。' if simulation else '连接依据持续有效消息判断；外部驱动将复用并标注管理方式。')
        self.banner.setWordWrap(True)
        self.banner.setObjectName('muted')
        layout.addWidget(self.banner)
        system = QFrame()
        system.setObjectName('card')
        syslayout = QVBoxLayout(system)
        syslayout.setContentsMargins(20, 16, 20, 16)
        self.system_labels = {}
        states = QHBoxLayout()
        for key, caption in [('version', '版本'), ('master', 'ROS Master'), ('environment', 'ROS 环境'),
                             ('camera', '相机'), ('lidar', '雷达'), ('imu', 'IMU')]:
            item = QLabel(caption + '\n—')
            item.setWordWrap(True)
            states.addWidget(item, 1)
            self.system_labels[key] = item
        syslayout.addLayout(states)
        actions = QHBoxLayout()
        self.connect_all_button = button('一键连接全部设备', lambda: self.backend.submit('connect_all'), 'primary')
        actions.addWidget(self.connect_all_button)
        actions.addWidget(button('一键断开全部设备', lambda: self.backend.submit('disconnect_all'), 'danger'))
        actions.addStretch()
        actions.addWidget(button('刷新 / 诊断', lambda: self.backend.submit('refresh')))
        syslayout.addLayout(actions)
        layout.addWidget(system)
        splitter = QSplitter(Qt.Vertical)
        cards_widget = QWidget()
        cards = QHBoxLayout(cards_widget)
        cards.setContentsMargins(0, 0, 0, 0)
        cards.setSpacing(18)
        self.camera_card = DeviceCard(self.config['camera']['name'], 'RGB-D 相机  ·  原始参数 / 原始时间戳',
            lambda: self.backend.submit('connect', 'camera'), lambda: self.backend.submit('disconnect', 'camera'),
            self.open_camera, [('rgb_status', 'RGB 发布'), ('depth_status', 'Depth 发布'),
            ('target', '目标帧率'), ('rgb_hz', 'RGB 实际接收频率'), ('depth_hz', 'Depth 实际接收频率'),
            ('rgb_size', 'RGB 分辨率'), ('depth_size', 'Depth 分辨率'), ('info', '内参消息'),
            ('stamp', 'RGB / Depth 消息时间戳'), ('received', '最近接收（主机时间）')])
        self.camera_card.connect_button.setText('连接相机')
        self.camera_card.disconnect_button.setText('断开相机')
        self.camera_card.test_button.setText('测试相机连接')
        camera_choice = QHBoxLayout()
        camera_choice.addWidget(QLabel('相机型号'))
        self.camera_selector = QComboBox()
        self.camera_selector.setObjectName('cameraModel')
        for model, preset in CAMERA_MODELS.items():
            self.camera_selector.addItem(preset['name'], model)
        self.camera_selector.setCurrentIndex(self.camera_selector.findData(self.config['camera']['model']))
        self.camera_selector.setToolTip('先断开相机，再切换型号' if not simulation else '模拟模式使用启动时选择的相机型号')
        self.camera_selector.currentIndexChanged.connect(self.change_camera)
        camera_choice.addWidget(self.camera_selector, 1)
        self.camera_card.layout().insertLayout(2, camera_choice)
        self.lidar_card = DeviceCard('Livox MID-360S', 'LiDAR + IMU  ·  保留原始 CustomMsg',
            lambda: self.backend.submit('connect', 'lidar'), lambda: self.backend.submit('disconnect', 'lidar'),
            lambda: self.backend.submit('test_lidar'), [('lidar_status', '点云发布'), ('imu_status', 'IMU 发布'),
            ('target', '目标发布频率'), ('lidar_hz', '点云实际接收频率'), ('imu_hz', 'IMU 实际接收频率'),
            ('points', '每帧点数'), ('type', '当前点云消息类型'), ('frame', '点云坐标系'),
            ('stamp', '点云 / IMU 消息时间戳'), ('received', '最近接收（主机时间）')])
        self.lidar_card.connect_button.setText('连接 LiDAR')
        self.lidar_card.disconnect_button.setText('断开 LiDAR')
        self.lidar_card.test_button.setText('测试 LiDAR 连接')
        cards.addWidget(self.camera_card, 1)
        cards.addWidget(self.lidar_card, 1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(cards_widget)
        splitter.addWidget(scroll)
        logbox = QFrame()
        logbox.setObjectName('card')
        logs = QVBoxLayout(logbox)
        logtop = QHBoxLayout()
        logtop.addWidget(QLabel('运行日志'))
        logtop.addStretch()
        logtop.addWidget(button('清空显示', self.clear_log))
        logtop.addWidget(button('导出日志', self.export_log))
        logs.addLayout(logtop)
        self.log_widget = QTextEdit()
        self.log_widget.setReadOnly(True)
        self.log_widget.document().setMaximumBlockCount(2000)
        logs.addWidget(self.log_widget)
        splitter.addWidget(logbox)
        splitter.setSizes([570, 200])
        layout.addWidget(splitter, 1)
        self.footer = QLabel('正在检查 ROS 环境与现有驱动…')
        self.footer.setObjectName('muted')
        self.footer.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.footer)
        self.backend.log_line.connect(self.add_log)
        self.backend.status.connect(self.refresh)
        self.backend.device_detached.connect(self.detached)
        self.backend.camera_changed.connect(self.camera_selected)
        self.backend.shutdown_done.connect(self.finished_shutdown)
        if config_manager.warning:
            self.add_log('WARN', config_manager.warning)
        self.backend.start()

    def change_camera(self, index):
        model = self.camera_selector.itemData(index)
        if model == self.config['camera']['model']:
            return
        try:
            selection = self.config_manager.camera_selection(model, self.config)
        except Exception as exc:
            self.add_log('ERROR', '无法选择相机：' + str(exc))
            self.camera_selector.blockSignals(True)
            self.camera_selector.setCurrentIndex(self.camera_selector.findData(self.config['camera']['model']))
            self.camera_selector.blockSignals(False)
            return
        self.camera_switch_pending = True
        self.camera_selector.setEnabled(False)
        self.camera_card.connect_button.setEnabled(False)
        self.backend.submit('select_camera', selection)

    def camera_selected(self, selection):
        self.camera_switch_pending = False
        self.camera_selector.blockSignals(True)
        self.camera_selector.setCurrentIndex(self.camera_selector.findData(selection['camera']['model']))
        self.camera_selector.blockSignals(False)
        if selection['accepted']:
            data = copy.deepcopy(self.config_manager.data)
            data['camera'] = copy.deepcopy(selection['camera'])
            data['camera_profiles'] = copy.deepcopy(selection['camera_profiles'])
            try:
                self.config_manager.save(data)
            except (OSError, ValueError) as exc:
                self.add_log('WARN', '本次相机选择已生效，但无法保存：' + str(exc))

    def clear_log(self):
        self.log_widget.clear()

    def add_log(self, level, message):
        color = {'INFO': '#a9b9d0', 'WARN': '#f4b45f', 'ERROR': '#fa737d'}[level]
        self.log_widget.append('<span style="color:%s">%s</span>' % (color, html.escape(message)))

    def export_log(self):
        path, _ = QFileDialog.getSaveFileName(self, '导出日志', str(Path.home() / 'korey-ros-sdk.log'), '日志 (*.log)')
        if path:
            # File copy is queued to the same worker as other disk operations.
            self.backend.submit('export_log', path)

    @staticmethod
    def received(data):
        return datetime.datetime.fromtimestamp(data['received']).strftime('%H:%M:%S.%f')[:-3] if data['received'] else '—'

    def refresh(self, snapshot):
        if self.closing:
            return
        streams, states = snapshot['streams'], snapshot['devices']
        self.camera_card.title.setText(self.config['camera']['name'])
        self.camera_selector.setEnabled(not self.backend.simulation and not self.camera_switch_pending
                                        and states['camera']['state'] == 'disconnected' and 'camera' not in snapshot['processes'])
        self.system_labels['version'].setText('版本\n1.1.0')
        self.system_labels['master'].setText('ROS Master\n' + ('在线 · ' + snapshot['master_owner'] if snapshot['master'] else '不可用'))
        self.system_labels['master'].setStyleSheet('color:' + ('#37ce9a' if snapshot['master'] else '#fa737d'))
        self.system_labels['environment'].setText('ROS 环境\n' + ('Noetic 就绪' if snapshot['environment'] else '等待初始化'))
        for key, card in (('camera', self.camera_card), ('lidar', self.lidar_card)):
            state = states[key]
            card.set_state(state, key in snapshot['processes'])
            if key == 'camera' and self.camera_switch_pending:
                card.connect_button.setEnabled(False)
            text = {'disconnected': '未连接', 'connecting': '正在连接', 'connected': '连接成功', 'partial': '数据异常', 'failed': '连接失败 / 丢失'}[state['state']]
            self.system_labels[key].setText(('相机' if key == 'camera' else '雷达') + '\n' + text)
            self.system_labels[key].setStyleSheet('color:' + COLORS[state['state']])
        imu_ok = streams['imu']['age'] <= self.config['lidar']['message_timeout'] and streams['imu']['recent'] >= self.config['monitor']['minimum_messages'] and not streams['imu']['error']
        self.system_labels['imu'].setText('IMU\n' + ('数据正常' if imu_ok else '等待数据'))
        self.system_labels['imu'].setStyleSheet('color:' + ('#37ce9a' if imu_ok else '#8190a5'))
        def stream_status(key, section):
            data = streams[key]
            if data['error']:
                return data['error']
            return '持续接收' if data['age'] <= self.config[section]['message_timeout'] and data['recent'] >= self.config['monitor']['minimum_messages'] else '无持续有效消息'
        c, l = self.camera_card.values, self.lidar_card.values
        for key in ('rgb', 'depth'):
            c[key + '_status'].setText(stream_status(key, 'camera'))
            c[key + '_hz'].setText('%.2f Hz' % streams[key]['hz'])
            c[key + '_size'].setText('%d × %d' % (streams[key]['width'], streams[key]['height']))
        c['target'].setText('%.1f Hz' % (self.config['camera']['fps'] if self.config['camera']['model'] == 'hp60c'
                                        else self.config['camera']['expected_frequency']))
        c['info'].setText('RGB %s / Depth %s' % tuple('已收到' if streams[k]['age'] <= self.config['camera']['message_timeout'] else '未收到' for k in ('rgb_info', 'depth_info')))
        c['stamp'].setText(streams['rgb']['stamp'] + ' / ' + streams['depth']['stamp'])
        c['received'].setText(self.received(max((streams['rgb'], streams['depth']), key=lambda d: d['received'])))
        for key in ('lidar', 'imu'):
            l[key + '_status'].setText(stream_status(key, 'lidar'))
            l[key + '_hz'].setText('%.2f Hz' % streams[key]['hz'])
        l['target'].setText('点云 %.1f / IMU %.1f Hz' % (self.config['lidar']['expected_frequency'], self.config['lidar']['expected_imu_frequency']))
        l['points'].setText(format(streams['lidar']['points'], ','))
        l['type'].setText(streams['lidar']['message_type'] or '—')
        l['frame'].setText(streams['lidar']['frame'] or '—')
        l['stamp'].setText(streams['lidar']['stamp'] + ' / ' + streams['imu']['stamp'])
        l['received'].setText(self.received(max((streams['lidar'], streams['imu']), key=lambda d: d['received'])))
        self.connect_all_button.setEnabled(not any(d['state'] == 'connecting' for d in states.values()))
        self.footer.setText(self.config['ros']['master_uri'] + '  ·  日志 ' + snapshot['log'])
        if self.camera_view is not None:
            self.camera_view.update_status(streams)

    def open_camera(self):
        if self.camera_view is None:
            self.camera_view = CameraViewer(self.backend, self.config['visualization'], self)
            self.camera_view.closed.connect(self.camera_closed)
        self.camera_view.show()
        self.camera_view.raise_()
        self.camera_view.activateWindow()

    def camera_closed(self):
        self.camera_view = None

    def detached(self, key):
        if key == 'camera' and self.camera_view is not None:
            self.camera_view.close()

    def open_settings(self):
        if SettingsWindow(self.config_manager, self).exec_():
            self.add_log('INFO', '设置已保存，下次启动生效：' + str(self.config_manager.path))

    def closeEvent(self, event):
        if self.shutdown_complete:
            event.accept()
            return
        event.ignore()
        if not self.closing:
            self.closing = True
            if self.camera_view is not None:
                self.camera_view.close()
            self.banner.setText('正在释放订阅、关闭本软件管理的驱动与可视化窗口，请稍候…')
            self.centralWidget().setEnabled(False)
            self.backend.closing.set()

    def finished_shutdown(self):
        # The finished signal guarantees QThread.run has returned before Qt destroys it.
        self.backend.finished.connect(self.finish_close)
        if self.backend.isFinished():
            self.finish_close()

    def finish_close(self):
        self.shutdown_complete = True
        self.close()
