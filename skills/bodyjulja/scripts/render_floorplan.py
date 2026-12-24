#!/usr/bin/env python3
"""Draw a to-scale floor plan (SVG) from room.json, coloured by the fit verdict.

    python3 render_floorplan.py --room room.json --out out
"""
import argparse
import sys
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
import roomspec
import validate_fit as fit
import version

FILL = {"bed": "#DFE6EE", "desk": "#EBDCC3", "table": "#EBDCC3", "wardrobe": "#E7E9EA", "shelf": "#EBDCC3", "chair": "#D3DAE0",
        "sofa": "#DCE3DA", "pc": "#3B444C", "monitor": "#3B444C"}
SRC = {"measured": "#1F8A5B", "manufacturer": "#2B62D9", "estimated": "#C98A00"}
STATUS = {"fits": "#5C6B76", "measure": "#C98A00", "conflict": "#D03A2F"}
INK, SOFT, LINE = "#1B262E", "#5C6B76", "#D5DBDF"
W = {"en": {"est": "estimated", "win": "window, sill {v:,}", "door": "door {v:,}", "legend": "Furniture", "src": "Where each size comes from",
            "measured": "Measured", "manufacturer": "Manufacturer spec, linked", "estimated": "Estimated", "clear": "Space needed to use it", "first": "Measure first", "outlet": "outlet / switch"},
     "ko": {"est": "추정", "win": "창문, 창턱 {v:,}", "door": "문 {v:,}", "legend": "가구", "src": "치수 출처",
            "measured": "실측", "manufacturer": "제조사 규격 (링크 확인)", "estimated": "추정", "clear": "사용할 때 필요한 공간", "first": "먼저 잴 곳", "outlet": "콘센트 · 스위치"}}


def text_width(s, size):
    return sum(size * (1.0 if ord(c) > 0x1100 else 0.3 if c in " .,:·" else 0.58) for c in s)


def shorten(s, size, room):
    if text_width(s, size) <= room:
        return s
    while s and text_width(s + "…", size) > room:
        s = s[:-1]
    return s.rstrip() + "…" if len(s) > 1 else ""


