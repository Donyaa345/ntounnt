import json
from math import atan2, cos, sin, dist
from pathlib import Path
from statistics import median

import rclpy
from std_msgs.msg import String

from .drone import Drone, Interrupted
from .vision import PLATE_OFFSET


states = {'black': 'Исправен', 'red': 'Дефект', 'brown': 'Износ'}


def move(point, angle, forward, left=0):
    x, y = point
    x = x + forward * cos(angle) - left * sin(angle)
    y = y + forward * sin(angle) + left * cos(angle)
    return x, y


def choose_colors(frames):
    result = []
    for i in range(4):
        votes = {'black': 0, 'red': 0, 'brown': 0}
        for frame in frames:
            color = frame[i]
            votes[color] += 1

        best = 'black'
        for color in votes:
            if votes[color] > votes[best]:
                best = color
        result.append(best)
    return result


def read_tower(camera, angle, expected):
    for plate in camera.plates():
        if expected is not None:
            center = move(plate.point, angle, PLATE_OFFSET)
            if dist(center, expected) > 0.85:
                continue
        return camera.inspect(plate, angle)
    return None


class Mission(Drone):
    def run(self):
        self.prepare()
        start = self.takeoff()

        self.log('Осмотр первой опоры')
        first, angle, colors = self.inspect()
        self.publish(1, first, colors)

        side = 1
        if angle < 0:
            side = -1
        offset = side * 1.42
        previous = first

        for number in (2, 3):
            self.log(f'Поиск опоры {number}')
            before = move(previous, angle, -1.6, offset)
            after = move(previous, angle, 0.28, offset)
            self.go(before, 1.50, angle)
            self.go(after, 1.50, angle - side * 0.43)

            self.log(f'Осмотр опоры {number}')
            guess = self.find_next(previous, angle)
            viewpoint = move(guess, angle, -1.88, offset)
            self.go(viewpoint, 1.34, angle - side * 0.65)
            center, _, colors = self.inspect(angle, guess)
            self.publish(number, center, colors)

            dx = center[0] - first[0]
            dy = center[1] - first[1]
            side_angle = angle
            angle = atan2(dy, dx)
            previous = center

        self.log('Облёт последней опоры')
        end = move(previous, angle, 0.2)
        self.go(move(end, side_angle, 0, offset), 1.55, angle)
        self.return_home(start, angle)

    def find_next(self, previous, angle):
        for attempt in range(4):
            camera = self.view()
            for plate in camera.plates():
                center = move(plate.point, angle, PLATE_OFFSET)
                dx = center[0] - previous[0]
                dy = center[1] - previous[1]
                forward = dx * cos(angle) + dy * sin(angle)
                left = dy * cos(angle) - dx * sin(angle)
                if 1.65 < forward < 9.3 and abs(left) < 1.6:
                    return center
            self.pause(0.5)
        raise RuntimeError('Не видна следующая лицевая табличка')

    def inspect(self, angle=None, expected=None):
        xs = []
        ys = []
        angles = []
        frames = []

        for attempt in range(5):
            result = read_tower(self.view(), angle, expected)
            if result is not None:
                center, direction, colors, _ = result
                xs.append(float(center[0]))
                ys.append(float(center[1]))
                angles.append(float(direction))
                frames.append(colors)
            if len(frames) == 3:
                break
            self.pause(0.28)

        if not frames:
            raise RuntimeError('Не удалось различить все четыре изолятора')

        center = (median(xs), median(ys))
        return center, median(angles), choose_colors(frames)

    def publish(self, tower_id, center, colors):
        x = round(center[0], 3)
        y = round(center[1], 3)
        for number in range(1, 5):
            color = colors[number - 1]
            self.records[tower_id, number] = {
                'id': tower_id, 'number': number, 'x': x, 'y': y,
                'color': color, 'state': states[color]
            }

        report = {'frame_id': 'aruco_map', 'records': list(self.records.values())}
        data = json.dumps(report, ensure_ascii=False)
        Path('run/results.json').write_text(data, encoding='utf-8')
        self.results.publish(String(data=data))
        self.log(f'Опора {tower_id} · {x:.2f}, {y:.2f} м · ' + ', '.join(colors))


def main():
    rclpy.init()
    drone = Mission()
    try:
        drone.run()
    except Interrupted:
        drone.log('Прерывание обследования')
    finally:
        try:
            drone.finish()
        finally:
            drone.destroy_node()
            rclpy.shutdown()


if __name__ == '__main__':
    main()
