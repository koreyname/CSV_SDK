"""Decode ROS depth pixels using the published row stride and byte order."""
import numpy as np


def depth_array(message):
    formats = {'16UC1': np.dtype('uint16'), 'mono16': np.dtype('uint16'),
               '32FC1': np.dtype('float32')}
    native = formats.get(message.encoding)
    if native is None:
        raise ValueError('不支持的深度编码：' + message.encoding)
    if (message.width <= 0 or message.height <= 0 or
            message.step < message.width * native.itemsize or
            len(message.data) < message.step * message.height):
        raise ValueError('深度图像尺寸、步长或载荷长度无效：%d×%d step=%d bytes=%d' %
                         (message.width, message.height, message.step, len(message.data)))
    wire = native.newbyteorder('>' if message.is_bigendian else '<')
    pixels = np.ndarray((message.height, message.width), dtype=wire,
                        buffer=message.data, strides=(message.step, wire.itemsize))
    # Own a packed, native-endian snapshot for display and lossless NPY/PNG saving.
    return pixels.astype(native, order='C', copy=True)
