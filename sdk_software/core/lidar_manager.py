import json
from pathlib import Path
import subprocess

from .config_manager import ROOT
from .device_manager import DeviceManager


class LidarManager(DeviceManager):
    def __init__(self, config, minimum):
        super().__init__('lidar', ('lidar', 'imu'), config, minimum)

    def network_file(self, directory):
        if self.config['network_json']:
            path = Path(self.config['network_json']).expanduser()
            json.loads(path.read_text())
            return path
        data = json.loads((ROOT / 'config/MID360s_config.json').read_text())
        data['Mid360s']['host_net_info'][0]['host_ip'] = self.config['host_ip']
        data['lidar_configs'][0]['ip'] = self.config['lidar_ip']
        path = Path(directory) / 'MID360s-runtime.json'
        path.write_text(json.dumps(data, indent=2) + '\n')
        return path

    def command(self, directory):
        c = self.config
        return ['roslaunch', 'sdk_cloud_converter', 'lidar.launch',
                'config:=' + str(self.network_file(directory)), 'xfer_format:=' + str(c['xfer_format']),
                'publish_freq:=' + str(c['expected_frequency']), 'frame_id:=' + c['frame_id'],
                'imu_frame_id:=' + c['imu_frame_id']]

    def diagnose(self, directory):
        messages = []
        try:
            data = json.loads(self.network_file(directory).read_text())
            host = data['Mid360s']['host_net_info'][0]
            host_ip = host['host_ip']
            lidar_ip = data['lidar_configs'][0]['ip']
            addresses = json.loads(subprocess.check_output(['ip', '-j', 'addr'], timeout=2))
            candidates = [iface for iface in addresses if any(a.get('local') == host_ip for a in iface.get('addr_info', []))]
            if not candidates:
                messages.append(('ERROR', '主机 IP 配置不匹配：实际网卡没有 ' + host_ip + '；请在系统网络设置中检查，本软件不会改网卡。'))
            else:
                for iface in candidates:
                    if 'LOWER_UP' not in iface.get('flags', []):
                        messages.append(('ERROR', '网线或链路未连接：' + iface['ifname']))
                    else:
                        messages.append(('INFO', '网卡 %s 链路正常，主机 %s，JSON 中雷达 %s（设备 IP 仍需实际出流确认）' % (iface['ifname'], host_ip, lidar_ip)))
            udp = subprocess.check_output(['ss', '-H', '-lunp'], text=True, timeout=2)
            ports = [str(v) for k, v in host.items() if k.endswith('_port')]
            used = [line for line in udp.splitlines() if any(line.split()[3].endswith(':' + p) for p in ports)]
            if used:
                messages.append(('WARN', 'UDP 端口已被占用（现有驱动也可能是合法占用）：' + ' | '.join(used)))
            else:
                messages.append(('INFO', '未检测到配置中的主机 UDP 端口被占用'))
            neighbors = subprocess.check_output(['ip', 'neigh', 'show', lidar_ip], text=True, timeout=2).strip()
            messages.append(('INFO', '雷达邻居记录：' + (neighbors or '暂无；不能仅凭此确认雷达 IP 或连接状态')))
            messages.append(('INFO', '无点云时检查供电、JSON 雷达 IP、路由和 UDP；有点云无 IMU 时重点检查 IMU 端口 %s。PTP 为可选功能。' % host['imu_data_port']))
        except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError) as exc:
            messages.append(('WARN', '网络诊断未完成：' + str(exc)))
        return messages
