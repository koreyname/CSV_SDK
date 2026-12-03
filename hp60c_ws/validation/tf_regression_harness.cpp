// Test transport records outgoing messages. Production transform and CameraInfo
// function bodies are inserted by check_tf.py from the selected source file.
#include <cmath>
#include <iostream>
#include <list>
#include <map>
#include <memory>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>
#include <boost/array.hpp>
#include <geometry_msgs/TransformStamped.h>
#include <ros/time.h>
#include <sensor_msgs/CameraInfo.h>
#include <sensor_msgs/distortion_models.h>
#include <tf2/LinearMath/Quaternion.h>
#include "as_camera_sdk_def.h"

#define ROS_INFO_STREAM_ONCE(...) ((void)0)
#define ROS_ERROR(...) ((void)0)
namespace ros { inline void spinOnce() {} }
namespace tf2_ros {
class StaticTransformBroadcaster {
public:
    static std::vector<geometry_msgs::TransformStamped> messages;
    void sendTransform(const geometry_msgs::TransformStamped &message) {
        messages.push_back(message);
    }
};
std::vector<geometry_msgs::TransformStamped> StaticTransformBroadcaster::messages;
}

struct FrameNames {
    std::string prefix;
    std::string getCamLinkFrameId() const { return prefix + "_link"; }
    std::string getColorFrameId() const { return prefix + "_color"; }
    std::string getDepthFrameId() const { return prefix + "_depth"; }
};

// Only the state read by the two production functions is needed. No real SDK
// functions are linked or called, and fake handles never enter the closed SDK.
class CameraPublisher {
public:
    struct LaunchParams { bool pub_tfTree = true; } m_launch_param;
    struct PublisherInfo { AS_CAM_PTR pCamera; AS_CONFIG_INFO_S config_info; };
    std::unordered_map<AS_CAM_PTR, std::shared_ptr<FrameNames>> m_camera_map;
    std::map<AS_CAM_PTR, AS_SDK_CAM_MODEL_E> m_cam_type_map;
    std::list<PublisherInfo> imgPubList;
    void tfPublisher(AS_CAM_PTR, AS_CAM_Parameter_s &);
    int genRosDepthCamInfo(const AS_Frame_s *, sensor_msgs::CameraInfo *,
                          unsigned int, AS_CAM_Parameter_s &, bool);
};

// PRODUCTION_FUNCTIONS

void require(bool condition, const std::string &message) {
    if (!condition) throw std::runtime_error(message);
}
void near(double actual, double expected, const std::string &message) {
    // SDK calibration is float; atan2(float, float) rounds before assignment
    // to double in the vendor implementation. Keep a float-appropriate bound.
    require(std::abs(actual - expected) < 1e-6, message);
}

AS_CAM_Parameter_s calibration() {
    AS_CAM_Parameter_s p{};
    // A hand-checked 90 degree yaw and a nonzero baseline, in SDK units.
    p.R01 = -1; p.R10 = 1; p.R22 = 1;
    p.T1 = 100; p.T2 = -20; p.T3 = 30;
    p.fxir = 500; p.fyir = 501; p.cxir = 319; p.cyir = 239;
    p.fxrgb = 600; p.fyrgb = 601; p.cxrgb = 320; p.cyrgb = 240;
    return p;
}

void add_camera(CameraPublisher &publisher, AS_CAM_PTR handle,
                const std::string &prefix, bool registration,
                AS_SDK_CAM_MODEL_E model = AS_SDK_CAM_MODEL_HP60C) {
    publisher.m_camera_map[handle] = std::make_shared<FrameNames>(FrameNames{prefix});
    publisher.m_cam_type_map[handle] = model;
    CameraPublisher::PublisherInfo info{};
    info.pCamera = handle;
    info.config_info.is_Registration = registration;
    publisher.imgPubList.push_back(info);
}

