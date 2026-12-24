---
name: bodyjulja
description: Plan a real room's interior from phone footage, starting with its size. Checks whether real furniture fits before buying it. Rebuilds the room from ordinary phone photos or video, using the user's height as the ruler (no LiDAR, no floor plan needed; tape measurements welcome), places products at their real sizes, checks overlaps, door swings, walking paths and drawer clearance including measurement error, and delivers an interactive 3D room, a floor plan and a shopping list, then helps with style, lighting and curtains. Use this whenever someone is moving, planning a room layout, asking "will this desk/bed/wardrobe/sofa fit", sharing a room-tour video or room photos with furniture in mind, or wants a room modelled in 3D, even if they never say "Bodyjulja". Also for Korean requests such as 가구 배치, 인테리어, 방 꾸미기, 방 구조, 이사 갈 집, 이거 들어갈까, 방 3D. Not for moodboards or interior images without a real room.
metadata:
  version: "1.0.0"
---

# Bodyjulja

Answer one question: **will these products fit in this room, and how sure are we?**

People use this to decide what to order, so a confident wrong answer is the worst outcome. A room measured from video is off by several centimetres at least. Carry that error through to the verdict instead of hiding it, and tell the user which single tape measurement would settle the question.

## How it works

Everything lives in one file, `room.json`. You write facts and positions into it; the scripts do all geometry. Do not work out clearances by hand, and do not write your own collision checks: the scripts also re-run each check across every plausible room size.

| | Stage | You do | Result |
|---|---|---|---|
| 1 | Capture | collect footage, height, known sizes, wish list | `frames/` |
| 2 | Calibrate | pick points in frames | lengths with ± error |
| 3 | Reconstruct | write walls, door, window, outlets | `room.json`, confirmed by the user |
| 4 | Research | open product pages | sizes with links |
| 5 | Furnish | place items by distance to walls | `room.json` |
| 6 | Validate | run the checks, adjust, repeat 5–6 | `fit-report.md` |
| 7 | Export | build the deliverables | viewer, plan, shopping list |

Validate on numbers before any 3D work. A layout change costs one line in `room.json` and a few seconds; after detailed modelling it costs an hour.

Paths below: `$BJ` is the folder containing this file. Keep the user's files in a `bodyjulja/` folder in their project, and run the scripts from there. Only Python 3.9+ is needed, plus ffmpeg for video.

**Start at the stage that matches what you were given.** Tape measurements or a floor plan: skip Calibrate and write them in as `measured`. "Will this 1800 desk fit?" with known sizes: write a small `room.json` and go straight to Validate. An existing `room.json`: edit it and re-run stage 6.

## 1. Capture

You need footage or measurements of the room, and what should go in it. With footage, you also need one known length: the user's height if they appear standing in a frame, or anything else whose size is certain.

Ask for what is missing in one message, then continue with sensible assumptions and say what they are. If nobody appears in the footage, see "No person in the shot" in `references/calibration.md`.

```bash
python3 $BJ/scripts/extract_frames.py tour.mp4 --out frames
```

Look at `sheet.jpg` first, then open only the useful frames. Look for a full-body standing shot, each corner of the room, the door with its hinges, the window, and every switch and outlet.

Footage shows someone's home and often their face. Keep it on the user's machine, and leave it out of anything that gets shared.

## 2. Calibrate

Read `references/calibration.md`, write the picked points to `shots.json`, then:

```bash
python3 $BJ/scripts/check_points.py shots.json --out check   # draws the points over the photos
python3 $BJ/scripts/calibrate.py shots.json
```

Open every picture in `check/`, follow each line along its edge, and settle every `!` before you use a number. One point on the wrong edge spoils a whole shot, and the ± does not cover it.

Lines that start with `!` are warnings (focal length unknown, ultra-wide lens, shots that disagree). Act on them before you use the numbers.

Use at least two independent views for room width and depth when the footage allows it. In a small room a whole wall rarely fits in one frame; measure it in pieces and let `sums` add them. If two views disagree by more than their ±, re-check the points instead of averaging. Sanity-check against things you recognise: an interior door leaf is usually 700–900 mm wide and about 2,000–2,100 mm high.

Do not scale by a plain pixel ratio (wall pixels ÷ person pixels): a person standing slightly in front of the wall throws it off by 10 cm or more.

## 3. Reconstruct

Write `room.json` with the room, doors, windows and fixtures. `references/room-json.md` has the format and a full example. Use the `mm`, `source` and `tol` from calibration. Door, window and switch positions read from footage need a `tol` as well (calibration gives it as `.from`); a plain number there is taken as exact. The same goes for the width and height of a window.

Then draw the empty room and **show it to the user before adding furniture**:

```bash
python3 $BJ/scripts/render_floorplan.py --room room.json --out out
```

