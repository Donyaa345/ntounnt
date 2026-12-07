import random
import xml.etree.ElementTree as ET
from math import atan2, cos, dist, pi, radians, sin
from pathlib import Path


STATES = {"black": "Исправен", "brown": "Износ", "red": "Дефект"}
SLOTS = {1: (0.6, 1.2), 2: (-0.6, 1.2), 3: (-0.6, 0.9), 4: (0.6, 0.9)}
LENGTH = 0.15

MATERIALS = {
    "steel": (0.62, 0.65, 0.70, 0.15),
    "web": (0.48, 0.51, 0.56, 0.16),
    "shoe": (0.37, 0.41, 0.47, 0.15),
    "nuts": (0.78, 0.82, 0.85, 0.16),
    "metal": (0.54, 0.58, 0.61, 0.15),
    "wire": (0.21, 0.24, 0.27, 0.08),
    "black": (0.019, 0.019, 0.019, 0.14),
    "brown": (0.45, 0.145, 0.048, 0.42),
    "red": (0.91, 0.022, 0.016, 0.52),
    "blue": (0.010, 0.046, 0.96, 0.65)
}


def generate(seed):
    rng = random.Random(seed)
    angle = radians(rng.uniform(-55, 55))
    length = rng.uniform(5, 10)
    middle = rng.uniform(2.3, length - 2.3)
    distances = [0, middle, length]

    colors = []
    while len(set(colors)) < 3:
        colors = rng.choices(list(STATES), k=12)

    towers = []
    for i in range(3):
        parts = []
        for number in range(1, 5):
            color = colors.pop()
            parts.append({"number": number, "color": color, "state": STATES[color]})

        towers.append({
            "id": i + 1,
            "x": 3 + distances[i] * cos(angle),
            "y": distances[i] * sin(angle),
            "yaw": atan2(-sin(angle), -cos(angle)),
            "insulators": parts
        })
    return {"seed": seed, "towers": towers}


def numbers(*values):
    result = []
    for value in values:
        result.append(format(value, ".9g"))
    return " ".join(result)


def add_model(world, name, x, y, z, yaw):
    model = ET.SubElement(world, "model", name=name)
    ET.SubElement(model, "static").text = "true"
    ET.SubElement(model, "pose").text = numbers(x, y, z, 0, 0, yaw)
    return ET.SubElement(model, "link", name="body")


def add_visual(link, name, color):
    visual = ET.SubElement(link, "visual", name=name)
    shadow = color not in ("nuts", "metal", "wire")
    ET.SubElement(visual, "cast_shadows").text = str(shadow).lower()

    material = ET.SubElement(visual, "material")
    r, g, b, light = MATERIALS[color]
    ET.SubElement(material, "ambient").text = numbers(r, g, b, 1)
    ET.SubElement(material, "diffuse").text = numbers(r, g, b, 1)
    ET.SubElement(material, "emissive").text = numbers(r * light, g * light, b * light, 1)
    shine = 0.22
    if color in STATES or color == "blue":
        shine = 0.025
    ET.SubElement(material, "specular").text = numbers(shine, shine, shine, 1)
    return visual


def add_mesh(link, name, color, path):
    visual = add_visual(link, name, color)
    geometry = ET.SubElement(visual, "geometry")
    mesh = ET.SubElement(geometry, "mesh")
    ET.SubElement(mesh, "uri").text = "file://" + path.as_posix()


def add_box(link, name, z, width, depth, height):
    collision = ET.SubElement(link, "collision", name=name)
    ET.SubElement(collision, "pose").text = numbers(0, 0, z, 0, 0, 0)
    geometry = ET.SubElement(collision, "geometry")
    box = ET.SubElement(geometry, "box")
    ET.SubElement(box, "size").text = numbers(width, depth, height)


def wire_end(tower, number):
    side, height = SLOTS[number]
    x = tower["x"] - side * sin(tower["yaw"])
    y = tower["y"] + side * cos(tower["yaw"])
    return x, y, height - LENGTH


def add_tower(world, tower, folder):
    tower_id = tower["id"]
    yaw = tower["yaw"]
    link = add_model(world, f"tower_{tower_id}", tower["x"], tower["y"], 0, yaw)
    add_mesh(link, "steel", "steel", folder / "tower_steel.stl")
    add_mesh(link, "web", "web", folder / "tower_web.stl")
    add_mesh(link, "shoe", "shoe", folder / "tower_shoe.stl")
    add_mesh(link, "nuts", "nuts", folder / "tower_nuts.stl")
    add_mesh(link, "blue", "blue", folder / "tower_blue.stl")

    add_box(link, "shaft_0", 0.25, 0.6, 0.6, 0.5)
    add_box(link, "shaft_1", 0.75, 0.47, 0.47, 0.5)
    add_box(link, "shaft_2", 1.25, 0.34, 0.34, 0.5)
    add_box(link, "crossarm_0", 0.95, 0.07, 1.2, 0.1)
    add_box(link, "crossarm_1", 1.25, 0.07, 1.2, 0.1)

    for part in tower["insulators"]:
        number = part["number"]
        x, y, z = wire_end(tower, number)
        name = f"insulator_{tower_id}_{number}"
        link = add_model(world, name, x, y, z + LENGTH, yaw)
        add_mesh(link, "porcelain", part["color"], folder / "insulator_porcelain.stl")
        add_mesh(link, "metal", "metal", folder / "insulator_metal.stl")
        add_box(link, "porcelain", -LENGTH / 2, 0.1, 0.1, LENGTH)


def add_span(world, index, first, second):
    link = add_model(world, f"span_{index}", 0, 0, 0, 0)
    for number in range(1, 5):
        start = wire_end(first, number)
        end = wire_end(second, number)
        x1, y1, z = start
        x2, y2, _ = end
        x = (x1 + x2) / 2
        y = (y1 + y2) / 2
        angle = atan2(y2 - y1, x2 - x1)

        wire = add_visual(link, f"wire_{number}", "wire")
        ET.SubElement(wire, "pose").text = numbers(x, y, z, 0, pi / 2, angle)
        geometry = ET.SubElement(wire, "geometry")
        cylinder = ET.SubElement(geometry, "cylinder")
        ET.SubElement(cylinder, "radius").text = ".005"
        ET.SubElement(cylinder, "length").text = numbers(dist(start, end))


def add_models(world, data, mesh_dir):
    folder = Path(mesh_dir).resolve()
    towers = data["towers"]
    for tower in towers:
        add_tower(world, tower, folder)
    add_span(world, 1, towers[0], towers[1])
    add_span(world, 2, towers[1], towers[2])
