#!/usr/bin/env python3
"""Optional: build a lit Blender scene from room.json and render it.

Room, openings and furniture come out at exact size, with simple furniture shapes. Use it
as the base for detailed models: every product is one parent object named after its id.

    blender -b -P blender_scene.py -- --room room.json --out out          # installed Blender
    .venv-blender/bin/python blender_scene.py --room room.json --out out  # pip bpy

Writes room.blend and room.glb. Add --render for far.png and door.png, --pano for pano.png.
"""
import argparse
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import bpy
    from mathutils import Vector
except ImportError:
    sys.exit("blender_scene: run this inside Blender, or with the Python that has bpy (see setup_blender.sh)")
import build_viewer
import roomspec

COLOURS = {  # name: (hex, roughness, metallic)
    "wood": ("CDAE88", .45, 0), "white": ("F2F2F0", .4, 0), "panel": ("E8E8E5", .42, 0), "metal": ("C6C9CC", .35, .6), "dark": ("1E2226", .4, .1),
    "glass": ("2E3A42", .12, .2), "linen": ("F1EFEA", .9, 0), "fabric": ("7D8F9C", .92, 0), "wall": ("ECEBE7", .88, 0), "ceiling": ("F0EFEC", .9, 0),
    "floor": ("D3B792", .42, 0), "frame": ("CFCFCA", .35, 0), "door": ("EBE8E1", .45, 0), "plate": ("F7F7F5", .35, 0), "skirting": ("C2BAAD", .45, 0)}


def linear(h):
    return tuple(((int(h[i:i + 2], 16) / 255 + .055) / 1.055) ** 2.4 for i in (0, 2, 4)) + (1,)


