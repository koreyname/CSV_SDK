# new_attack_meeting_01 原始相机数据检查

Author: korey · Created: 2026-11-30 · Version: 1.0.0  
Description: 只读检查原始Image和CameraInfo，不生成矫正图像，不矫正或重算内参。

输入：`/home/korey/my_work/datasets/SLAM/bags/new_attack_meeting_01.bag`。

## 检查结论

原始图像消息结构和CameraInfo数值合法、对应尺寸/坐标系一致。两路内参全程各一组，没有发现旧包的5/4像素主点差异、非单位R或带异常平移的P。这里的“正常”限于消息格式、数值合法性和自洽性；仅凭这些数据不能独立证明实物标定的重投影精度。

| 项目 | RGB | Depth |
|---|---|---|
| 原始图像 | /astra_cam/rgb/image_raw | /astra_cam/depth/image_raw |
| CameraInfo | /astra_cam/rgb/camera_info | /astra_cam/depth/camera_info |
| 分辨率 | 640×480 | 640×480 |
| 编码 | rgb8 | 16UC1（OpenNI约定毫米，0无效） |
| 图像消息数 | 10557 | 11232 |
| CameraInfo消息数 | 10553 | 11230 |
| 平均图像频率 | 27.8223Hz | 29.6036Hz |
| frame_id | astra_cam_color_optical_frame | astra_cam_color_optical_frame |

以下K直接来自包内两路原始CameraInfo，未使用P替换K：

```text
K = [545.3731689453125, 0, 319.9701232910156;
     0, 545.3731689453125, 238.9326629638672;
     0, 0, 1]
```

RGB的原始畸变模型为rational_polynomial，系数为：

```text
D_rgb = [0.11237767338752747, -0.18492919206619263,
         -0.002778980415314436, -0.0002669048262760043,
         -0.02299410291016102, 0, 0, 0]
D_depth = [0, 0, 0, 0, 0, 0, 0, 0]
```

两路R均为单位矩阵，P均为[K|0]。Depth的全零D是原消息内容，不是检查时置零的。驱动将Depth声明在color optical frame且使用与RGB相同的K；这说明它提供的Depth元数据采用颜色相机几何，不应把它误解成独立IR相机的原生标定。

## 数据完整性细节

- 所有21789条图像消息的编码、尺寸、step和数据长度一致，未发现结构错误。
- 所有21783条CameraInfo内参均为有限值，焦距为正，主点在图像范围内，R/P满足检查条件；全程无内参变化。
- 图像和CameraInfo没有零、重复或倒退的header时间戳。
- 逐时间戳匹配：RGB有10551对，6帧图像缺少同戳CameraInfo；Depth有11225对，7帧图像缺少同戳CameraInfo。另有RGB 2条、Depth 5条CameraInfo未找到同戳图像。缺口不等于标定值发生变化。
- RGB与Depth最近采样时间差中位约9ms，99%不超过23ms，最大117ms；10516/10557张RGB在30ms内有Depth，10552张在50ms内有Depth。不是每一帧都严格同步。
- RGB并非严格30Hz，消息序号缺138个；Depth序号缺120个。仅凭bag无法定位缺帧发生在驱动、传输还是记录环节。
- 每8像素网格统计的有效Depth比例中位约58.0%，存在地面/暗物体等区域的无效深度。每60帧抽样有效原始值约447–8190（按OpenNI约定约0.447–8.190m）。0值没有被补全。
- 已检查3s、120s、250s、375s四组原始画面；RGB场景可辨识，Depth具有合理的场景结构。预览只对深度做显示伪彩色，未矫正像素位置；原始16位深度也单独保存为PNG。

## 证据文件

- `audit.json`：完整图像结构、时间戳、编码、帧率及抽样数值统计。
- `camera_info_audit.json`：原始K/D/R/P、全程稳定性及同戳匹配结果。
- `timestamps.npz`、`camera_info_timestamps.npz`：原始纳秒时间戳。
- `raw_samples.png`：四组原始图像预览，无去畸变或重投影。
- `rgb_raw_*.png`、`depth_raw_*.png`：抽出的原始像素数据。

本次未修改原bag、驱动、运行配置或相机标定。
