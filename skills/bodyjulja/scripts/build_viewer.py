#!/usr/bin/env python3
"""Build one self-contained HTML file with a 3D model of the room you can turn around.

Needs nothing but Python: no Blender, no server, no network. Renders made elsewhere can be
added as extra tabs.

    python3 build_viewer.py --room room.json --out out
    python3 build_viewer.py --room room.json --out out --photo "From the door=out/entry.png" --pano out/pano.png
"""
import argparse
import base64
import json
import math
import mimetypes
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import roomspec
import validate_fit as fit
import version

TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "viewer.html"
W = {"en": {"items": "Furniture", "now": "Now", "breaks": "Too small for", "breaks_max": "Too large for", "breaks_off": "Too far off for", "view3d": "3D", "viewTop": "From above", "viewDoor": "From the door", "door": "Door", "zones": "Space needed to use it",
            "s_measure": "measure first", "s_conflict": "does not fit", "measured": "Measured", "manufacturer": "Manufacturer spec", "estimated": "Estimated size",
            "hint": "3D room. Drag to turn, scroll to zoom, arrow keys also work.", "nogl": "This browser cannot show 3D (WebGL is off)."},
     "ko": {"items": "가구", "now": "현재", "breaks": "모자라면 걸리는 곳", "breaks_max": "넘으면 걸리는 곳", "breaks_off": "벗어나면 걸리는 곳", "view3d": "3D", "viewTop": "위에서", "viewDoor": "문에서", "door": "문 열기", "zones": "사용할 때 필요한 공간",
            "s_measure": "먼저 재보기", "s_conflict": "안 맞음", "measured": "실측", "manufacturer": "제조사 규격", "estimated": "추정 크기",
            "hint": "3D 방. 끌어서 돌리고, 스크롤로 확대해요. 화살표 키도 됩니다.", "nogl": "이 브라우저에서는 3D를 볼 수 없어요 (WebGL 꺼짐)."}}
THICK = 90.0


def wall_boxes(L, wall):
    """The wall cut into boxes around its doors and windows, plus frames and glass."""
    n = L.wall_length(wall)

    def put(a, b, z0, z1, col, v0=-THICK, v1=0.0, alpha=1):
        r = {"near": (a, b, v0, v1), "far": (a, b, L.D - v1, L.D - v0), "left": (v0, v1, a, b), "right": (L.W - v1, L.W - v0, a, b)}[wall]
        return [*r, z0, z1, col, alpha]

    holes = [(d["lo"], d["hi"], 0.0, min(d["height"], L.H), "door") for d in L.doors if d["wall"] == wall]
    holes += [(w["from"], w["from"] + w["width"], w["sill"], min(w["sill"] + w["height"], L.H), "window") for w in L.windows if w["wall"] == wall]
    boxes, glass, pos = [], [], 0.0 if wall in ("left", "right") else -THICK
    end = n if wall in ("left", "right") else n + THICK
    for a, b, z0, z1, kind in sorted(holes):
        if a > pos:
            boxes.append(put(pos, a, 0, L.H, "wall"))
        if z0 > 0:
            boxes.append(put(a, b, 0, z0, "wall"))
        if z1 < L.H:
            boxes.append(put(a, b, z1, L.H, "wall"))
        f = 38
        if kind == "window":
            m = (a + b) / 2
            boxes += [put(a, b, z0, z0 + f, "frame", -70, -10), put(a, b, z1 - f, z1, "frame", -70, -10),
                      put(a, a + f, z0 + f, z1 - f, "frame", -70, -10), put(b - f, b, z0 + f, z1 - f, "frame", -70, -10), put(m - f / 2, m + f / 2, z0 + f, z1 - f, "frame", -60, -20)]
            glass.append(put(a + f, b - f, z0 + f, z1 - f, "pane", -44, -38, .35))
        pos = max(pos, b)
    if pos < end:
        boxes.append(put(pos, end, 0, L.H, "wall"))
    for s in L.spec.fixtures:
        if s["wall"] == wall:
            boxes.append(put(s["at"] - 38, s["at"] + 38, s["z"] - 60, s["z"] + 60, "plate", 0, 12))
    return {"wall": wall, "boxes": boxes, "glass": glass}