class Scene:
    def __init__(self):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.scene = bpy.context.scene
        self.scene.unit_settings.system = "METRIC"
        self.scene.unit_settings.length_unit = "MILLIMETERS"
        self.mats, self.group = {}, None

    def collection(self, name):
        self.group = bpy.data.collections.new(name)
        self.scene.collection.children.link(self.group)
        return self.group

    def material(self, name):
        if name not in self.mats:
            hexa, rough, metal = COLOURS.get(name, COLOURS["panel"])
            m = bpy.data.materials.new(name)
            m.use_nodes = True
            b = m.node_tree.nodes["Principled BSDF"]
            b.inputs["Base Color"].default_value = linear(hexa)
            b.inputs["Roughness"].default_value = rough
            b.inputs["Metallic"].default_value = metal
            self.mats[name] = m
        return self.mats[name]

    def add(self, name, data=None, parent=None):
        o = bpy.data.objects.new(name, data)
        self.group.objects.link(o)
        o.parent = parent
        return o

    def box(self, name, x0, x1, y0, y1, z0, z1, mat, bevel=0.0, parent=None, origin=(0, 0, 0)):
        """Box from millimetre limits; `origin` is the parent's position."""
        v = [((x - origin[0]) / 1000, (y - origin[1]) / 1000, (z - origin[2]) / 1000) for z in (z0, z1) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        me = bpy.data.meshes.new(name)
        me.from_pydata(v, [], [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
        me.materials.append(self.material(mat) if isinstance(mat, str) else mat)
        o = self.add(name, me, parent)
        if bevel:
            m = o.modifiers.new("Soft edges", "BEVEL")
            m.width, m.segments = min(bevel, min(x1 - x0, y1 - y0, z1 - z0) * .4) / 1000, 3
        return o


def build(spec):
    s, L = Scene(), spec.layout()
    T = build_viewer.THICK

    s.collection("01 Floor")
    rnd, plank = random.Random(4), []
    for i in range(4):
        m = s.material("floor").copy()
        c = [v * (0.93 + .05 * i) for v in linear(COLOURS["floor"][0])[:3]]
        m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*c, 1)
        plank.append(m)
    s.box("Subfloor", -T, L.W + T, -T, L.D + T, -60, -12, "skirting")
    for i in range(math.ceil(L.W / 140)):
        y = -rnd.uniform(0, 1200)
        while y < L.D:
            a, b = max(y, 0), min(y + 1200, L.D)
            if b - a > 2:
                s.box("Plank", i * 140 + .4, min((i + 1) * 140, L.W) - .4, a + .4, b - .4, -12, 0, rnd.choice(plank), .4)
            y += 1200

    s.collection("02 Walls")
    panes = []
    for wall in roomspec.WALLS:
        w = build_viewer.wall_boxes(L, wall)
        for x0, x1, y0, y1, z0, z1, col, _ in w["boxes"]:
            s.box(f"{wall} {col}", x0, x1, y0, y1, z0, z1, col, 2 if col != "wall" else 0)
        panes += w["glass"]
        gaps = sorted((d["lo"], d["hi"]) for d in L.doors if d["wall"] == wall) + [(L.wall_length(wall),) * 2]
        pos, k = 0.0, spec.skirting
        for a, b in gaps:
            if a - pos > 1 and k > 0:
                r = {"near": (pos, a, 0, k), "far": (pos, a, L.D - k, L.D), "left": (0, k, pos, a), "right": (L.W - k, L.W, pos, a)}[wall]
                s.box(f"{wall} skirting", *r, 0, 60, "skirting", 1.5)
            pos = b
    glass = bpy.data.materials.new("window glass")
    glass.use_nodes = True
    b = glass.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value, b.inputs["Alpha"].default_value, b.inputs["Roughness"].default_value = (.8, .92, .97, 1), .12, .05
    for x0, x1, y0, y1, z0, z1, *_ in panes:
        s.box("Glass", x0, x1, y0, y1, z0, z1, glass).visible_shadow = False

    s.collection("03 Doors")
    for i, d in enumerate(L.doors):
        info = build_viewer.door_data(L, d)
        hx, hy = info["hinge"]
        pivot = s.add(f"Door {i + 1} hinge")
        pivot.location = (hx / 1000, hy / 1000, 0)
        pivot.empty_display_size = .1
        for x0, x1, y0, y1, z0, z1, col, _ in info["boxes"]:
            s.box(f"Door {i + 1} {col}", x0, x1, y0, y1, z0, z1, col, 2, pivot, (hx, hy, 0))
        if not info["slide"]:
            pivot.rotation_euler.z = info["angle"]

    for n, bx in enumerate(L.boxes):
        s.collection(f"{n + 10} {bx.item.name}")
        org = ((bx.x0 + bx.x1) / 2, (bx.y0 + bx.y1) / 2, bx.z0)
        root = s.add(bx.item.id)
        root.location = [v / 1000 for v in org]
        root.empty_display_size = .15
        root["size_mm"], root["source"] = bx.item.size, bx.item.source
        soft = {"linen": 35, "fabric": 30}
        for x0, x1, y0, y1, z0, z1, col in roomspec.placed_parts(bx):
            s.box(f"{bx.item.id} {col}", x0, x1, y0, y1, z0, z1, col, soft.get(col, 4), root, org)

    hidden = s.collection("04 Ceiling and light")
    s.box("Ceiling", -T, L.W + T, -T, L.D + T, L.H, L.H + 30, "ceiling")

    def area(name, loc, target, sx, sy, power, colour):
        l = bpy.data.lights.new(name, "AREA")
        l.shape, l.size, l.size_y, l.energy, l.color = "RECTANGLE", sx, sy, power, colour
        o = s.add(name, l)
        o.location = loc
        o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        o.visible_camera = False

    W, D, H = L.W / 1000, L.D / 1000, L.H / 1000
    area("Ceiling light", (W / 2, D / 2, H - .03), (W / 2, D / 2, 0), .5, .5, 14 * W * D / 4, (1, .97, .92))
    for w in L.windows:
        (ox, oy), (ax, ay), (ix, iy) = L.wall_frame(w["wall"])
        m, z = w["from"] + w["width"] / 2, (w["sill"] + w["height"] / 2) / 1000
        px, py = (ox + ax * m - ix * 250) / 1000, (oy + ay * m - iy * 250) / 1000
        area("Daylight", (px, py, z + .2), (px + ix, py + iy, z - .35), w["width"] / 1000, w["height"] / 1000, 45 * w["width"] * w["height"] / 1e6, (.86, .93, 1))
    world = bpy.data.worlds.new("Sky")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (.82, .9, 1, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = .9
    s.scene.world = world

    s.collection("05 Cameras")
    cams = {}

    def camera(name, loc, target, lens):
        c = bpy.data.cameras.new(name)
        c.lens, c.clip_start = lens, .02
        o = s.add(name, c)
        o.location = loc
        o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        cams[name] = o
        return c

    # Stand in whichever corners are free of tall furniture, at eye level.
    tall = [b.rect for b in L.boxes if b.z1 > 1200]

    def corner(y, look_y):
        free = [x for x in (.35, W / 2, W - .35) if not any(r[0] - 150 < x * 1000 < r[1] + 150 and r[2] - 150 < y * 1000 < r[3] + 150 for r in tall)]
        x = (free or [W / 2])[0]
        return (x, y, 1.45), (W - x if abs(x - W / 2) > .1 else x, look_y, 1.05)
    camera("far", *corner(.25, D), 17)
    camera("door", *corner(D - .25, 0), 17)
    c = camera("pano", (W / 2, D / 2, 1.45), (W / 2, D, 1.45), 18)
    c.type = "PANO"
    c.panorama_type = "EQUIRECTANGULAR"
    s.scene.camera = cams["far"]
    return s.scene, cams, hidden


def use_gpu():
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
        except TypeError:
            continue
        found = [d for d in prefs.devices if d.type == kind]
        if found:
            for d in prefs.devices:
                d.use = d.type == kind
            return kind
    return None


def render(scene, cam, path, width, samples, ratio):
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = width, round(width * ratio)
    scene.cycles.samples = samples
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    print(f"→ {path}")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description="Build and optionally render a Blender scene from room.json.")
    p.add_argument("--room", required=True)
    p.add_argument("--out", default="out")
    p.add_argument("--render", action="store_true", help="render far.png and door.png")
    p.add_argument("--pano", action="store_true", help="render pano.png (360°)")
    p.add_argument("--width", type=int, default=720, help="720 for a look, 1600 for a final image")
    p.add_argument("--samples", type=int, default=16, help="16 for a look, 64 for a final image")
    a = p.parse_args(argv)
    try:
        spec = roomspec.load(a.room)
    except roomspec.SpecError as e:
        sys.exit(f"blender_scene: {e}")
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    scene, cams, hidden = build(spec)
    scene.render.engine = "CYCLES"
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = .25
    scene.render.image_settings.file_format = "PNG"
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "room.blend"))
    hidden.hide_viewport = True  # an open top makes the GLB usable in web viewers
    bpy.ops.export_scene.gltf(filepath=str(out / "room.glb"), export_format="GLB", use_visible=True, export_apply=True, export_extras=True)
    hidden.hide_viewport = False
    print(f"→ {out}/room.blend, room.glb")
    if a.render or a.pano:
        scene.cycles.device = "GPU" if use_gpu() else "CPU"
    if a.render:
        for name in ("far", "door"):
            render(scene, cams[name], out / f"{name}.png", a.width, a.samples, .8)
    if a.pano:
        render(scene, cams["pano"], out / "pano.png", a.width * 2, a.samples, .5)


if __name__ == "__main__":
    main()
