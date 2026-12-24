# Three rendered rooms with a known size

[한국어](README.ko.md)

These rooms never existed. They were built in Blender, so their size is known to the millimetre, and an AI agent then measured them from the three pictures alone, the way it would measure yours. **This is not a test in a real room.** Real photos add blur, clutter, lens distortion and people who slouch.

| Room A | Room B | Room C |
|:---:|:---:|:---:|
| ![Empty bedroom with a person at the window wall](room-a/photo-1.jpg) | ![Furnished bedroom with a person at the window](room-b/photo-1.jpg) | ![Large living room with a person at the window](room-c/photo-1.jpg) |
| empty, daylight | furnished, lamp on | large, white on white |

## Full task: measure, furnish, give a verdict

Two agents per room (Claude Sonnet, v0.3.0 of the skill) got the pictures, the person's height and a wish list. Their furniture was then put into the true room.

| Run | Width | Depth | Ceiling | Verdict | In the true room |
|---|---|---|---|---|---|
| A, true size | 2,900 | 3,600 | 2,350 | | |
| A, first | 2,990 ± 260 | 3,600 ± 180 | 2,380 ± 90 | fits | fits |
| A, second | 3,080 ± 360 | 3,680 ± 260 | 2,410 ± 120 | measure first | fits |
| B, true size | 3,400 | 4,200 | 2,400 | | |
| B, first | 3,520 ± 180 | 4,250 ± 230 | 2,430 ± 90 | fits | fits |
| B, second | 3,410 ± 150 | 4,200 ± 210 | 2,420 ± 90 | fits | fits |
| C, true size | 4,100 | 5,300 | 2,450 | | |
| C, first | 4,270 ± 280 | 5,440 ± 400 | 2,510 ± 110 | measure first | fits, with 1 mm between door and table |
| C, second | 4,080 ± 300 | 5,200 ± 700 | 2,440 ± 120 | measure first | fits |

- All 18 room lengths were inside their ±. None of the three "fits" was wrong.
- Smaller things did worse: 8 of about 50 lengths of doors, windows and existing furniture were outside their ±. The worst was a sofa read 88 cm too long.

## After the fixes: measuring only

v0.4.0 changed what these runs had trouble with. Two new agents measured rooms B and C.

| Run | Width | Depth | Ceiling |
|---|---|---|---|
| B, as picked | **3,020 ± 330** ✗ | 4,110 ± 240 | 2,360 ± 130 |
| B, after `check_points.py` | 3,390 ± 290 | 4,110 ± 240 | 2,360 ± 130 |
| C, as picked | 4,260 ± 460 | 5,450 ± 500 | 2,550 ± 200 |
| C, after `check_points.py` | 4,360 ± 520 | 5,590 ± 590 | 2,610 ± 230 |

The first line is a miss: one point on the ceiling edge was 60 px off, and the ± does not cover that. `check_points.py` was written because of it. The agent then found and corrected the point with no hint about where to look. It is one case, and the script was tuned on these same rooms, so take it as a sign that the check works, not as a success rate.

## Try it

`shots.json` holds the points the agents picked (in room A without the focal length that agent had estimated itself), `truth.json` the true sizes and where each corner really is in the picture.

```bash
python3 skills/bodyjulja/scripts/check_points.py examples/virtual/room-b/shots.json --out /tmp/check
python3 skills/bodyjulja/scripts/calibrate.py examples/virtual/room-b/shots.json
```

The rooms come from [`docs/virtual_rooms.py`](../../docs/virtual_rooms.py), which needs Blender's Python module `bpy`.
