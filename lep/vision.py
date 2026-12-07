from math import atan2
from typing import NamedTuple

import cv2
import numpy as np


PLATE_HEIGHT = 0.6
PLATE_SIZE = 0.2
PLATE_OFFSET = 0.24

COLORS = ('black', 'brown', 'red')
INSULATORS = [(0.6, 1.125), (-0.6, 1.125), (-0.6, 0.825), (0.6, 0.825)]


class Plate(NamedTuple):
    depth: float
    point: np.ndarray
    uv: np.ndarray
    ray: np.ndarray
    width: int
    height: int


def xyz(point):
    return np.array([point.x, point.y, point.z])


def matrix(q):
    x, y, z, w = q.x, q.y, q.z, q.w
    return np.array([
        [1 - 2*(y*y + z*z), 2*(x*y - z*w), 2*(x*z + y*w)],
        [2*(x*y + z*w), 1 - 2*(x*x + z*z), 2*(y*z - x*w)],
        [2*(x*z - y*w), 2*(y*z + x*w), 1 - 2*(x*x + y*y)]
    ])


def color_masks(img):
    b, g, r = cv2.split(img.astype(np.int16))
    blue = (b > 110) & (b > 2*r) & (b > 2*g)
    black = (r < 24) & (g < 24) & (b < 24)
    warm = (r > 55) & (r > 2*g) & (r > 2*b)
    brown = warm & (g > 0.16*r)
    red = warm & (g <= 0.16*r)
    masks = np.stack([black, brown, red], axis=2).astype(np.float32)
    return blue.astype('uint8'), masks


class View:
    def __init__(self, img, K, pose, mount):
        self.img = img
        self.height, self.width = img.shape[:2]
        self.K = K
        body = matrix(pose.orientation)
        self.origin = xyz(pose.position) + body @ xyz(mount.translation)
        self.R = body @ matrix(mount.rotation)
        self.pixel_to_ray = self.R @ np.linalg.inv(K)
        self.blue, self.classes = color_masks(img)

    def plates(self):
        _, _, stats, _ = cv2.connectedComponentsWithStats(self.blue)
        found = []
        for x, y, w, h, area in stats[1:]:
            if w < 2 or h < 4 or area < 10:
                continue
            if area < 0.45 * w * h or w > 2 * h:
                continue

            pixel = np.array([x + w/2, y + h/2, 1.0])
            ray = self.pixel_to_ray @ pixel
            if ray[2] >= -0.025:
                continue
            depth = (PLATE_HEIGHT - self.origin[2]) / ray[2]
            if not 0.65 < depth < 11:
                continue

            height_ratio = h * depth / (PLATE_SIZE * self.K[1, 1])
            if not 0.50 < height_ratio < 1.55:
                continue
            center = self.origin[:2] + depth * ray[:2]
            found.append(Plate(depth, center, pixel, ray, w, h))

        return sorted(found, key=lambda plate: plate.depth)

    def possible_positions(self, plate, heading):
        if heading is None:
            heading = atan2(plate.ray[1], plate.ray[0])
            spread = 70
        else:
            spread = 10

        angles = heading + np.deg2rad(np.arange(-spread, spread + 1))
        depths = plate.depth + np.linspace(-0.15, 0.15, 25)
        angles, depths = np.meshgrid(angles, depths)
        angles = angles.ravel()
        depths = depths.ravel()

        x = self.origin[0] + depths * plate.ray[0]
        y = self.origin[1] + depths * plate.ray[1]
        x += PLATE_OFFSET * np.cos(angles)
        y += PLATE_OFFSET * np.sin(angles)
        return x, y, angles, depths

    def project(self, x, y, height):
        z = np.full(len(x), height)
        points = np.column_stack((x, y, z))
        camera = (points - self.origin) @ self.R
        image = camera @ self.K.T
        depth = np.maximum(0.1, image[:, 2])
        return image[:, 0] / depth, image[:, 1] / depth, depth

    def count_colors(self, u, v, depth):
        votes = np.zeros((len(u), 3))
        for dx in (-0.016, 0, 0.016):
            x = np.floor(u + dx * self.K[0, 0] / depth).astype(int)
            x = x.clip(0, self.width - 1)
            for dy in (-0.038, -0.019, 0, 0.019, 0.038):
                y = np.floor(v + dy * self.K[0, 0] / depth).astype(int)
                y = y.clip(0, self.height - 1)
                votes += self.classes[y, x]
        return votes

    def inspect(self, plate, heading=None):
        x, y, angles, depths = self.possible_positions(plate, heading)
        votes = []
        pixels = []
        quality = []
        for side, height in INSULATORS:
            tip_x = x + side * np.sin(angles)
            tip_y = y - side * np.cos(angles)
            u, v, distance = self.project(tip_x, tip_y, height)
            counts = self.count_colors(u, v, distance)
            votes.append(counts)
            pixels.append((u, v))
            quality.append(counts.max(axis=1))

        quality = np.array(quality)
        bearing = atan2(plate.ray[1], plate.ray[0])
        depth_error = np.abs(depths - plate.depth) / 0.06
        shape_error = np.abs(plate.width / plate.height - np.cos(angles - bearing))
        penalty = depth_error + 7 * shape_error
        rating = quality.sum(axis=0) + 2 * quality.min(axis=0) - penalty
        best = int(rating.argmax())

        evidence = quality[:, best]
        center = np.array([x[best], y[best]])
        angle = float(angles[best])
        print('fit', center.round(3), 'angle', round(angle, 3), 'evidence', evidence, flush=True)
        if evidence.min() < 5 or evidence.mean() < 8:
            return None

        colors = []
        positions = []
        for i in range(4):
            color = votes[i][best].argmax()
            colors.append(COLORS[color])
            u, v = pixels[i]
            positions.append([u[best], v[best]])
        return center, angle, colors, np.array(positions)
