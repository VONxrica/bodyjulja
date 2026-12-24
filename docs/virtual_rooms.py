#!/usr/bin/env python3
"""Virtual rooms: rendered photos of rooms whose true size is known to the millimetre.

Jiwoo's room (make_case.py) tests the arithmetic with drawn pictures and simulated clicks.
These rooms test the whole skill: an agent gets nothing but the rendered photos, has to find
the points itself, and its answer is graded against truth.json.

    <python with bpy> docs/virtual_rooms.py            # all rooms → examples/virtual/
    <python with bpy> docs/virtual_rooms.py --room b   # one room
    <python with bpy> docs/virtual_rooms.py --points   # truth.json only, no rendering

Needs Blender; see skills/bodyjulja/scripts/setup_blender.sh. Nothing here is used by the skill itself.
"""
import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills/bodyjulja/scripts"))
try:
    import bpy  # has to come first: the other Blender modules only exist once it is loaded
    import bmesh
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Euler, Matrix, Vector
except ImportError:
    sys.exit("virtual_rooms: run this with the Python that has bpy (see skills/bodyjulja/scripts/setup_blender.sh)")
import blender_scene
import roomspec

SIZE = (1600, 1200)


def item(i, name, category, size, place, facing):
    return {"id": i, "name": name, "category": category, "size": size, "place": place, "facing": facing, "source": "measured", "owned": True}


# Each shot: where the phone is (mm), where it points (yaw: degrees to the left of the far wall; pitch: degrees
# downward; roll), and its lens as a 35 mm equivalent. Points that something stands in front of are found by casting a ray and left out.
ROOMS = {
    "a": {
        "title": "Empty bedroom in daylight",
        "person": {"height": 1680, "shoes": 20, "at": (2050, 3150), "turn": 170},
        "room": {"name": "Virtual room A", "room": {"width": 2900, "depth": 3600, "height": 2350, "source": "measured", "skirting": 12},
                 "doors": [{"wall": "right", "hinge": 3300, "latch": 2500, "height": 2080, "opens": "in", "source": "measured"}],
                 "windows": [{"wall": "far", "from": 850, "width": 1300, "sill": 950, "height": 1200, "source": "measured"}],
                 "fixtures": [{"wall": "right", "at": 2380, "z": 1200, "kind": "switch"}], "furniture": []},
        "shots": [
            {"name": "photo-1", "about": "the person near the window wall", "at": (1050, 160, 1470), "yaw": -8, "pitch": 4, "roll": 0.8, "lens": 26, "person": True},
            {"name": "photo-2", "about": "the whole left wall, from the right near corner", "at": (2760, 150, 1500), "yaw": 60, "pitch": 8, "roll": -1.0, "lens": 26, "person": False},
            {"name": "photo-3", "about": "the right wall with the door, from the far left corner", "at": (160, 3440, 1480), "yaw": 240, "pitch": 7, "roll": 0.6, "lens": 26, "person": False},
        ]},
    "b": {
        "title": "Furnished bedroom, lamp on",
        "evening": True,
        "person": {"height": 1750, "shoes": 25, "at": (1700, 3600), "turn": 185},
        "room": {"name": "Virtual room B", "room": {"width": 3400, "depth": 4200, "height": 2400, "source": "measured", "skirting": 12},
                 "doors": [{"wall": "left", "hinge": 2350, "latch": 1500, "height": 2050, "opens": "in", "source": "measured"}],
                 "windows": [{"wall": "far", "from": 1000, "width": 1400, "sill": 900, "height": 1300, "source": "measured"}],
                 "fixtures": [{"wall": "left", "at": 1380, "z": 1180, "kind": "switch"}],
                 "furniture": [item("old-wardrobe", "Wardrobe", "wardrobe", [1000, 600, 2000], {"right": 0, "far": 40}, "left"),
                               item("old-drawers", "Chest of drawers", "other", [800, 450, 850], {"left": 30, "near": 300}, "right")]},
        "shots": [
            {"name": "photo-1", "about": "the person in front of the window", "at": (1400, 250, 1440), "yaw": -5, "pitch": 5, "roll": -1.1, "lens": 24, "person": True},
            {"name": "photo-2", "about": "the whole left wall with the door, from the right near corner", "at": (3250, 150, 1520), "yaw": 62, "pitch": 8, "roll": 0.9, "lens": 24, "person": False},
            {"name": "photo-3", "about": "the whole near wall, from beside the wardrobe", "at": (2300, 4000, 1500), "yaw": 172, "pitch": 7, "roll": -0.5, "lens": 24, "person": False},
        ]},
    "c": {
        "title": "Large living room, white on white",
        "person": {"height": 1620, "shoes": 10, "at": (1300, 4600), "turn": 175},
        "room": {"name": "Virtual room C", "room": {"width": 4100, "depth": 5300, "height": 2450, "source": "measured", "skirting": 12},
                 "doors": [{"wall": "right", "hinge": 4500, "latch": 3600, "height": 2100, "opens": "in", "source": "measured"}],
                 "windows": [{"wall": "far", "from": 600, "width": 2400, "sill": 300, "height": 1950, "source": "measured"},
                             {"wall": "left", "from": 2300, "width": 1200, "sill": 1000, "height": 1100, "source": "measured"}],
                 "fixtures": [{"wall": "right", "at": 3450, "z": 1200, "kind": "switch"}],
                 "furniture": [item("sofa", "Sofa", "sofa", [1900, 900, 800], {"left": 60, "near": 900}, "right")]},
        "shots": [
            {"name": "photo-1", "about": "the person in front of the large window", "at": (2500, 300, 1380), "yaw": 10, "pitch": 3, "roll": 1.3, "lens": 26, "person": True},
            {"name": "photo-2", "about": "the whole left wall, from the right near corner", "at": (3950, 200, 1450), "yaw": 61, "pitch": 7, "roll": -0.7, "lens": 26, "person": False},
            {"name": "photo-3", "about": "the whole near wall, from the far left corner", "at": (300, 5050, 1420), "yaw": 200, "pitch": 6, "roll": 0.4, "lens": 26, "person": False},
        ]},
}


