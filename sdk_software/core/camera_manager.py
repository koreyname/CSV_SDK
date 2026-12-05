from .device_manager import DeviceManager


class CameraManager(DeviceManager):
    def __init__(self, config, minimum):
        super().__init__('camera', ('rgb', 'depth'), config, minimum)

    def command(self):
        c = self.config
        if c.get('model') == 'hp60c':
            return ['roslaunch', 'sdk_cloud_converter', 'hp60c.launch',
                    'camera:=' + c['namespace'], 'fps:=' + str(c['fps'])]
        return ['roslaunch', 'sdk_cloud_converter', 'camera.launch',
                'camera:=' + c['namespace'], 'device_id:=' + c['device_id'],
                'ir_mode:=' + str(c['ir_mode']),
                'depth_registration:=' + str(c['depth_registration']).lower(),
                'rgb_camera_info_url:=' + c['rgb_camera_info_url'],
                'depth_camera_info_url:=' + c['depth_camera_info_url']]
