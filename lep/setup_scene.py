import argparse
import json
import random
import shutil
from pathlib import Path
import xml.etree.ElementTree as ET

import cv2
import numpy as np
import yaml
from ament_index_python.packages import get_package_share_directory
from .world import generate, add_models


packages = Path('run/packages').resolve()
assets = packages / 'ntounnt_assets'


def copy_package(name):
    source = Path(get_package_share_directory(name))
    target = packages / 'share' / name
    shutil.copytree(source, target, dirs_exist_ok=True)

    index = packages / 'share/ament_index/resource_index/packages'
    index.mkdir(parents=True, exist_ok=True)
    (index / name).touch()

    library = source.parent.parent / 'lib' / name
    if library.is_dir():
        shutil.copytree(library, packages / 'lib' / name, dirs_exist_ok=True)
    return target


def make_map(folder):
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_1000)
    size = 27 * 150
    image = np.full((size, size), 255, np.uint8)
    markers = []

    for x in range(-13, 14):
        for y in range(-13, 14):
            number = len(markers)
            if hasattr(cv2.aruco, 'generateImageMarker'):
                marker = cv2.aruco.generateImageMarker(dictionary, number, 54)
            else:
                marker = cv2.aruco.drawMarker(dictionary, number, 54)

            col = (13 + x) * 150 + 75
            row = (13 - y) * 150 + 75
            image[row-27:row+27, col-27:col+27] = marker

            pose = {'x': x, 'y': y, 'rot': {'yaw': 0.0}}
            markers.append({'id': number, 'pose': pose, 'frame_id': f'map_aruco_{number}'})

    if not cv2.imwrite(str(assets / 'aruco.png'), image):
        raise RuntimeError('Не удалось записать карту ArUco')

    data = {
        'name': 'simulation',
        'frame_id': 'map',
        'dict': '4X4_1000',
        'default_size': 0.36,
        'markers': markers
    }
    text = yaml.safe_dump(data, sort_keys=False)
    (folder / 'map/simulation.yaml').write_text(text)


def face_first_tower(folder):
    path = folder / 'launch/spawn.launch.py'
    text = path.read_text()
    if '"Y": 3.141592653589793' not in text:
        raise RuntimeError('Проверьте версию симулятора Клевера')
    path.write_text(text.replace('"Y": 3.141592653589793', '"Y": 0.0'))


def add_ground(world, folder):
    for model in world.findall('include'):
        world.remove(model)
    world.find('scene/shadows').text = 'false'
    world.find('light/cast_shadows').text = 'false'

    ground = ET.parse(folder / 'models/aruco_plane/model.sdf').find('model')
    ground.find('.//box/size').text = '27 27 0.05'
    ground.find('.//albedo_map').text = 'model://ntounnt_assets/aruco.png'
    ET.SubElement(ground, 'pose').text = '0 0 -0.025 0 0 1.57079632679'
    world.append(ground)


def build(seed, bare=False):
    map_folder = copy_package('clover2_map')
    sim_folder = copy_package('clover2_gz_sim')
    shutil.copytree('models', assets, dirs_exist_ok=True)
    make_map(map_folder)
    face_first_tower(sim_folder)

    path = sim_folder / 'worlds/clover2_aruco.sdf'
    document = ET.parse(path)
    world = document.find('world')
    add_ground(world, sim_folder)

    if not bare:
        data = generate(seed)
        add_models(world, data, assets)
        for uri in world.findall('.//mesh/uri'):
            uri.text = 'model://ntounnt_assets/' + Path(uri.text).name
        text = json.dumps(data, ensure_ascii=False, indent=2)
        Path('run/truth.json').write_text(text, encoding='utf-8')

    ET.indent(document)
    document.write(path, encoding='UTF-8', xml_declaration=True)
    print('Мир готов, seed =', seed)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--seed', type=int, default=random.getrandbits(32))
    parser.add_argument('--bare', action='store_true')
    args = parser.parse_args()
    build(args.seed, args.bare)
