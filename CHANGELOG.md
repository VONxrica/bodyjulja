# Changelog

## v1.0.0

The first stable release. What it promises:

- **"Fits" holds for every size inside the stated ±**, for walls, ceiling, overlaps, door swing, doorways, free space, windows and switches. The walking path is judged on a 25 mm grid and is right to within 50 mm of path width. [Why](docs/math.md#13-the-verdict-and-why-it-can-be-trusted).
- **The ± of a room measured from photos** contains ceiling, width and depth together in at least 95 of 100 cases under [eleven listed conditions](docs/how-it-works.md#3-where-the--comes-from). Simulated photos, and [three rendered rooms](examples/virtual). No real room has been checked with a tape yet.
- **`room.json` files keep working** in every later 1.x release.

### Wrong "fits" that are fixed

Before this release, a separate review tried to break the proof behind "fits". The part about room sizes held. The part about everything else did not: v0.4.0 and earlier could call these layouts a fit, or did.

- **Furniture smaller than stated.** Only larger was considered. A chest that is 50 mm less deep can end up behind the front of the cabinet above it, which is then in the way. The report can now say "must not be more than 21 mm smaller".
- **A narrower item** was credited with floor beside it when looking for the way to it.
- **A wall cabinet exactly on top of a fridge, or a beam exactly on top of a wardrobe,** was lifted along when the thing below was taller, as if it stood on it. Now only what says `"on": "<id>"` moves, and screens and computers on a desk.
- **Things on a lower support** were only ever raised, never lowered.
- **Sliding doors and doors that open outward** could be blocked by a wardrobe without a word, unless some item had an `access` entry.
- **A chair** could overlap anything if the overlap only showed in the worst case. Now only a desk or table is exempt.
- **The door height** was taken as exact although nobody had measured it. It now has +50 mm unless the door is `measured`.
- **The place of a column or beam** was taken as exact. Its `tol` now covers size, place and height.
- **Ids containing `|`** could hide one check behind another. `|`, `.`, `[` and `]` are refused.
- **A path width near zero** in `rules` made every walled-off item reachable. The least is 300.

In `calibrate.py`, a point on a wall that would lie behind the lens is refused, and rounding a length to 10 mm no longer eats into its ±. Some ± grow by 10 mm.

`tests/fuzz.py` now draws the true size and place of everything and checks that room from scratch. It finds contradictions in v0.4.0 and none in this version.

### Coming from v0.4

Write `"on": "desk"` for lamps, printers and other things on a desk, and leave out their `z`. Without it they count as fixed to the wall at that height; the report points this out. In `fit-report.json`, a product limit has `max_extra_mm` or the new `max_smaller_mm`.

### Coming from v0.1

Your `room.json` still loads. Besides the fixes above, three things may change its verdict:

- Positions of doors, windows and switches can carry a ±, and so can the width and height of a window. Plain numbers still count as exact, but the report now points that out. For anything read from a photo, write `{ "mm": 780, "tol": 60 }`.
- Lengths from `calibrate.py` have a wider, honest ±. Run it again on your `shots.json`, add `"photo"` to each shot, and look at the pictures from `check_points.py`.
- A gap to a wall smaller than the skirting now means "against the skirting" and is no longer a conflict.

A misspelled field, which v0.1.1 ignored, is an error since v0.1.2.

## v0.4.0

Fixes from twelve test runs in which an agent used the skill on its own: six on rendered photos of three rooms, two of the same with v0.1.1, four on typed requests.

- **`check_points.py` draws the picked points over the photos.** In a further run one point on a ceiling edge was 60 px off; the room width came out 380 mm short with a stated ± 330, and no number showed it. The new script draws every picked line across the photo and also compares it with the edges it finds next to it. On the ten photo runs it named four lines; all four had a wrong point, that one included, and nothing else was flagged.
- **[The mathematics](docs/math.md)** ([한국어](docs/math.ko.md)): every formula derived, why "fits" covers the whole ±, what is only tested, and where the model ends. A test recomputes the numbers on the page.
- **[Three rendered rooms](examples/virtual)** of known size, with the photos, the points an agent picked, the true sizes and all results, including the miss.
- **Windows have an uncertain size too.** `width` and `height` of a window take a `tol`. Before, a window read too narrow from a photo could let a tall cabinet stand in front of its edge without a word. A plain number still counts as exact.
- **Lengths read off a wall get at least ± 50 mm.** The runs picked the edge of the glass instead of the frame and were up to 65 mm off. The instructions now name the edge to pick.
- **A gap of 0 means "against the skirting".** It used to be a conflict ("12 mm short"), and half of the runs tripped over it.
- **`"size": [w, d, "ceiling"]`** for columns, fitted cupboards and the missing corner of an L-shaped room. The old recipe failed its own ceiling check.
- **`sums` can subtract** (`"-name"`), for a door whose distance is only visible from the far corner.
- A length picked along the floor and along the ceiling in one shot counts as two measurements and is compared; before, the second silently replaced the first.
- Every script answers `--version`; `SKILL.md` carries the version as well.
- `zoom.py --boost` for white walls, and a larger `--radius` to find a spot.
- Clearer guidance on doors that hide their own hinge, focal length warnings, sizes typed by the user, mattress and frame, and existing furniture.

## v0.3.0

What the ± means is now stated and checked. Estimates from photos get a wider ± than before; a verdict of "fits" from v0.2.0 may turn into "measure first".

- **The ± is a promise about all three room lengths together.** Ceiling, width and depth are inside their ± at the same time in at least 95 of 100 cases. Before, each ± was the error that nine of ten simulated runs stayed within, for that one length. The walkthrough lists eleven conditions this was checked for (lens from 22 to 30 mm, points off by 4 px, a slouching person, an off-centre or bent lens, small and large rooms) and three where it does not hold.
- **Errors carry from photo to photo.** Every simulated run now goes through all photos: a ceiling that comes out too high in the first photo is the ruler of the second one in that same run. Lengths added up with `sums` are handled the same way.
- **The focal length is read from the photo file.** Name the file in a shot (`"photo": "frames/IMG_0412.jpg"`). Without it, and without two walls to work it out from, the script assumes 26 mm ± 10% instead of 28 mm ± 8%, and says so. Focal lengths are now taken the way phones state them, which is 4% longer in pixels than before.
- **Positions along a wall come with a ±.** Give `on_wall` a `corner` and it returns `.from`, ready for a window's `from`, a door's `hinge` or a switch's `at` in `room.json`.
- **Warnings**: ultra-wide lens, focal length unknown, points read from a cropped copy, shots that disagree.
- **Picked points were measured, not assumed.** Six agent runs located 132 named points in rendered photos of three rooms. Room corners and the person were off by 2.1 px per axis (root mean square) in a 1,600 px picture, 6.9 px at worst. The simulation assumes 4 px. Five of 132 points were more than 10 px off, all on windows where the frame was taken for the opening; the picking instructions now warn about that.
- The Jiwoo example follows: door, window and switch positions carry a tolerance, and the report asks for two measurements (room depth and the door) instead of one.

`python3 docs/make_case.py --trials 400` reproduces the table.

## v0.2.0

The part that decides the verdict is rewritten. Layouts that were judged correctly before get the same answer, faster.

- **No more trying sizes in steps.** Overlaps, door swings, access, windows and switches are checked at exactly the room sizes where two edges meet, and once between each two of those. Between such sizes no check can change, so nothing is skipped. v0.1.2 did this for room width and depth; it now holds for every uncertain length together.
- **Door, window and switch positions can have a tolerance.** Write `"hinge": { "mm": 1500, "tol": 80 }` (the same for a window's `from` and a fixture's `at`). The report says how close the position has to be: "within 40 mm of 1,500 mm". A plain number is still used as written, and the report now says so in a note.
- **About ten times faster.** A room with ten pieces of furniture and ± 200 mm on its size took 13 s and now takes 1 s. The walking path is first answered with yes or no for each case, and measured only where it fails.
- **Two rare wrong answers fixed.** Something standing on a desk of uncertain height is compared with its neighbours from its lowest possible position upward. The floor where a person stands to use an item no longer grows when the item itself may be larger.
- **A tall cabinet that cannot be tipped upright** under the ceiling gets a note: it has to be assembled standing.
- **`"version": 1`** may be written at the top of `room.json`. Files without it are read as version 1.

Checked against 29,000 generated rooms, including ones built to break it (things 8 mm wide aimed at each other, gaps a few millimetres either side of the path width, doors that may be 110 mm off). Every verdict of "fits" was compared with a dense scan of all room sizes and door positions: no wrong "fits".

Known limits: the room is a rectangle; the walking path is found on a 25 mm grid, so a gap within 25 mm of the required width can go either way.

## v0.1.2

Two more ways to get a wrong **fits**. If you checked a room with an earlier version, run it again before you order.

- **Thin items are no longer missed.** Room sizes were tried in steps of up to 75 mm, so two things that only meet in a narrower band of sizes could slip through: a floor lamp in front of a slim cabinet, a pole in the door swing. The checks now run at every size where two edges meet exactly, and once between each two of those.
- **Misspelled fields in `room.json` are errors.** `"acess"` used to be ignored, the check was skipped, and the verdict said fits. Unknown fields, unknown categories and fixture kinds, doors and windows outside their wall, negative or non-numeric values are all rejected with a message that says what to fix. Use `note`, or a name that starts with `_`, for your own remarks.

## v0.1.1

Fixes verdicts that said **fits** when a plausible measuring error could break the layout. If you checked a room with v0.1.0, run it again before you order.

- **Problems that only appear in the worst case now count.** Example: a shelf that reaches the window only if the room is smaller than estimated. Each error is also tried alone, because two errors can hide each other.
- **The room may be larger than estimated, not only smaller.** A wardrobe placed from the right wall can end up in front of a window measured from the left wall. Sizes in between are checked as well, because a slim rack can stand clear of the doorway at both ends of the range and block it in the middle. The report can now say "at most" for a room size.
- **A window may sit higher than estimated**, so a shelf above it is checked too.
- **Doors are checked both ways.** A door wider than estimated sweeps more floor; a narrower one may be too tight to walk through. A door narrower than the required path no longer passes by rounding.
- **Uncertain heights count when items are above each other.** Things standing on a desk move up with it. A shelf on the wall above stays where it is.
- **"Measure first" always says what to check.** When several small errors only matter together, the report gives limits that settle it. If the limit is on a product's size, the floor plan and the 3D viewer show it too.
- **Tolerances must be 0 or more.** Negative, infinite and non-numeric values in `room.json` are rejected with an error.

Known limit: the positions of doors, windows, outlets and switches along a wall are taken as exact. Measure them when furniture is close.