def solid(scene, name, bm, colour, rough=.7):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    mat = bpy.data.materials.get(colour) or bpy.data.materials.new(colour)
    mat.use_nodes = True
    b = mat.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value, b.inputs["Roughness"].default_value = blender_scene.linear(colour), rough
    me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    return o


def person(scene, p):
    """A plain figure of exactly the stated height, shoes included. The top of the hair is the top of the person."""
    total = p["height"] + p["shoes"]
    k = total / 1740.0
    root = bpy.data.objects.new("Person", None)
    scene.collection.objects.link(root)
    root.location = (p["at"][0] / 1000, p["at"][1] / 1000, 0)
    root.rotation_euler.z = math.radians(p["turn"])

    def tube(name, x, y, z0, z1, r0, r1, colour):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=r0 * k / 1000, radius2=r1 * k / 1000, depth=(z1 - z0) * k / 1000)
        bmesh.ops.translate(bm, verts=bm.verts, vec=(x * k / 1000, y * k / 1000, (z0 + z1) / 2 * k / 1000))
        solid(scene, name, bm, colour).parent = root

    def ball(name, x, y, z, rx, ry, rz, colour, rough=.7):
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=16, radius=1)
        bmesh.ops.scale(bm, verts=bm.verts, vec=(rx * k / 1000, ry * k / 1000, rz * k / 1000))
        bmesh.ops.translate(bm, verts=bm.verts, vec=(x * k / 1000, y * k / 1000, z * k / 1000))
        solid(scene, name, bm, colour, rough).parent = root

    sole = p["shoes"] / k
    for s in (-1, 1):
        ball("shoe", s * 95, 40, sole + 38, 52, 130, 42, "2B2B2E", .5)
        tube("sole", s * 95, 40, 0, sole + 20, 50, 52, "2B2B2E")
        tube("leg", s * 95, 0, sole + 60, 870, 62, 85, "39424E")
        tube("arm", s * 232, 0, 800, 1400, 38, 50, "5C7C99")
        ball("hand", s * 232, 0, 770, 40, 30, 55, "D8B49A")
    tube("hips", 0, 0, 800, 960, 175, 165, "39424E")
    tube("torso", 0, 0, 940, 1410, 165, 205, "5C7C99")
    tube("neck", 0, 0, 1400, 1500, 52, 50, "D8B49A")
    ball("head", 0, 0, 1612, 82, 98, 118, "D8B49A")
    ball("hair", 0, -12, 1740 - 105, 90, 104, 105, "3A2E28", .9)
    return root


def phone(scene, shot):
    cam = bpy.data.cameras.new(shot["name"])
    cam.sensor_fit, cam.sensor_width, cam.lens, cam.clip_start = "HORIZONTAL", 36, shot["lens"], .02
    o = bpy.data.objects.new(shot["name"], cam)
    scene.collection.objects.link(o)
    o.location = [v / 1000 for v in shot["at"]]
    o.rotation_euler = Euler((math.radians(90 - shot["pitch"]), math.radians(shot["roll"]), math.radians(shot["yaw"])), "XYZ")
    return o


