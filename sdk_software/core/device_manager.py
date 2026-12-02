"""Connection state is derived from sustained valid arrivals, never graph names."""
import time

COLORS = {'disconnected': '#8190a5', 'connecting': '#4997ff', 'connected': '#37ce9a',
          'partial': '#f4b45f', 'failed': '#fa737d'}


class DeviceManager:
    def __init__(self, name, keys, config, minimum):
        self.name, self.keys, self.config, self.minimum = name, keys, config, minimum
        self.requested = False
        self.suppressed = False
        self.external = False
        self.started = 0.0
        self.ever_connected = False
        self.failure = ''
        self.previous = ''

    def begin(self, external=False):
        self.requested = True
        self.suppressed = False
        self.external = external
        self.started = time.monotonic()
        self.failure = ''

    def disconnect(self):
        self.requested = False
        self.suppressed = True
        self.failure = ''
        self.ever_connected = False

    def status(self, streams):
        if not self.requested:
            return dict(state='disconnected', text='未连接', owner='已分离' if self.suppressed else '—')
        active = [k for k in self.keys if streams[k]['age'] <= self.config['message_timeout']
                  and streams[k]['recent'] >= self.minimum and not streams[k]['error']]
        quality = [streams[k]['quality'] for k in self.keys if streams[k]['quality']]
        errors = [streams[k]['error'] for k in self.keys if streams[k]['error']]
        missing = [k for k in self.keys if k not in active]
        if len(active) == len(self.keys) and not quality:
            state, text = 'connected', '连接成功'
            self.ever_connected = True
        elif errors or quality or active:
            state, text = 'partial', '；'.join(errors + quality) or ('等待 ' + ' / '.join(missing) + ' 数据')
        elif self.failure:
            state, text = 'failed', self.failure
        elif self.ever_connected:
            state, text = 'failed', '连接丢失：' + ' / '.join(missing) + ' 消息超时'
        elif time.monotonic() - self.started > self.config['connection_timeout']:
            state, text = 'failed', '连接超时：未收到 ' + ' / '.join(missing) + ' 有效消息'
        else:
            state, text = 'connecting', '正在连接，等待持续有效数据'
        return dict(state=state, text=text, owner='外部管理' if self.external else '本软件管理')
