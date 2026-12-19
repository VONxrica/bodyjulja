# How Bodyjulja works, with Jiwoo's room

[한국어](how-it-works.ko.md) · [Back to the README](../README.md)

Jiwoo is 172 cm tall and about to move. They have two photos of an empty room and want a storage bed, a wardrobe and a desk in it.

Jiwoo and the room are invented. That is the point: because we made the room up, we know its true size and can check the answer at the end. The scripts never see the true size. They only get points picked from the photos, knocked off by a few pixels the way a real hand would. The furniture is real.

| What happens | Verdict |
|---|---|
| Bed under the window, wardrobe beside it | 🔴 Conflict: the wardrobe is 120 mm short of space to open |
| Bed turned sideways | 📏 Measure first: the room must be at least 3,200 mm deep |
| Jiwoo measures that one length: 3,240 mm | 🟢 Fits |

## 1. One person sets the scale

![Photo 1: Jiwoo stands in front of the window wall](images/photo-1.svg)

A photo has no millimetres in it. Jiwoo's height is the only length we know: 1,720 mm, plus about 20 mm of shoes.

**The shortcut that fails.** Divide wall pixels by Jiwoo's pixels, multiply by their height, and the ceiling comes out at 2,084 mm. The true ceiling is 2,330 mm. Jiwoo stands 38 cm in front of the wall, so they look bigger than the wall does.

**What works: the horizon.** The ceiling edge and the floor edge of the left wall are parallel in the room but meet in the photo (blue lines). The point where they meet lies on the horizon, and on a level floor the horizon passes through everything at the height of the lens. It crosses Jiwoo and it crosses the wall, at the same height above the floor.

So each object can be compared with its own piece below the horizon, however far away it stands:

```text
lens height = Jiwoo × (feet − horizon) ÷ (feet − head)
            = 1,740 × (1106 − 505) ÷ (1106 − 378)        ≈ 1,436 mm

ceiling     = lens height × (floor − ceiling) ÷ (floor − horizon)
            = 1,436 × (1004 − 209) ÷ (1004 − 505)        ≈ 2,290 mm
```

The numbers in brackets are pixel rows, counted from the top of the photo. Two lines of arithmetic, and the error drops from 25 cm to 4 cm.

[`calibrate.py`](../skills/bodyjulja/scripts/calibrate.py) does the same in 3D. It also corrects for a tilted phone, using the corner of the room as a plumb line, and it can measure along the floor and on walls. Result: **ceiling 2,360 ± 80, room width 2,780 ± 90.**

## 2. The ceiling becomes the next ruler

![Photo 2: the whole left wall, seen from the opposite corner](images/photo-2.svg)

Jiwoo isn't in the second photo. They don't need to be: the ceiling height is known now, so the corner of the room is the ruler. Here two walls are visible, and they meet at a right angle. That is enough to work out the zoom of the lens as well, instead of assuming it.

Result: **room depth 3,320 ± 140.**

## 3. Where the ± comes from

Nobody picks points perfectly, and the lens is never known exactly. So the script repeats the whole calculation 1,500 times, each time with slightly wrong inputs:

| Disturbed | By about |
|---|---|
| every picked point | 4 px in a 1,600 px photo |
| the focal length, when two walls don't reveal it | 8% |
| camera tilt, when no vertical edge is given | 1.5° |
| the person's height and shoes | anywhere in the range you give |

The ± is the error that nine out of ten runs stay within. It is never allowed below 3%, because posture and lens distortion aren't simulated. The ceiling's ± carries over into the second photo, which is one reason the depth is less certain than the width.

**Does the ± hold up?** We repeated Jiwoo's case with 500 random photo pairs: another phone, another place to stand, other sloppy clicks.

| | Typical error | Typical ± | Truth inside the ± |
|---|---:|---:|---:|
| Ceiling | 30 mm | 90 mm | 99% |
| Width | 20 mm | 90 mm | 100% |
| Depth | 40 mm | 150 mm | 99% |
| Ceiling by pixel ratio | 280 mm | none | – |

These are simulated photos of one room. Real ones add bent lenses, slouching and blurry corners, so expect worse. Run it yourself: `python3 docs/make_case.py --trials 500`.

## 4. Every size keeps its source

Everything goes into one file, with the origin of each length next to it:

```json
"depth": { "mm": 3320, "source": "estimated", "tol": 140 }
```

```json
{ "id": "wardrobe", "model": "PAX / GRIMO 100×60×201", "size": [1000, 600, 2012],
  "source": "manufacturer", "spec_url": "https://www.ikea.com/gb/en/p/…",
  "place": { "left": 20, "near": 20 }, "facing": "right",
  "access": [{ "side": "right", "mm": 600, "why": "open its doors" }] }
```

Furniture is placed by its gap to the walls, not by coordinates. When the room turns out smaller, the furniture moves with its wall and the gaps in between shrink, just as in the real room.

`access` is the space you need to *use* something. A wardrobe that stands in the room but can't be opened doesn't fit.

## 5. First try: conflict

![Floor plan of the first try, with three items marked in red](images/plan-1.svg)

The obvious layout: the bed under the window, the wardrobe next to it.

```text
2,780 room − 20 − 1,660 bed − 600 wardrobe − 20 = 480 mm between them
600 mm needed to open the wardrobe              → 120 mm short
```

The script checks this for every item, plus walls, ceiling, door swing, windows, switches and walking paths. For paths, it lays a 25 mm grid over the floor and looks for the route from the door whose tightest spot is widest. Here the way to the wardrobe is only 480 mm wide.

## 6. Second try: measure first

![Floor plan with the bed turned sideways](images/plan-2.svg)

The agent turns the bed along the window wall and moves the wardrobe to the opposite wall. With the estimated sizes everything passes.

That is only half the answer. Bodyjulja checks again with each estimate at its worst. The room could be 140 mm less deep, and then the bed is 30 mm short of space to get in. So the answer is not "fits" but "measure first".

To find out *what* to measure, it shrinks one length at a time and looks for the point where the check flips:

```text
20 + 1,660 bed + 500 to get in + 1,000 wardrobe + 20 = 3,200 mm
```

The width has a ± too, but this layout survives it. Jiwoo only has to measure one length, and knows the number to beat before taking out the tape.

## 7. One measurement settles it

Jiwoo measures the depth: 3,240 mm. One line changes in the file:

```json
"depth": { "mm": 3240, "source": "measured" }
```

The same check now has 40 mm to spare, and the verdict is **fits**. The width and the ceiling are still estimates, and that's fine: nothing depends on their last centimetre.

## 8. Grading the estimate

| | Estimated from photos | True size | Off by | Inside the ±? |
|---|---:|---:|---:|:---:|
| Ceiling | 2,360 ± 80 | 2,330 | 30 mm | ✓ |
| Width | 2,780 ± 90 | 2,760 | 20 mm | ✓ |
| Depth | 3,320 ± 140 | 3,240 | 80 mm | ✓ |

The depth was 8 cm too optimistic. That could have been an expensive mistake, and it is the length Bodyjulja asked Jiwoo to measure.

## Run it yourself

From the repo root:

```bash
python3 docs/make_case.py                                          # draw the photos, pick the points
python3 skills/bodyjulja/scripts/calibrate.py examples/jiwoo/shots.json
for step in 1-first-try 2-turned-bed 3-after-tape; do
  python3 skills/bodyjulja/scripts/validate_fit.py --room examples/jiwoo/$step.json --out /tmp/jiwoo/$step
done
```

The tests fail if the numbers on this page stop matching what the scripts calculate.