def named_points(spec, person_at, total):
    """Things an agent is asked to find, in room millimetres. Floor corners are where the skirting meets the floor: that is what a photo shows."""
    L, k = spec.layout(), spec.skirting
    W, D, H = L.W, L.D, L.H
    out = {}
    for name, (x, y) in {"near-left": (0, 0), "near-right": (W, 0), "far-left": (0, D), "far-right": (W, D)}.items():
        out[f"floor corner {name}"] = (x + (k if x == 0 else -k), y + (k if y == 0 else -k), 0), f"where the two skirting boards meet the floor in the {name} corner"
        out[f"ceiling corner {name}"] = (x, y, H), f"where the two walls meet the ceiling in the {name} corner"
    if person_at:
        out["person feet"] = (*person_at, 0), "the floor midway between the person's shoes"
        out["person head"] = (*person_at, total), "the very top of the person's hair"
    for i, w in enumerate(L.windows):
        (ox, oy), (ax, ay), _ = L.wall_frame(w["wall"])
        for side, u in (("left", w["from"]), ("right", w["from"] + w["width"])):
            for end, z in (("bottom", w["sill"]), ("top", w["sill"] + w["height"])):
                out[f"window {i + 1} {end} {side}"] = (ox + ax * u, oy + ay * u, z), f"the {end} {side} corner of the window opening in the {w['wall']} wall, {side} as seen from inside the room facing that wall"
    for i, d in enumerate(L.doors):
        (ox, oy), (ax, ay), _ = L.wall_frame(d["wall"])
        u = d["hinge"] + d["dir"] * d["leaf"]  # the hinge side is left out: the open leaf stands on it
        for end, z in (("bottom", 0), ("top", d["height"])):
            out[f"door {i + 1} {end} latch side"] = (ox + ax * u, oy + ay * u, z), f"the {end} corner of the door opening on the latch side ({d['wall']} wall)"
    return out


def make(key, out, render=True, samples=64):
    r = ROOMS[key]
    spec = roomspec.Spec(r["room"])
    scene, _, _ = blender_scene.build(spec)
    scene.render.engine, scene.cycles.use_denoising = "CYCLES", True
    scene.view_settings.view_transform, scene.view_settings.exposure = "AgX", .9 if r.get("evening") else .35
    if r.get("evening"):
        scene.world.node_tree.nodes["Background"].inputs[1].default_value = .05
        for o in scene.objects:
            if o.type == "LIGHT":
                o.data.energy *= .15 if o.name.startswith("Daylight") else 3.0
                if not o.name.startswith("Daylight"):
                    o.data.color = (1, .86, .68)
    p = r["person"]
    total = p["height"] + p["shoes"]
    figure = person(scene, p)
    points = named_points(spec, p["at"], total)
    folder = out / f"room-{key}"
    folder.mkdir(parents=True, exist_ok=True)
    truth = {"title": r["title"], "note": "Rendered, not photographed. Sizes in mm, pixels counted from the top left of a 1600 x 1200 picture.",
             "person": {"height_mm": p["height"], "footwear_mm": p["shoes"]},
             "room": {k: spec.room[k].mm for k in ("width", "depth", "height")}, "skirting": spec.skirting,
             "doors": r["room"]["doors"], "windows": r["room"]["windows"], "fixtures": r["room"]["fixtures"], "furniture": r["room"]["furniture"], "photos": {}}
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = *SIZE, 100
    scene.render.image_settings.file_format, scene.render.image_settings.quality = "JPEG", 88
    if render:
        scene.cycles.device = "GPU" if blender_scene.use_gpu() else "CPU"
        scene.cycles.samples = samples
    for shot in r["shots"]:
        cam = phone(scene, shot)
        scene.camera = cam
        for o in [figure, *figure.children]:
            o.hide_render = o.hide_viewport = not shot["person"]
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        seen, hidden = {}, []
        for name, (xyz, how) in points.items():
            if name.startswith("person") and not shot["person"]:
                continue
            u, v, depth = world_to_camera_view(scene, cam, Vector(xyz) / 1000)
            if depth > .1 and .01 < u < .99 and .01 < v < .99:
                ray = Vector(xyz) / 1000 - cam.location
                if scene.ray_cast(graph, cam.location, ray.normalized(), distance=ray.length - .04)[0]:
                    hidden.append(name)  # something stands in front of it
                    continue
                seen[name] = {"px": [round(u * SIZE[0], 1), round((1 - v) * SIZE[1], 1)], "mm": [round(c) for c in xyz], "how": how}
        truth["photos"][shot["name"]] = {"about": shot["about"], "camera": {k: shot[k] for k in ("at", "yaw", "pitch", "roll", "lens")}, "points": seen, "hidden": hidden}
        if render:
            scene.render.filepath = str(folder / f"{shot['name']}.jpg")
            bpy.ops.render.render(write_still=True)
            print(f"→ {scene.render.filepath}")
    (folder / "truth.json").write_text(json.dumps(truth, indent=1), encoding="utf-8")
    print(f"→ {folder / 'truth.json'}")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--room", choices=sorted(ROOMS), action="append")
    p.add_argument("--out", default=str(ROOT / "examples/virtual"))
    p.add_argument("--points", action="store_true", help="write truth.json without rendering")
    p.add_argument("--samples", type=int, default=64)
    a = p.parse_args(argv)
    for key in a.room or sorted(ROOMS):
        make(key, Path(a.out), not a.points, a.samples)


if __name__ == "__main__":
    main()
