# Measuring a room from photos

`calibrate.py` needs three things from a frame: a vertical object of known height, the horizon, and the points you want measured. It returns millimetres with a ± that covers imprecise clicks, unknown focal length, slight camera tilt and lens distortion. The ± is sized so that ceiling, width and depth are all inside it together in at least 95 of 100 cases; `docs/how-it-works.md` in the repository lists the conditions this was checked for.

## Pick a frame

- The person stands upright, with head and feet visible. They do not have to touch the wall.
- A floor edge and a ceiling edge of the same wall are visible and clearly converge.
- Sharp, not taken at 0.5× (ultra-wide), not cropped or stabilised by an editing app.

If the footage is sideways, rotate the frame first (`ffmpeg -i in.jpg -vf transpose=1 out.jpg`, or `2` for the other way) and use the rotated size.

## Read the points

Estimate each point from the full frame, then check it with a magnified view. 5 px is often 2 cm in the room.

```bash
python3 $BJ/scripts/zoom.py frames/v2_tour/t0009.00.jpg --at 380,468 --at 452,943 --out pick.png
```

Each tile has a red cross on the pixel you named and a thin line every 10 px. Correct and repeat until every cross sits on its edge. White walls: `--boost` stretches the contrast of each tile. If you cannot find the spot, start with `--radius 200` (a line every 100 px).

Being a few pixels off is allowed for in the ±. Picking the wrong edge is not: a floor corner is where the skirting meets the floor, not its top. For a window, take the outer edge of the frame, where it meets the wall, not the edge of the glass: a cabinet has to stay clear of the frame too. When two edges run side by side and you cannot tell which is meant, take the pair that makes the window or door larger and say so.

An open door often hides its own hinge side. Pick the edge you can see (`latch`), take the width from the leaf itself or from the door you know (700–900 mm), and give `hinge` a `tol` that covers what you could not see.

## Write shots.json

```json
{
  "shots": [
    {
      "name": "standing by the window wall",
      "photo": "frames/IMG_0412.jpg",
      "image": [1600, 1200],
      "horizon": { "lines": [[[362, 213], [12, 48]], [[398, 998], [174, 1187]]] },
      "vertical": [[401, 998], [360, 207]],
      "reference": { "top": [1126, 378], "base": [1120, 1106], "mm": 1720, "footwear_mm": [10, 30] },
      "heights": { "ceiling": { "base": [401, 1004], "top": [359, 209] } }
    }
  ]
}
```

This gives `ceiling 2350 ± 110 mm`. The true height of this invented room is 2,330; a plain pixel ratio would say 2,084, because the person stands 38 cm in front of the wall. If the user asks why the method works, `docs/how-it-works.md` in the repository explains it with this example.

| Field | What to pick |
|---|---|
| `photo` | The picture file, relative to `shots.json`. Optional, but give it whenever the picture is an original phone photo: the script reads the focal length from the file and the ± gets tighter. Frames cut from video, screenshots and edited copies carry no focal length; the script then assumes a normal phone camera and tells you. |
| `image` | Width and height in pixels of the frame you read the points from. |
| `horizon.lines` | Two edges that are horizontal and parallel in the real room but meet in the picture. The ceiling edge and floor edge of one side wall work best. Avoid a wall you face squarely: its edges hardly converge, so the horizon is a guess. Alternative: `{ "y": 532 }` if you know the horizon row; with a level phone that is close to the middle of the picture. |
| `horizon.lines_2` | Optional: the same two edges of a second wall, at a right angle to the first. With both walls clearly converging, the script works out focal length and camera tilt itself. Best choice for a frame that looks into a corner. |
| `vertical` | Bottom and top of any long vertical edge, such as a room corner or door frame. Cancels camera tilt. Give it whenever one is visible; without it, the script has to allow for a tilt and the ± grows. |
| `reference` | Top and bottom of the known object, and its real height, as a number or `[low, high]`. For a person, `base` is the floor between the feet, and `footwear_mm` is added. Use 0–10 for socks, 20–35 for shoes. Hair counts. |
| `heights` | `base` on the floor line, `top` straight above it. Name the room height `ceiling`. |
| `floor_spans` | Distance between two points on the floor, e.g. the two bottom corners of a wall: `"width": [[x, y], [x, y]]`. |
| `ceiling_spans` | The same for two points on the ceiling. Furniture rarely hides ceiling corners, so this is often the easier one. |
| `on_wall` | Things on a wall: `"window": { "floor_line": [p, q], "points": [lower-left, upper-right] }`, where the floor line is any two points on the bottom edge of that wall. Returns `.run` (width), `.rise` (height) and `.z` (height of the lower point above the floor). Add `"corner": [x, y]`, the floor corner where that wall starts (its left end for the near and far wall, its near end for the left and right wall), and you also get `.from`: how far along the wall the first point is. That is the `from` of a window, the `hinge` or `latch` of a door, the `at` of a switch, and its ± is their `tol`. All of these get at least ± 50 mm, about the width of a frame. For a switch, give the same point twice. If only the corner at the other end is visible, use that one as `corner` and subtract, see `sums` below. |
| `focal_equiv_mm` | Only if you know it and cannot name the photo file: the number a phone states, 24 to 28 for most main cameras. Without it the script assumes 26 ± 10%; do not type that in yourself, or the ± gets too small. Video is often cropped to 30 or more, so prefer `lines_2` there. `focal_px` if you have the exact value. |

