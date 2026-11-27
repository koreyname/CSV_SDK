
import sys
import rosbag
import numpy as np
from sensor_msgs import point_cloud2

bag_path = sys.argv[1]
output_path = sys.argv[2]

clouds = []
frames = 0

with rosbag.Bag(bag_path, "r") as bag:
    for _, msg, _ in bag.read_messages(
        topics=["/livox/lidar"]
    ):
        points = np.asarray(
            list(point_cloud2.read_points(
                msg,
                field_names=("x", "y", "z", "intensity"),
                skip_nans=True
            )),
            dtype="<f4"
        ).reshape(-1, 4)

        clouds.append(points)
        frames += 1

        print("Frame:", frames,
              "Points:", len(points))

if not clouds:
    raise RuntimeError("No LiDAR points found")

cloud = np.concatenate(clouds, axis=0)

header = f"""# .PCD v0.7
VERSION 0.7
FIELDS x y z intensity
SIZE 4 4 4 4
TYPE F F F F
COUNT 1 1 1 1
WIDTH {len(cloud)}
HEIGHT 1
VIEWPOINT 0 0 0 1 0 0 0
POINTS {len(cloud)}
DATA binary
"""

with open(output_path, "wb") as f:
    f.write(header.encode("ascii"))
    cloud.tofile(f)

print("Total frames:", frames)
print("Total points:", len(cloud))
print("Saved to:", output_path)