void check_graph(const std::string &prefix) {
    std::map<std::string, geometry_msgs::TransformStamped> graph;
    for (const auto &message : tf2_ros::StaticTransformBroadcaster::messages) {
        if (message.header.frame_id != prefix + "_link") continue;
        require(graph.emplace(message.child_frame_id, message).second,
                "duplicate child frame: " + message.child_frame_id);
    }
    require(graph.size() == 2, "physical depth and color edges must both exist");
    require(graph.count(prefix + "_depth") == 1, "physical depth edge missing");
    require(graph.count(prefix + "_color") == 1, "physical color edge missing");
    const auto &depth = graph.at(prefix + "_depth").transform;
    near(depth.translation.x, 0, "depth x");
    near(depth.translation.y, 0, "depth y");
    near(depth.translation.z, 0, "depth z");
    near(depth.rotation.x, 0, "depth qx");
    near(depth.rotation.y, 0, "depth qy");
    near(depth.rotation.z, 0, "depth qz");
    near(depth.rotation.w, 1, "depth qw");
    const auto &color = graph.at(prefix + "_color").transform;
    near(color.translation.x, 0.1, "RGB baseline x was lost");
    near(color.translation.y, -0.02, "RGB baseline y was lost");
    near(color.translation.z, 0.03, "RGB baseline z was lost");
    near(color.rotation.x, 0, "RGB qx");
    near(color.rotation.y, 0, "RGB qy");
    near(color.rotation.z, 0.7071067811865476, "RGB rotation was lost");
    near(color.rotation.w, 0.7071067811865476, "RGB qw");
}

int main(int argc, char **argv) {
    try {
        require(argc == 2, "one test case is required");
        ros::Time::init();
        const std::string test = argv[1];
        int camera0 = 0, camera1 = 1;
        AS_CAM_PTR h0 = &camera0, h1 = &camera1;
        CameraPublisher publisher;
        auto p = calibration();
        if (test == "registered" || test == "raw" || test == "multi_camera") {
            add_camera(publisher, h0, "camera0", test != "raw");
            publisher.tfPublisher(h0, p);
            check_graph("camera0");
            if (test == "multi_camera") {
                add_camera(publisher, h1, "camera1", true);
                publisher.tfPublisher(h1, p);
                check_graph("camera1");
                require(tf2_ros::StaticTransformBroadcaster::messages.size() == 4,
                        "two cameras must produce four physical edges");
            }
        } else if (test == "disabled" || test == "unknown_handle") {
            if (test == "disabled") {
                add_camera(publisher, h0, "camera0", true);
                publisher.m_launch_param.pub_tfTree = false;
            }
            publisher.tfPublisher(h0, p);
            require(tf2_ros::StaticTransformBroadcaster::messages.empty(),
                    "disabled TF or an unknown handle must emit no transforms");
        } else if (test == "depth_only") {
            add_camera(publisher, h0, "camera0", false, AS_SDK_CAM_MODEL_KUNLUN_A);
            publisher.tfPublisher(h0, p);
            const auto &messages = tf2_ros::StaticTransformBroadcaster::messages;
            require(messages.size() == 1 && messages[0].child_frame_id == "camera0_depth",
                    "a depth-only model must retain its physical depth edge");
        } else if (test == "registered_info" || test == "raw_info") {
            AS_Frame_s frame{}; frame.width = 640; frame.height = 480;
            sensor_msgs::CameraInfo info;
            const bool registered = test == "registered_info";
            require(publisher.genRosDepthCamInfo(&frame, &info, 7, p, registered) == 0,
                    "CameraInfo generation failed");
            near(info.K[0], registered ? 600 : 500, "wrong depth fx");
            near(info.K[4], registered ? 601 : 501, "wrong depth fy");
            near(info.K[2], registered ? 320 : 319, "wrong depth cx");
            near(info.K[5], registered ? 240 : 239, "wrong depth cy");
            require(info.width == 640 && info.height == 480, "wrong CameraInfo dimensions");
        } else {
            throw std::runtime_error("unknown test case: " + test);
        }
        std::cout << "PASS " << test << '\n';
        return 0;
    } catch (const std::exception &error) {
        std::cerr << "FAIL: " << error.what() << '\n';
        return 1;
    }
}