## Look at what you picked

The ± covers points that are a few pixels off. It cannot cover a point on the wrong edge, and nothing in the numbers gives that away. So draw the points over the photos and open every picture:

```bash
python3 $BJ/scripts/check_points.py shots.json --out check
```

Red, orange, blue and yellow lines run across the whole picture. Follow each one from end to end: where the edge it belongs to is visible, the line has to lie on it. A line that leaves its edge has a wrong point, and all lengths from that shot are wrong with it. The script also looks for a clearer edge beside each line and prints a `!` with its end points when it finds one; it is right more often than a glance at the picture, so zoom in on both ends (`--boost`) before you keep your own point. No `!` is not a proof: faint edges and points that are not part of a line are not judged. Straight lines that bend away evenly at the borders of the picture mean lens distortion, not a wrong point. Correct, run again, and only then use the lengths.

## More than one view

The person only has to appear once. After that, any length an earlier shot measured can be the ruler; give its name as `mm`. Usually that is the ceiling:

```json
{ "name": "window wall", "image": [648, 1152], "horizon": { "lines": ["…"] },
  "reference": { "base": [120, 980], "top": [120, 260], "mm": "ceiling" },
  "ceiling_spans": { "width": [[120, 260], [560, 250]] } }
```

Here `base` and `top` are the floor and ceiling end of a room corner. Use the same name (`width`) in several shots and the results are combined. If they disagree you get a warning; find out which point is wrong before going on.

## When a wall does not fit in one frame

Normal in small rooms. Measure it in pieces that meet at something you can recognise in both frames, such as a window edge, a door frame or a joint between floor boards, and let the script add them up next to `shots`:

```json
"sums": { "width": [ ["left_gap", "gap_to_right_corner"], ["other_view_a", "other_view_b"] ] }
```

Each inner list is one complete route along the wall. Two routes count as two independent views and are compared. Do not add the pieces by hand, or the ± is lost.

A name with a minus sign is taken away. A door whose distance is only known from the far corner gets its `hinge` this way, with the error of the depth included:

```json
"sums": { "door.hinge": [ ["depth", "-door_from_far.from"] ] }
```

## No person in the shot

Use something whose height is certain, with `base` on the floor: a product you can look up (a fridge with a readable model number), or a door the user can measure later. A door of unknown size is a weak ruler; give a range such as `[2000, 2100]` and the ± will show it.

## When something does not add up

- **"Looks like an ultra-wide lens", but it was taken at 1×**: the edges in `lines_2` are short or hardly converge. Leave `lines_2` out of that shot.
- **Shots disagree**: one of them has a wrong edge. Look at both picks again; do not average.
- **A length is seen in one oblique view only**: that is allowed, but its ± is large. Say that it rests on one photo, and ask for that tape measurement first.
- **Existing furniture**: a photo gives its size only roughly (one of our test runs was 88 cm off on a sofa). Ask for the model or a tape measurement; until then use a `tol` of 150 or more.

## Check the result

- Floor boards: count them across the room and multiply by a plausible board width.
- Do the window, the gaps beside it and the room width add up?
- Ceilings in homes are mostly 2,200–2,700. Outside that, suspect the points first.

Distances running straight away from the camera are the least reliable. Prefer a frame where the wall you want is seen from the side or the front.
