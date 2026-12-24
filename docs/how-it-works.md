# How Bodyjulja works, with Jiwoo's room

[한국어](how-it-works.ko.md) · [Back to the README](../README.md)

Jiwoo is 172 cm tall and about to move. They have two photos of an empty room and want a storage bed, a wardrobe and a desk in it.

Jiwoo and the room are invented. That is the point: because we made the room up, we know its true size and can check the answer at the end. The scripts never see the true size. They only get points picked from the photos, knocked off by a few pixels the way a real hand would. The furniture is real.

| What happens | Verdict |
|---|---|
| Bed under the window, wardrobe beside it | 🔴 Conflict: the wardrobe is 120 mm short of space to open |
| Bed turned sideways | 📏 Measure first: the room must be at least 3,200 mm deep |
| Jiwoo measures the depth (3,240 mm) and the door | 🟢 Fits |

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

[`calibrate.py`](../skills/bodyjulja/scripts/calibrate.py) does the same in 3D. It also corrects for a tilted phone, using the corner of the room as a plumb line, and it can measure along the floor and on walls. Result: **ceiling 2,350 ± 110, room width 2,780 ± 100.**

## 2. The ceiling becomes the next ruler

![Photo 2: the whole left wall, seen from the opposite corner](images/photo-2.svg)

Jiwoo isn't in the second photo. They don't need to be: the ceiling height is known now, so the corner of the room is the ruler. Here two walls are visible, and they meet at a right angle. That is enough to work out the zoom of the lens as well, instead of assuming it.

Result: **room depth 3,310 ± 180.**

## 3. Where the ± comes from

Nobody picks points perfectly, and the lens is never known exactly. So the script repeats the whole calculation 1,500 times, each time with slightly wrong inputs:

| Disturbed | By about |
|---|---|
| every picked point | 4 px in a 1,600 px photo |
| the focal length, when neither the photo file nor two walls reveal it | 10% around 26 mm |
| camera tilt, when no vertical edge is given | 1.5° |
| the person's height and shoes | anywhere in the range you give |

The ± is the error that 95 of 100 runs stay within. It is never allowed below 3.5%, because posture and lens distortion aren't simulated. Each run goes through both photos: a ceiling that came out too high in photo 1 is the ruler of photo 2 in that same run. That is one reason the depth is less certain than the width.

**Does the ± hold up?** The promise is that all three lengths (ceiling, width, depth) are inside their ± at the same time in at least 95 of 100 cases. We checked it on 400 simulated photo pairs per row: another phone, another place to stand, other sloppy clicks. Each row changes one thing.

| Condition | Typical error, depth | Typical ±, depth | All three inside their ± |
|---|---:|---:|---:|
| Phone main camera (24–28 mm), points off by 2.5 px | 40 mm | 200 mm | 100% |
| Wider lens, 22 mm | 60 mm | 180 mm | 99% |
| Narrower lens or cropped video, 30 mm | 80 mm | 270 mm | 99% |
| Focal length read from the photo file | 30 mm | 170 mm | 100% |
| Points off by 4 px | 60 mm | 200 mm | 98% |
| Person stands 20 mm shorter than stated | 50 mm | 200 mm | 100% |
| Lens axis up to 2% off the middle | 40 mm | 200 mm | 100% |
| Barrel distortion, 3% at the edge | 40 mm | 190 mm | 100% |
| Small room, 2.4 × 2.8 m | 40 mm | 190 mm | 100% |
| Large room, 4.5 × 6.0 m | 120 mm | 570 mm | 100% |
| Several at once: 4 px, 20 mm shorter, barrel 1%, axis 1.5% off | 60 mm | 200 mm | 97% |
| *Outside the promise:* points off by 8 px | 110 mm | 200 mm | 70% |
| *Outside the promise:* ultra-wide lens, 13 mm | 160 mm | 260 mm | 69% |
| *Outside the promise:* person stands 50 mm shorter than stated | 100 mm | 200 mm | 88% |

A plain pixel ratio is off by 280 mm on the ceiling in the same photos, and has no ± at all.

These are simulated photos. Real ones add blur, clutter and corners hidden behind furniture. Run it yourself: `python3 docs/make_case.py --trials 400`.

## 4. Every size keeps its source

Everything goes into one file, with the origin of each length next to it:

```json
"depth": { "mm": 3310, "source": "estimated", "tol": 180 }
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

That is only half the answer. Bodyjulja checks again with each estimate at its worst. The room could be 180 mm less deep, and then the bed is 70 mm short of space to get in. So the answer is not "fits" but "measure first".

To find out *what* to measure, it shrinks one length at a time and looks for the point where the check flips:

```text
20 + 1,660 bed + 500 to get in + 1,000 wardrobe + 20 = 3,200 mm
```

The door gets the same treatment. Where it sits along its wall was read from a photo too, give or take 60 mm. If it is more than 51 mm off, or wider than 843 mm, it no longer opens fully past the wardrobe.

The width has a ± too, but this layout survives it. Jiwoo has two things to measure, the depth and the door, and knows the numbers to beat before taking out the tape.

## 7. The tape settles it

Jiwoo measures the depth: 3,240 mm. The door is where the photo put it. Two lines change in the file:

```json
"depth": { "mm": 3240, "source": "measured" }
"doors": [{ "wall": "near", "hinge": 1520, "latch": 720, "height": 2050, "opens": "in", "source": "measured" }]
```

The same check now has 40 mm to spare, and the verdict is **fits**. The width and the ceiling are still estimates, and that's fine: nothing depends on their last centimetre.

## 8. Grading the estimate

| | Estimated from photos | True size | Off by | Inside the ±? |
|---|---:|---:|---:|:---:|
| Ceiling | 2,350 ± 110 | 2,330 | 20 mm | ✓ |
| Width | 2,780 ± 100 | 2,760 | 20 mm | ✓ |
| Depth | 3,310 ± 180 | 3,240 | 70 mm | ✓ |

The depth was 7 cm too optimistic. That could have been an expensive mistake, and it is the length Bodyjulja asked Jiwoo to measure.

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
