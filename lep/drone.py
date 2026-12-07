import subprocess
import time
from math import atan2, cos, sin, dist

import cv2
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data as qos
from geometry_msgs.msg import PoseStamped
from sensor_msgs.msg import Image, CameraInfo
from mavros_msgs.msg import State
from std_msgs.msg import String
from tf2_ros import Buffer, TransformListener
from clover2_nav_msgs.srv import Navigate, Land

from .vision import View, matrix, xyz
from .check import pixels


def yaw(pose):
    rotation = matrix(pose.orientation)
    return atan2(rotation[1, 0], rotation[0, 0])


def turn(angle):
    return atan2(sin(angle), cos(angle))


class Interrupted(Exception):
    pass


class Drone(Node):
    def __init__(self):
        super().__init__('lep_mission')
        self.odom = None
        self.loc = None
        self.state = None
        self.image = None
        self.calibration = None
        self.control = None
        self.camera_time = 0
        self.loc_time = 0
        self.flying = False
        self.landing = False
        self.shots = 0
        self.records = {}

        self.tf = Buffer()
        self.listener = TransformListener(self.tf, self)
        self.create_subscription(PoseStamped, '/mavros/local_position/pose', self.on_odom, qos)
        self.create_subscription(PoseStamped, '/aruco_tracker/pose', self.on_location, qos)
        self.create_subscription(State, '/mavros/state', self.on_state, qos)
        self.create_subscription(Image, '/front_camera/camera/image_raw', self.on_image, qos)
        self.create_subscription(CameraInfo, '/front_camera/camera/camera_info', self.on_camera_info, qos)
        self.create_subscription(String, '/lep/control', self.on_control, 10)
        self.status = self.create_publisher(String, '/lep/status', 10)
        self.results = self.create_publisher(String, '/insulators', 10)
        self.navigate = self.create_client(Navigate, '/fcu_bridge/navigate')
        self.land = self.create_client(Land, '/fcu_bridge/land')

    def on_odom(self, msg):
        self.odom = msg.pose

    def on_location(self, msg):
        self.loc = msg.pose
        self.loc_time = time.monotonic()

    def on_state(self, msg):
        self.state = msg

    def on_camera_info(self, msg):
        self.calibration = np.array(msg.k).reshape(3, 3)

    def on_image(self, msg):
        self.image = msg
        self.camera_time = time.monotonic()

    def on_control(self, msg):
        if self.control != 'kill' and msg.data in ('kill', 'stop'):
            self.control = msg.data

    def log(self, text):
        print(text, flush=True)
        self.status.publish(String(data=text))

    def update(self, deadline):
        rclpy.spin_once(self, timeout_sec=0.07)
        if self.control and not self.landing:
            raise Interrupted()
        if time.monotonic() > deadline:
            raise TimeoutError('Симулятор не ответил вовремя')

    def pause(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.update(end + 2)

    def call(self, service, request):
        deadline = time.monotonic() + 6
        while not service.service_is_ready():
            self.update(deadline)
        reply = service.call_async(request)
        deadline = time.monotonic() + 8
        while not reply.done():
            self.update(deadline)
        if not reply.result().success:
            raise RuntimeError(reply.result().message)

    def prepare(self):
        self.log('Проверка связи с симулятором')
        pattern = '^px4 -d .*/px4_sim/etc -w /tmp/clover2_px4_workdir/px4'
        simulator = subprocess.run(['pgrep', '-f', pattern], stdout=subprocess.DEVNULL)
        if simulator.returncode != 0:
            raise RuntimeError('Не найден локальный симулятор PX4 Клевера')

        deadline = time.monotonic() + 18
        while self.state is None or not self.state.connected or self.odom is None:
            self.update(deadline)
        while self.image is None or self.calibration is None:
            self.update(deadline)
        if self.state.armed:
            raise RuntimeError('Дрон уже вооружён')

        now = rclpy.time.Time()
        deadline = time.monotonic() + 8
        while not self.tf.can_transform('base_link', 'front_camera_link', now):
            self.update(deadline)
        while not self.tf.can_transform('aruco_map', 'map', now):
            self.update(deadline)
        self.mount = self.tf.lookup_transform('base_link', 'front_camera_link', now).transform
        self.pause(0.5)

    def position(self):
        return self.loc.position.x, self.loc.position.y

    def takeoff(self):
        self.log('Взлёт и привязка к карте ArUco')
        start = self.odom.position
        self.fly_to(start.x, start.y, 1.32, 0, speed=0.45, timeout=25)
        deadline = time.monotonic() + 8
        while self.loc is None:
            self.update(deadline)
        return self.position()

    def go(self, point, height, angle, speed=0.75):
        deadline = time.monotonic() + 6
        while time.monotonic() - self.loc_time >= 0.45:
            self.update(deadline)

        delta = turn(yaw(self.odom) - yaw(self.loc))
        dx = point[0] - self.loc.position.x
        dy = point[1] - self.loc.position.y
        x = self.odom.position.x + dx * cos(delta) - dy * sin(delta)
        y = self.odom.position.y + dx * sin(delta) + dy * cos(delta)
        z = height + self.odom.position.z - self.loc.position.z
        self.fly_to(x, y, z, angle + delta, speed)

    def fly_to(self, x, y, z, angle, speed, timeout=55):
        request = Navigate.Request()
        request.header.frame_id = 'odom'
        request.speed = float(speed)
        request.pose.position.x = float(x)
        request.pose.position.y = float(y)
        request.pose.position.z = float(z)
        request.pose.orientation.z = sin(angle / 2)
        request.pose.orientation.w = cos(angle / 2)
        print('odom ->', round(x, 2), round(y, 2), round(z, 2), round(angle, 2), flush=True)
        if self.control:
            raise Interrupted()
        self.flying = True
        self.call(self.navigate, request)
        deadline = time.monotonic() + timeout
        while True:
            p = self.odom.position
            distance = dist((x, y, z), (p.x, p.y, p.z))
            error = abs(turn(yaw(self.odom) - angle))
            if self.state.armed and distance < 0.14 and error < 0.105:
                break
            self.update(deadline)
        self.pause(1.35)

    def view(self):
        deadline = time.monotonic() + 8
        while time.monotonic() - min(self.loc_time, self.camera_time) >= 0.45:
            self.update(deadline)
        self.shots += 1
        image = pixels(self.image)
        cv2.imwrite(f'run/view{self.shots:02}.png', image)
        print('ArUco', xyz(self.loc.position).round(3), 'yaw', round(yaw(self.loc), 3))
        return View(image, self.calibration, self.loc, self.mount)

    def return_home(self, start, angle):
        self.log('Возврат над линией')
        self.go(self.position(), 2.30, angle)
        self.go(start, 2.30, 0, speed=1.1)
        self.go(start, 1.15, 0)

    def finish(self):
        if not self.flying:
            return
        self.landing = True
        if self.control != 'kill':
            self.log('Посадка')
            self.call(self.land, Land.Request())
            deadline = time.monotonic() + 35
            while self.state.armed and self.control != 'kill':
                self.update(deadline)
        if self.control == 'kill':
            self.log('Аварийный дизарм')
            subprocess.run(['px4-commander', 'disarm', '-f'], check=True, timeout=5)
            deadline = time.monotonic() + 6
            while self.state.armed:
                self.update(deadline)
        self.log('Двигатели выключены')