def render(spec, res):
    t, ft = W.get(spec.lang, W["en"]), fit.words(spec)
    L = spec.layout()
    k = min(560.0 / L.W, 640.0 / L.D)
    left, top = 92.0, 144.0
    rw, rd = L.W * k, L.D * k
    X, Y = (lambda x: left + x * k), (lambda y: top + (L.D - y) * k)
    out = []

    def rect(x0, x1, y0, y1, **a):
        extra = " ".join(f'{n.replace("_", "-")}="{v}"' for n, v in a.items())
        out.append(f'<rect x="{X(x0):.1f}" y="{Y(y1):.1f}" width="{(x1 - x0) * k:.1f}" height="{(y1 - y0) * k:.1f}" {extra}/>')

    def text(x, y, s, size=12, fill=INK, anchor="start", weight=400, extra=""):
        out.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}" {extra}>{escape(str(s))}</text>')

    # Title and verdict
    text(36, 44, spec.name, 21, weight=700)
    vcol = {"fits": SRC["measured"], "measure": "#9A6A00", "conflict": STATUS["conflict"], "empty": SOFT}[res["verdict"]]
    text(36, 70, ft["v_" + res["verdict"]], 14, vcol, weight=700)
    first = " · ".join(f"{fit.length_name(spec, ft, m['length'])} {fit.need_text(ft, m)}" for m in res["measure_first"][:3])
    first = first or " · ".join(fit.size_text(spec, ft, m) for m in res["sizes"][:2])
    if res["verdict"] == "empty":
        first = ft["s_empty"]
    if first:
        text(36 + text_width(ft["v_" + res["verdict"]], 14) + 14, 70, first, 13, SOFT)

    # Floor, usage zones, furniture
    wall = 11
    out.append(f'<rect x="{left - wall:.1f}" y="{top - wall:.1f}" width="{rw + 2 * wall:.1f}" height="{rd + 2 * wall:.1f}" fill="{INK}"/>')
    rect(0, L.W, 0, L.D, fill="#FFFFFF")
    for g in range(500, int(L.W), 500):
        out.append(f'<path d="M{X(g):.1f} {Y(0):.1f}V{Y(L.D):.1f}" stroke="#EEF1F3"/>')
    for g in range(500, int(L.D), 500):
        out.append(f'<path d="M{X(0):.1f} {Y(g):.1f}H{X(L.W):.1f}" stroke="#EEF1F3"/>')
    status = {}
    for r in res["rows"]:
        if r["check"].kind == "access":
            status[r["check"].id[7:]] = r["status"]
    for b in L.boxes:
        for i, a in enumerate(b.item.access):
            x0, x1, y0, y1 = L.zone(b, a["side"], a["mm"])
            st = status.get(f"{b.item.id}|{i}", "fits")
            col = STATUS["conflict"] if st == "conflict" else "#C98A00" if st == "measure" else "#6F97B5"
            rect(max(x0, 0), min(x1, L.W), max(y0, 0), min(y1, L.D), fill=col, fill_opacity=.1, stroke=col, stroke_width=1, stroke_dasharray="3 4", stroke_opacity=.75)
    order = sorted(range(len(L.boxes)), key=lambda i: L.boxes[i].z0)
    for i in order:
        b = L.boxes[i]
        st, dark = res["items"][b.item.id], b.item.category in ("pc", "monitor")
        bad = st == "conflict"
        rect(*b.rect, rx=7 if b.item.movable else 2, fill=FILL.get(b.item.category, "#E7E9EA"), stroke=STATUS["conflict"] if bad else "#7C8A94", stroke_width=2.2 if bad else 1.1)
        # a thin bar marks the front, so rotation mistakes are visible
        x0, x1, y0, y1 = b.rect
        e = 14 / k * .35
        front = {"near": (x0, x1, y0, y0 + e), "far": (x0, x1, y1 - e, y1), "left": (x0, x0 + e, y0, y1), "right": (x1 - e, x1, y0, y1)}[b.item.facing]
        rect(*front, fill="#7C8A94", fill_opacity=.55)
        w, h = (x1 - x0) * k, (y1 - y0) * k
        cx, ink = X((x0 + x1) / 2), "#FFFFFF" if dark else INK
        above = [o.rect for o in L.boxes if o.z0 >= b.z1 - 5]
        spots = [y0 + (y1 - y0) * f for f in (.5, .72, .28, .86, .14)]  # keep the label clear of things standing on it
        cy = Y(next((s for s in spots if not any(r[0] < x1 and r[1] > x0 and r[2] - 22 / k < s < r[3] + 22 / k for r in above)), spots[0]))
        label = shorten(f"{i + 1}. {b.item.name}", 12, w - 14)
        if h >= 44 and w >= 74 and not label.endswith("…"):
            text(cx, cy - 2, label, 12, ink, "middle", 600)
            text(cx, cy + 14, f"{b.item.size[0]:,.0f} × {b.item.size[1]:,.0f}", 10.5, ink, "middle", extra='opacity=".75"')
        else:
            text(cx, cy + 4, i + 1, 12 if min(w, h) > 18 else 9.5, ink, "middle", 700)

    # Openings
    def along(w, a, b, depth, **kw):
        n = wall / k
        r = {"near": (a, b, -n, 0), "far": (a, b, L.D, L.D + n), "left": (-n, 0, a, b), "right": (L.W, L.W + n, a, b)}[w]
        rect(*r, **kw)
    for w in L.windows:
        along(w["wall"], w["from"], w["from"] + w["width"], 1, fill="#CFE6F2", stroke="#2E7FA6", stroke_width=1.2)
        m = w["from"] + w["width"] / 2
        lab = t["win"].format(v=round(w["sill"]))
        if w["wall"] in ("near", "far"):
            text(X(m), (Y(L.D) - 18) if w["wall"] == "far" else Y(0) + 26, lab, 11, "#2E7FA6", "middle")
        else:
            x = X(0) - 18 if w["wall"] == "left" else X(L.W) + 24
            text(x, Y(m), lab, 11, "#2E7FA6", "middle", extra=f'transform="rotate(-90 {x:.1f} {Y(m):.1f})"')
    for d in L.doors:
        along(d["wall"], d["lo"], d["hi"], 1, fill="#FFFFFF")
        (ox, oy), (ax, ay), (ix, iy) = L.wall_frame(d["wall"])
        hx, hy = ox + ax * d["hinge"], oy + ay * d["hinge"]
        tip = (hx + ax * d["dir"] * d["leaf"], hy + ay * d["dir"] * d["leaf"])
        if d["opens"] != "slide":
            s = 1 if d["opens"] == "in" else -1
            op = (hx + ix * s * d["leaf"], hy + iy * s * d["leaf"])
            cross = (tip[0] - hx) * (op[1] - hy) - (tip[1] - hy) * (op[0] - hx)
            R = d["leaf"] * k
            out.append(f'<path d="M{X(hx):.1f} {Y(hy):.1f}L{X(tip[0]):.1f} {Y(tip[1]):.1f}A{R:.1f} {R:.1f} 0 0 {0 if cross > 0 else 1} {X(op[0]):.1f} {Y(op[1]):.1f}Z" fill="#8593A0" fill-opacity=".12" stroke="#5C6B76" stroke-dasharray="4 4"/>')
            out.append(f'<path d="M{X(hx):.1f} {Y(hy):.1f}L{X(op[0]):.1f} {Y(op[1]):.1f}" stroke="{INK}" stroke-width="4"/>')
            text(X(hx + (tip[0] - hx) * .38 + (op[0] - hx) * .42), Y(hy + (tip[1] - hy) * .38 + (op[1] - hy) * .42), t["door"].format(v=round(d["leaf"])), 11.5, SOFT, "middle")
    for f in spec.fixtures:
        (ox, oy), (ax, ay), (ix, iy) = L.wall_frame(f["wall"])
        out.append(f'<circle cx="{X(ox + ax * f["at"]):.1f}" cy="{Y(oy + ay * f["at"]):.1f}" r="4.5" fill="#FFFFFF" stroke="#2E7FA6" stroke-width="2"/>')

    # Room dimensions, each with its own source colour and error
    def room_label(dim):
        return f"{dim.mm:,.0f}" + (f" ± {dim.tol:,.0f}" if dim.source == "estimated" else "")
    y = top - 46
    out.append(f'<path d="M{left:.1f} {y}H{left + rw:.1f}M{left:.1f} {y - 5}v10M{left + rw:.1f} {y - 5}v10" stroke="{SOFT}" fill="none"/>')
    lab = room_label(spec.room["width"])
    half = text_width(lab, 14) / 2 + 18
    out.append(f'<rect x="{left + rw / 2 - half:.1f}" y="{y - 12}" width="{2 * half:.1f}" height="24" fill="#F7F9FA"/><circle cx="{left + rw / 2 - half + 10:.1f}" cy="{y}" r="4.5" fill="{SRC[spec.room["width"].source]}"/>')
    text(left + rw / 2 + 7, y + 5, lab, 14, weight=700, anchor="middle")
    x, m = left - 46, top + rd / 2
    out.append(f'<path d="M{x} {top:.1f}V{top + rd:.1f}M{x - 5} {top:.1f}h10M{x - 5} {top + rd:.1f}h10" stroke="{SOFT}" fill="none"/>')
    lab = room_label(spec.room["depth"])
    half = text_width(lab, 14) / 2 + 18
    out.append(f'<g transform="rotate(-90 {x} {m:.1f})"><rect x="{x - half:.1f}" y="{m - 12:.1f}" width="{2 * half:.1f}" height="24" fill="#F7F9FA"/><circle cx="{x - half + 10:.1f}" cy="{m:.1f}" r="4.5" fill="{SRC[spec.room["depth"].source]}"/>')
    text(x + 7, m + 5, lab, 14, weight=700, anchor="middle")
    out.append("</g>")

    # Legend
    lx, ly = left + rw + 52, top + 4
    if L.boxes:
        text(lx, ly, t["legend"], 13, weight=700)
        ly += 26
    for i, b in enumerate(L.boxes):
        it = b.item
        out.append(f'<circle cx="{lx + 5:.1f}" cy="{ly - 4:.1f}" r="4.5" fill="{SRC[it.source]}"/>')
        text(lx + 18, ly, shorten(f"{i + 1}. {it.name}", 12.5, 220), 12.5, STATUS["conflict"] if res["items"][it.id] == "conflict" else INK, weight=600)
        text(lx + 18, ly + 16, " × ".join(f"{v:,.0f}" for v in it.size), 11, SOFT)
        ly += 39
    ly += 8
    text(lx, ly, t["src"], 13, weight=700)
    for s in ("measured", "manufacturer", "estimated"):
        ly += 21
        out.append(f'<circle cx="{lx + 5:.1f}" cy="{ly - 4:.1f}" r="4.5" fill="{SRC[s]}"/>')
        text(lx + 18, ly, t[s], 11.5, SOFT)
    ly += 25
    out.append(f'<rect x="{lx:.1f}" y="{ly - 11:.1f}" width="11" height="11" fill="#6F97B5" fill-opacity=".14" stroke="#6F97B5" stroke-dasharray="3 3"/>')
    text(lx + 18, ly - 1, t["clear"], 11.5, SOFT)
    ly += 21
    out.append(f'<circle cx="{lx + 5:.1f}" cy="{ly - 5:.1f}" r="4.5" fill="#FFFFFF" stroke="#2E7FA6" stroke-width="2"/>')
    text(lx + 18, ly - 1, t["outlet"], 11.5, SOFT)
    w, h = round(lx + 260), round(max(top + rd + 52, ly + 30))
    font = "-apple-system,'Apple SD Gothic Neo','Pretendard','Noto Sans KR','Malgun Gothic','Segoe UI',sans-serif"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(spec.name, {chr(34): "&quot;"})}" font-family="{font}">'
            f'<rect width="{w}" height="{h}" fill="#F7F9FA"/>' + "".join(out) + "</svg>\n")


def main():
    p = argparse.ArgumentParser(description="Draw a to-scale SVG floor plan from room.json.")
    version.flag(p)
    p.add_argument("--room", required=True, help="room.json")
    p.add_argument("--out", default="out", help="output folder")
    a = p.parse_args()
    try:
        spec = roomspec.load(a.room)
    except roomspec.SpecError as e:
        print(f"render_floorplan: {e}", file=sys.stderr)
        sys.exit(2)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "floorplan.svg").write_text(render(spec, fit.evaluate(spec)), encoding="utf-8")
    print(f"→ {out}/floorplan.svg")


if __name__ == "__main__":
    main()