def door_data(L, d):
    (ox, oy), (ax, ay), (ix, iy) = L.wall_frame(d["wall"])
    h, s = d["hinge"], d["dir"]
    hx, hy = ox + ax * h, oy + ay * h
    a, b = sorted((h + s * 4, h + s * (d["leaf"] - 4)))
    r = {"near": (a, b, -40, 0), "far": (a, b, L.D, L.D + 40), "left": (-40, 0, a, b), "right": (L.W, L.W + 40, a, b)}[d["wall"]]
    grip = h + s * (d["leaf"] - 70)
    g0, g1 = sorted((grip, grip - s * 110))
    g = {"near": (g0, g1, 0, 45), "far": (g0, g1, L.D - 45, L.D), "left": (0, 45, g0, g1), "right": (L.W - 45, L.W, g0, g1)}[d["wall"]]
    side = 1 if d["opens"] == "in" else -1
    cross = (ax * s) * (iy * side) - (ay * s) * (ix * side)
    mid = (d["lo"] + d["hi"]) / 2
    return {"wall": d["wall"], "hinge": [hx, hy], "angle": math.copysign(math.pi / 2, cross), "slide": d["opens"] == "slide",
            "stand": [ox + ax * mid + ix * 120, oy + ay * mid + iy * 120],
            "boxes": [[*r, 6, d["height"] - 4, "door", 1], [*g, 985, 1010, "metal", 1]]}


def embed(path, width):
    path = Path(path)
    if not path.is_file():
        raise SystemExit(f"build_viewer: {path} not found")
    data, mime = path.read_bytes(), mimetypes.guess_type(path.name)[0] or "image/png"
    if shutil.which("ffmpeg") and len(data) > 300_000:
        with tempfile.TemporaryDirectory() as tmp:
            jpg = Path(tmp) / "i.jpg"
            if subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-vf", f"scale='min({width},iw)':-2", "-q:v", "4", str(jpg)]).returncode == 0:
                data, mime = jpg.read_bytes(), "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(data).decode()


def build(spec, photos=(), pano=None):
    res, L = fit.evaluate(spec), spec.layout()
    report = fit.report_json(spec, res)
    state = {c["id"]: c["status"] for c in report["checks"]}
    items = []
    for b in L.boxes:
        it = b.item
        items.append({"id": it.id, "name": it.name, "size": it.size, "source": it.source, "url": it.url, "status": res["items"][it.id],
                      "product": " ".join(x for x in (it.raw.get("brand"), it.raw.get("model")) if x),
                      "box": [b.x0, b.x1, b.y0, b.y1, b.z0, b.z1], "parts": [list(p) for p in roomspec.placed_parts(b)]})
    data = {"name": spec.name, "room": {"w": L.W, "d": L.D, "h": L.H}, "walls": [wall_boxes(L, w) for w in roomspec.WALLS], "items": items,
            "doors": [door_data(L, d) for d in L.doors], "report": report, "text": {**W.get(spec.lang, W["en"]), **{k: v for k, v in fit.words(spec).items() if k.startswith("v_") or k in ("h_first", "h_size")}},
            "zones": [{"rect": clip(L, L.zone(b, a["side"], a["mm"])), "status": state.get(f"access:{b.item.id}|{i}", "fits")} for b in L.boxes for i, a in enumerate(b.item.access)],
            "photos": [{"label": l, "src": embed(p, 1600)} for l, p in photos], "pano": embed(pano, 4096) if pano else None}
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    title = spec.name.replace("&", "&amp;").replace("<", "&lt;")
    return TEMPLATE.read_text(encoding="utf-8").replace("__LANG__", "ko" if spec.lang == "ko" else "en").replace("__TITLE__", title).replace("__DATA__", blob)


def clip(L, r):
    return [max(r[0], 0), min(r[1], L.W), max(r[2], 0), min(r[3], L.D)]


def main():
    p = argparse.ArgumentParser(description="Build a self-contained interactive 3D viewer from room.json.")
    version.flag(p)
    p.add_argument("--room", required=True, help="room.json")
    p.add_argument("--out", default="out", help="output folder")
    p.add_argument("--photo", action="append", default=[], metavar="LABEL=FILE", help="add a render as a tab; repeatable")
    p.add_argument("--pano", help="equirectangular 360° image")
    a = p.parse_args()
    try:
        spec = roomspec.load(a.room)
    except roomspec.SpecError as e:
        print(f"build_viewer: {e}", file=sys.stderr)
        sys.exit(2)
    if any("=" not in x for x in a.photo):
        p.error("--photo takes LABEL=FILE")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    f = out / "viewer.html"
    f.write_text(build(spec, [x.split("=", 1) for x in a.photo], a.pano), encoding="utf-8")
    print(f"→ {f} ({f.stat().st_size / 1024:,.0f} KB)")


if __name__ == "__main__":
    main()
