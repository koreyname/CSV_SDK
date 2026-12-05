"""Model presets; keep each camera's native topic names for driver stream control."""
import copy


CAMERA_MODELS = {
    'astra_pro_plus': {
        'name': 'Astra Pro Plus', 'namespace': 'camera',
        'rgb_topic': '/camera/rgb/image_rect_color',
        'depth_topic': '/camera/depth_registered/image_raw',
        'rgb_info_topic': '/camera/rgb/camera_info',
        'depth_info_topic': '/camera/depth/camera_info',
    },
    'hp60c': {
        'name': 'HP60C', 'namespace': 'ascamera_hp60c',
        'rgb_topic': '/ascamera_hp60c/rgb0/image',
        'depth_topic': '/ascamera_hp60c/depth0/image_raw',
        'rgb_info_topic': '/ascamera_hp60c/rgb0/camera_info',
        'depth_info_topic': '/ascamera_hp60c/depth0/camera_info',
    },
}


def camera_defaults(base, model):
    if model not in CAMERA_MODELS:
        raise ValueError('不支持的相机型号：' + str(model))
    result = copy.deepcopy(base)
    result.update(CAMERA_MODELS[model])
    result['model'] = model
    return result
