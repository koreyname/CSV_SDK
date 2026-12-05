import copy

from PyQt5.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                            QFormLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                            QSpinBox, QTabWidget, QVBoxLayout, QWidget)
import yaml

from core.config_manager import validate


class SettingsWindow(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.data = copy.deepcopy(manager.data)
        self.controls = {}
        self.setWindowTitle('设置 · Korey ROS SDK')
        self.resize(760, 720)
        root = QVBoxLayout(self)
        note = QLabel('设置保存到用户目录，下次启动生效。深度显示范围可在相机测试窗口即时调整。\n话题设置用于订阅；启动自有相机时请让话题与相机命名空间对应。')
        note.setWordWrap(True)
        root.addWidget(note)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)
        groups = [
            ('ROS 环境', [('ros', 'master_uri', 'Master URI'), ('ros', 'auto_start_master', '自动启动本地 Master')]),
            ('相机', [('camera', 'namespace', '相机命名空间'), ('camera', 'device_id', '设备编号 / 序列号'),
                     ('camera', 'rgb_topic', 'RGB 话题'), ('camera', 'depth_topic', 'Depth 话题'),
                     ('camera', 'rgb_info_topic', 'RGB 内参话题'), ('camera', 'depth_info_topic', 'Depth 内参话题'),
                     ('camera', 'rgb_camera_info_url', 'RGB 标定 URL'), ('camera', 'depth_camera_info_url', 'Depth 标定 URL'),
                     ('camera', 'connection_timeout', '连接超时（秒）'), ('camera', 'message_timeout', '消息超时（秒）')]),
            ('雷达', [('lidar', 'host_ip', '主机 IP（仅配置驱动）'), ('lidar', 'lidar_ip', '雷达 IP（须匹配设备）'),
                     ('lidar', 'network_json', '外部 JSON（留空使用默认模板）'),
                     ('lidar', 'lidar_topic', '点云话题'), ('lidar', 'imu_topic', 'IMU 话题'),
                     ('lidar', 'xfer_format', '驱动格式：1 CustomMsg / 0 PC2'),
                     ('lidar', 'expected_frequency', '目标点云频率（Hz）'),
                     ('lidar', 'connection_timeout', '连接超时（秒）'), ('lidar', 'message_timeout', '消息超时（秒）')]),
            ('显示与日志', [('visualization', 'pointcloud_topic', '转换后点云话题'),
                     ('visualization', 'fixed_frame', '默认 Fixed Frame（运行时跟随实际消息）'),
                     ('visualization', 'point_size', '点大小（米）'),
                     ('visualization', 'depth_min', '深度显示下限（米）'), ('visualization', 'depth_max', '深度显示上限（米）'),
                     ('paths', 'logs', '日志目录')]),
        ]
        if self.data['camera']['model'] == 'hp60c':
            fields = groups[1][1]
            fields[:] = [field for field in fields if field[1] not in ('device_id', 'rgb_camera_info_url', 'depth_camera_info_url')]
            fields.insert(1, ('camera', 'fps', '请求帧率（实际频率见主界面）'))
        for title, fields in groups:
            page = QWidget()
            form = QFormLayout(page)
            form.setSpacing(15)
            for section, key, label in fields:
                value = self.data[section][key]
                if isinstance(value, bool):
                    widget = QCheckBox()
                    widget.setChecked(value)
                elif isinstance(value, int):
                    widget = QSpinBox()
                    widget.setRange(0, 10000)
                    widget.setValue(value)
                elif isinstance(value, float):
                    widget = QDoubleSpinBox()
                    widget.setRange(0, 10000)
                    widget.setDecimals(3)
                    widget.setValue(value)
                else:
                    widget = QLineEdit(str(value))
                self.controls[(section, key)] = widget
                form.addRow(label, widget)
            self.tabs.addTab(page, title)
        self.advanced = QPlainTextEdit()
        self.advanced.setPlainText(yaml.safe_dump(self.data, allow_unicode=True, sort_keys=False))
        self.tabs.addTab(self.advanced, '完整 YAML')
        self.advanced_active = False
        self.tabs.currentChanged.connect(self.switch_tab)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText('保存设置')
        buttons.button(QDialogButtonBox.Cancel).setText('取消')
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def form_data(self):
        for (section, key), widget in self.controls.items():
            value = widget.isChecked() if isinstance(widget, QCheckBox) else widget.value() if isinstance(widget, (QSpinBox, QDoubleSpinBox)) else widget.text().strip()
            self.data[section][key] = value
        return self.data

    def switch_tab(self, index):
        if index == self.tabs.count() - 1:
            self.advanced.setPlainText(yaml.safe_dump(self.form_data(), allow_unicode=True, sort_keys=False))
            self.advanced_active = True
        elif self.advanced_active:
            try:
                self.data = validate(yaml.safe_load(self.advanced.toPlainText()))
                for (section, key), widget in self.controls.items():
                    value = self.data[section][key]
                    if isinstance(widget, QCheckBox):
                        widget.setChecked(value)
                    elif isinstance(widget, (QSpinBox, QDoubleSpinBox)):
                        widget.setValue(value)
                    else:
                        widget.setText(str(value))
                self.advanced_active = False
            except Exception as exc:
                QMessageBox.warning(self, '设置无效', str(exc))
                self.tabs.setCurrentIndex(self.tabs.count() - 1)

    def save(self):
        try:
            data = yaml.safe_load(self.advanced.toPlainText()) if self.advanced_active else self.form_data()
            self.manager.save(data)
        except Exception as exc:
            QMessageBox.warning(self, '设置未保存', str(exc))
            return
        self.accept()