Ask them to confirm the door side and hinge, the window wall, and the overall proportions. Mirrored rooms are the most common mistake in this stage, and everything after it depends on this being right. If they cannot answer now, continue and repeat the assumption in your final message.

## 4. Research

For each named product, open its page and copy width × depth × height exactly as printed, with the URL in `spec_url`. `manufacturer` means you saw the number on that page. From memory, from a search snippet, or from a "similar" product, it is `estimated`. If you cannot confirm that a model code exists, say so and leave the code out: someone may order by it.

For products not chosen yet, take a typical size from `references/sizes-and-clearances.md` and mark it `estimated`. Where the table gives a range and space is tight, try both ends: "a 600 deep desk fits, a 700 one does not" is exactly what the user needs to shop. The report also says how much larger than entered an item may be.

Put existing furniture in too, with `"owned": true`.

## 5. Furnish

Place each item by its gap to two walls and say which way its front looks. Give everything that needs room to be used an `access` entry: chairs pulling out, drawers, wardrobe doors, the side you get into bed from. Usual values are in `references/sizes-and-clearances.md`. Give what stands on another item, such as a screen on a desk, `"on": "<id>"` instead of a height.

Because positions are measured from walls, the layout follows along when the room size is corrected later.

### The interior around it

Measuring is the start, not the goal: the user wants a room they like living in. Ask how they will use it (sleep, work, guests, storage), what style and colours they like, and the budget, in the same message as your other questions. Let that decide which products you research and where zones go: for example the desk near the window and the bed away from the door.

Settle a layout that passes first. Then suggest the finish, briefly and tied to this room:

- **Colour**: start from what stays, such as the floor, wall and window frame in the footage.
- **Lighting**: one light per zone as well as the ceiling lamp. A floor lamp takes up floor, so add it to `room.json` as `other`.
- **Curtains, rugs, wall art**: give sizes worked out from the window and the free floor. Keep them out of `room.json`; the overlap check would report a rug under a bed as a collision. Check by hand that a rug does not catch the door.

Say that these are suggestions. Only size and space are checked by the scripts. Put finishing products in your answer with links, under the same rule: a size counts as `manufacturer` only if you read it on the page.

## 6. Validate

```bash
python3 $BJ/scripts/validate_fit.py --room room.json --out out
```

| Verdict | Meaning | What to do |
|---|---|---|
| **FITS** | passes even at the worst plausible sizes | go to Export |
| **MEASURE FIRST** | passes on paper, but an estimate could break it | Export, and lead with the lengths to measure |
| **CONFLICT** | fails with the current numbers | change the layout, then the product; re-run |

For a conflict, first try moving or turning items, then swap the opening type (sliding instead of hinged doors), then go smaller. Loosening `access` values or shrinking a `tol` to make a red line disappear defeats the purpose. **MEASURE FIRST** is worth a second layout too: moving an item a few centimetres often turns it into FITS. If nothing works after a few honest attempts, say that the wish list does not fit and show the closest option.

The scripts assume a rectangular room and do not look at delivery. Check these yourself and mention the ones that matter:

- Will it get in? Front door, lift, stairs, and the room door against the packed size.
- A tall item that cannot be tipped upright under this ceiling gets a note in the report. Pass it on: it has to be assembled standing.
- Columns, pipe boxes, a missing corner, radiators: add them as `"category": "other", "owned": true` items. Height `"ceiling"` makes one reach the ceiling.
- Things in the footage that will change the room: an open ceiling panel, an air conditioner still to be installed, curtains.
- Outlet load, wall strength for mounting, building rules.

## 7. Export

```bash
python3 $BJ/scripts/render_floorplan.py --room room.json --out out
python3 $BJ/scripts/build_viewer.py --room room.json --out out
```

`viewer.html` is one offline file: turn the room, open the door, click an item for its size and source. Open it, or look at a screenshot, before you hand it over. If you have no browser, say that you did not look at it.

Photorealistic renders are optional and take far longer. Offer them, and make them only when the user wants them: `references/blender.md`.

## What to tell the user

Lead with the answer, in their language, in this order:

1. The verdict in one sentence.
2. What to measure first, with the number it has to reach: "Room depth: needs at least 3,200 mm. My estimate is 3,310 ± 180, so measure this before ordering."
3. Conflicts, and what you changed or suggest.
4. Assumptions you made and products you could not confirm.
5. Links to `viewer.html`, `floorplan.svg` and `shopping-list.md`.
6. The next step for the interior: one or two style suggestions, or the question you need answered to make them.

Keep the source markers wherever you list sizes: 🟢 measured, 🔵 manufacturer spec with link, 🟡 estimated, 🔴 conflict.

When the user comes back with tape measurements, change those lengths to `"source": "measured"`, drop their `tol`, and run stages 6 and 7 again.
