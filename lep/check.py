import time
import cv2
import numpy as np
import rclpy
from rclpy.qos import qos_profile_sensor_data as qos
from sensor_msgs.msg import Image, CameraInfo
from geometry_msgs.msg import PoseStamped
from tf2_ros import Buffer, TransformListener


def pixels(msg):
    data = np.frombuffer(msg.data, np.uint8)
    rows = data.reshape(msg.height, msg.step)
    image = rows[:, :msg.width * 3].reshape(msg.height, msg.width, 3)
    if msg.encoding == 'rgb8':
        return cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
    return image.copy()


def main():
    rclpy.init()
    node = rclpy.create_node('lep_check')
    tf = Buffer()
    listener = TransformListener(tf, node)
    messages = {}

    def save_to(name):
        def save(msg):
            messages[name] = msg
        return save

    for camera in ['main', 'front']:
        topic = '/' + camera + '_camera/camera/'
        node.create_subscription(Image, topic + 'image_raw', save_to(camera), qos)
        node.create_subscription(CameraInfo, topic + 'camera_info', save_to(camera + '_info'), qos)

    node.create_subscription(PoseStamped, '/mavros/local_position/pose', save_to('odom'), qos)
    node.create_subscription(PoseStamped, '/aruco_tracker/pose', save_to('aruco'), qos)

    try:
        end = time.monotonic() + 4
        while time.monotonic() < end:
            rclpy.spin_once(node, timeout_sec=0.1)

        for camera in ['main', 'front']:
            if camera not in messages or camera + '_info' not in messages:
                raise RuntimeError('Нет данных камеры ' + camera)
            image = pixels(messages[camera])
            cv2.imwrite('run/' + camera + '.jpg', image)
            print(camera, image.shape, messages[camera + '_info'].k)
            frame = camera + '_camera_link'
            print(tf.lookup_transform('base_link', frame, rclpy.time.Time()).transform)

        print(tf.lookup_transform('aruco_map', 'map', rclpy.time.Time()).transform)
        for name in ['odom', 'aruco']:
            if name in messages:
                print(name, messages[name].pose)

        dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_1000)
        corners, ids, _ = cv2.aruco.detectMarkers(pixels(messages['main']), dictionary)
        if ids is not None:
            print('Видны маркеры', ids.flatten().tolist())
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
