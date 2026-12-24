# The mathematics behind Bodyjulja

[한국어](math.ko.md) · [The same story without formulas](how-it-works.md)

This page derives everything the scripts compute, says what is proven, what was only tested, and where the model ends. The numbers come from Jiwoo's invented room ([`examples/jiwoo`](../examples/jiwoo)); a test recomputes them, so the page cannot drift away from the code.

**Part I, from pixels to millimetres** ([`calibrate.py`](../skills/bodyjulja/scripts/calibrate.py)): sections 1–10. **Part II, from millimetres to a verdict** ([`validate_fit.py`](../skills/bodyjulja/scripts/validate_fit.py)): sections 11–17.

## 1. Notation

| Symbol | Meaning |
|---|---|
| $`p=(x,y)`$ | a pixel; $`x`$ to the right, $`y`$ **down**, from the top left corner |
| $`c=(c_x,c_y)`$ | the middle of the picture |
| $`f`$ | focal length in pixels |
| $`r(p)=(x-c_x,\;y-c_y,\;f)`$ | the ray through pixel $`p`$, seen from the lens, which is the origin |
| $`u`$ | unit vector pointing up in the room, written in camera coordinates |
| $`W, D, H`$ | room width, depth, height |

Camera coordinates use the **height of the lens above the floor as the unit of length**. A plane at height $`h`$ (in that unit) is then

```math
\{X : X\cdot u = h-1\},
```

because the lens itself sits at height 1. The floor is $`X\cdot u=-1`$. How many millimetres one unit is comes last, in section 8.

In the room, $`x`$ runs from the left wall to the right wall and $`y`$ from the near wall to the far wall.

## 2. The camera

A pinhole camera maps a point $`X=(X_1,X_2,X_3)`$ to the pixel

```math
x=c_x+f\,\frac{X_1}{X_3},\qquad y=c_y+f\,\frac{X_2}{X_3}.
```

Backwards, a pixel fixes a direction but not a distance: the point lies somewhere on $`t\,r(p)`$, $`t\gt 0`$. Every measurement below supplies the missing equation by knowing a plane the point lies on.

Ignored: lens distortion, a lens axis that is not in the middle of the picture, and pixels that are not square. What this costs is measured in section 10.

Phones state focal length as a 35 mm equivalent $`e`$. That number refers to the diagonal of the film (43.27 mm). A 4:3 picture with that diagonal is 34.6 mm wide, so

```math
f=\frac{e}{34.6}\times\text{long side in pixels}.
```

At 26 mm and 1,600 px, $`f=1202.3`$.

## 3. Vanishing points and the horizon

Take a line in the room, $`X(s)=A+s\,d`$. Its picture for $`s\to\infty`$ tends to

```math
\left(c_x+f\,\frac{A_1+s d_1}{A_3+s d_3},\;\dots\right)\;\longrightarrow\;\left(c_x+f\,\frac{d_1}{d_3},\;c_y+f\,\frac{d_2}{d_3}\right).
```

$`A`$ has dropped out. **All parallel lines run to the same pixel $`v`$**, their vanishing point, and $`r(v)`$ is parallel to $`d`$. In a picture, the ceiling edge and the floor edge of one wall are enough to find it: intersect them.

If $`d`$ is horizontal, then $`r(v)\cdot u=0`$. The pixels with $`r(p)\cdot u=0`$ form a line, the **horizon**. The ray through such a pixel stays at the height of the lens forever. So the horizon crosses every object in the picture at the height of the lens, no matter how far away the object is. That one fact is what lets a person measure a wall they are not touching.

For Jiwoo's first photo, the two edges of the left wall meet at $`v=(982.0,\;505.3)`$.

## 4. Focal length from a corner

Two walls at a right angle have horizontal directions $`d_1\perp d_2`$. With their vanishing points $`v_1,v_2`$, the rays $`r(v_1),r(v_2)`$ are perpendicular:

```math
(v_1-c)\cdot(v_2-c)+f^2=0\quad\Longrightarrow\quad f^2=-(v_1-c)\cdot(v_2-c).
```

This is what `lines_2` does. It needs both walls to converge visibly. When one wall is seen square on, its vanishing point runs off to infinity and the result is worthless; when the right side is not positive, the two "walls" cannot be perpendicular and the script stops.

## 5. Which way is up

- **Two walls**: $`u\parallel r(v_1)\times r(v_2)`$.
- **One wall and a vertical edge** with end pixels $`a,b`$: the edge lies in the plane through the lens with normal $`r(a)\times r(b)`$, so $`u`$ is perpendicular to that normal. It is also perpendicular to $`r(v)`$. Hence $`u\parallel\bigl(r(a)\times r(b)\bigr)\times r(v)`$. This removes camera tilt completely.
- **One wall only**: the camera is assumed not to roll, $`u\parallel(1,0,0)\times r(v)`$, and a roll of about 1.5° goes into the error (section 9).

The sign of $`u`$ follows from the direction bottom → top in the picture. For Jiwoo's photo $`u=(-0.026,\,-0.997,\,-0.075)`$: almost straight up the picture (negative, since $`y`$ points down), leaning a little.

## 6. Points on a plane

A pixel $`p`$ known to lie on the plane at height $`h`$:

```math
X=t\,r(p),\qquad t=\frac{h-1}{r(p)\cdot u}.
```

$`t`$ must be positive. A "floor" point above the horizon or a "ceiling" point below it is refused.

A pixel on a wall that stands on the floor line through $`A,B`$: the wall has the normal $`n=(B-A)\times u`$, and

```math
X=\frac{n\cdot A}{n\cdot r(p)}\,r(p).
```

Distances between two such points give widths, depths, the size of a window, its sill, and how far it is from the corner of the wall.

## 7. Heights

Let $`b`$ be a floor pixel and $`q`$ the pixel of something straight above it. The foot is $`X_b=-\dfrac{r(b)}{r(b)\cdot u}`$, and its horizontal part is $`g=X_b+u`$. Split the other ray the same way: $`r(q)=\rho\,u+m`$, with $`\rho=r(q)\cdot u`$ and $`m\perp u`$. The point sought is $`t\,r(q)`$ with horizontal part $`g`$. With clicks that are not exact, $`g`$ and $`m`$ are not quite parallel, so take the least-squares $`t=\dfrac{g\cdot m}{m\cdot m}`$:

```math
h=1+\rho\,\frac{g\cdot m}{m\cdot m}.
```

**The special case you can do by hand.** Hold the camera level. Then $`u=(0,-1,0)`$, the horizon is the row $`y_h=c_y`$, and the formula collapses to

```math
h=\frac{y_b-y_q}{y_b-y_h}.
```

That is: the whole object divided by its piece below the horizon. Two objects compared through it give the two lines of arithmetic in [how-it-works.md](how-it-works.md): 1,436 mm for the lens, about 2,290 mm for the ceiling. The full formula, which also knows the tilt, gives 2,350.

**Why a plain pixel ratio fails.** It assumes $`y_b`$ is the same row for the person and the wall, that is, that both stand at the same distance. In the example it is 246 mm off.

## 8. Millimetres, and passing the ruler on

A person of real height $`R`$ (shoes included) who measures $`h_\text{ref}`$ units sets the scale

```math
k=\frac{R}{h_\text{ref}}\ \text{mm per unit},\qquad L_\text{mm}=k\,L.
```

$`k`$ is also the height of the lens. Jiwoo measures 1.1949 units and 1,740 mm with shoes, so $`k=1456.2`$ mm; the ceiling measures 1.6141 units, so it is $`1.6141\times1456.2=2350`$ mm.

The next photo needs no person. Its reference is the ceiling, $`R=H`$. An error in $`R`$ is passed on as a factor: 3% too tall a ceiling makes everything measured with it 3% too long. The errors of two photos in one room are therefore **not independent**, which section 9 has to respect.

## 9. Where the ± comes from

There is no closed formula for the error of all this that would survive real cases, so it is simulated. One run disturbs every input within its plausible error and repeats the whole calculation, **through all photos, one after the other**: the ceiling that came out too high in photo 1 of run 57 is the ruler in photo 2 of run 57. Sums of partial lengths, and differences, are formed inside each run as well. This is how the dependence of section 8 gets into the result.

| Input | Disturbance |
|---|---|
| every picked point, $`x`$ and $`y`$ | normal, $`\sigma=0.25\%`$ of the long side (4 px at 1,600) |
| focal length unknown | log-normal around 26 mm, $`\sigma=10\%`$ |
| focal length stated by the photo file | log-normal, $`\sigma=3\%`$ |
| roll, if no vertical edge is given | normal, $`\sigma=1.5°`$ |
| height of the person, shoes | uniform over the stated range |

The click error was measured rather than guessed: over 132 points that agents picked in rendered photos, room corners and the person were off by 2.1 px (root mean square, per axis), at most 6.9 px. The simulation uses 4.

Let $`L_0`$ be the undisturbed result and $`L_1,\dots,L_{1500}`$ the runs. The stated tolerance is

```math
\pm=\max\Bigl(Q_{0.95}\,|L_i-L_0|,\;\;0.035\,L_0,\;\;\text{largest disagreement between photos}\Bigr),
```

rounded up to 10 mm, where $`Q_{0.95}`$ is the value that 95% of the runs stay within. The 3.5% floor stands for what is not simulated (distortion, posture, skirting). Windows, doors and switches get at least 50 mm, the width of a frame.

**Several photos of one length** are averaged with weights $`w_j\propto1/\pm_j^2`$, again inside each run, so shared errors do not cancel by mistake.

**What the ± does not contain** is a point on the wrong edge. No statistics on the picked numbers can reveal it. [`check_points.py`](../skills/bodyjulja/scripts/check_points.py) goes back to the picture instead. Along a picked line it compares the brightness $`I`$ on both sides,

```math
S=\Bigl|\operatorname{mean}_i\;\operatorname{clip}_{\pm6}\bigl(I(X_i+4n)-I(X_i-4n)\bigr)\Bigr|,
```

with $`n`$ the unit normal in pixels, and does the same for lines whose ends are moved by up to 80 px. If a line at another angle scores clearly better, it is named. Lines that are only shifted are left alone: those are usually the two sides of a skirting board.

## 10. Does the ± hold?

The promise is about three lengths **at once**: ceiling, width and depth are all inside their ± in at least 95 of 100 rooms. [how-it-works.md](how-it-works.md#3-where-the--comes-from) has the table: 400 simulated photo pairs for each of 11 conditions, 97–100% joint coverage, and three conditions outside the promise where it falls to 70–88% (clicks off by 8 px, a 13 mm ultra-wide lens, a person standing 50 mm shorter than stated).

With 400 trials, a coverage of 97% is known to about ±2 points. That is a test of the stated conditions, not a proof for every photo.

## 11. The layout

Furniture always stands square to the walls. An item of size $`w\times d\times h`$ takes the footprint $`(w,d)`$ if it faces the near or far wall and $`(d,w)`$ otherwise. Its position is its gap $`g`$ to a wall:

```math
x_0=g\ \text{(from the left)}\qquad\text{or}\qquad x_0=W-g-w\ \text{(from the right)},
```

and the same for $`y`$ with $`D`$. So **every edge is a function of the form $`\alpha W+\beta`$ with $`\alpha\in\{0,1\}`$** in one direction, and of $`D`$ in the other. Section 13 rests on this.

Oversize grows away from the wall the item is placed from. An item on a desk is lifted by the oversize of the desk. Things on the floor cannot get closer to a wall than the skirting, so a smaller gap is read as the skirting.

## 12. The checks

Each check is a margin $`m`$ in millimetres; it passes when $`m\ge0`$. For two intervals let $`\operatorname{gap}(a,b)=\max(a_0,b_0)-\min(a_1,b_1)`$, negative when they overlap.

| Check | Margin |
|---|---|
| inside the walls | smallest distance to a wall, minus the skirting |
| ceiling | $`H-z_1`$ |
| overlap of two items | $`\max(\operatorname{gap}_x,\operatorname{gap}_y,\operatorname{gap}_z)`$: two boxes are apart if they are apart in one direction |
| door swing | $`\sqrt{\max(a_0,0)^2+\max(v_0,0)^2}-\ell`$, for a leaf of width $`\ell`$ |
| free space in front | distance to the next thing on that side, minus the space needed |
| window | sill height minus top of the item, if it stands within 300 mm of the window |
| switch | must not be covered by anything within 150 mm of the wall |
| way in | section 14 |

**The door.** Put the hinge at the origin, the first axis along the wall towards the latch, the second into the room. The leaf sweeps the quarter disc of radius $`\ell`$. A box $`[a_0,a_1]\times[v_0,v_1]`$ that reaches into this quarter has its nearest point to the hinge at $`(\max(a_0,0),\max(v_0,0))`$. It touches the disc exactly when that point does.

Chairs are pushed around, so they may slide up to 350 mm under a desk and do not count for the paths.

## 13. The verdict, and why it can be trusted

The uncertain lengths span a box

```math
B=\prod_i\,[\,\ell_i-\pm_i,\;\ell_i+\pm_i\,].
```

- 🟢 **FITS**: every margin is $`\ge0`$ at **every point of $`B`$**.
- 📏 **MEASURE FIRST**: all margins are $`\ge0`$ at the stated sizes, but not everywhere in $`B`$.
- 🔴 **CONFLICT**: a margin is negative at the stated sizes.

Trying the corners of $`B`$ is not enough. A pole placed from the right wall can pass a pole placed from the left one: apart in the smallest room, apart in the largest, touching in between. And sampling can miss a narrow band. So the box is reduced in two steps to finitely many points that decide it.

**Step 1: lengths with one bad direction.** For fixed $`W,D`$, each margin of the first seven checks is monotone in every other length:

- larger furniture brings every edge closer to everything on the side it grows to, and never opens a gap;
- a lower ceiling, a wider door leaf, a wider or taller window only make margins smaller;
- the sill hurts in both directions, but in two separate places: a lower sill at the bottom edge, a higher one at the top edge. Both can be put into one layout, bottom at its lowest and top at its highest;
- a position along a wall with ± $`t`$: a window that may be anywhere in $`[s-t,s+t]`$ blocks an item exactly when the window widened by $`t`$ on both sides does. The same holds for a switch and for the strip a door sweeps. The union over all positions is again an interval, so widening is exact, not a rough bound.

So for each $`(W,D)`$ one layout with everything at its bad end decides all these checks: it passes if and only if every layout in $`B`$ with this $`W,D`$ passes.

One exception is on the safe side: an item on a desk of uncertain height is counted from its lowest underside against everything but the desk itself, so no height in between is skipped.

**Step 2: width and depth.** Now only $`W`$ and $`D`$ are left. By section 11 every quantity that a check compares with zero in the $`x`$ direction (an edge against an edge, an edge against a required distance, an edge against the hinge) has the form $`\alpha W+\beta`$. It is zero for at most one $`W`$. Collect all these values, $`W_1\lt\dots\lt W_n`$, inside the range.

> Between two neighbouring values no compared quantity changes sign. Every "is it on this side of that" has a fixed answer there, and so does each check that is built from such answers.

So it is enough to try the values $`W_j`$ themselves, both ends of the range, and one point between each two neighbours. The same goes for $`D`$. The checks combine a condition in $`x`$ with a condition in $`y`$ (two boxes overlap if they overlap in both), so all pairs $`(W_j,D_k)`$ are tried.

The door needs one more word, since its margin contains a square root of both directions. For a door in the near or far wall, the first coordinate depends on $`W`$ and the second on $`D`$. Between critical values each is linear and does not change sign, so the squared distance is a sum of a function of $`W`$ and a function of $`D`$, each of them monotone on its interval. The minimum over a cell is at a corner of the cell, and all corners are tried.

**How this was tested.** The proof covers the method; the program could still have a bug. So the program is run against brute force: 12,000 random rooms with up to 80 random points of $`B`$ each, and 3,000 rooms full of thin poles scanned in 3 mm steps. No layout inside $`B`$ contradicted a FITS. An earlier version, with the widening of step 1 switched off, was caught by the same scan.

## 14. The way in

A person is a disc of diameter $`p=500`$ mm. Every item with an access side has to be reachable from a doorway.

The floor is a grid of $`s=25`$ mm. $`\delta(q)`$ is the distance from grid point $`q`$ to the nearest obstacle (furniture, and walls beside the doorways). The best path to $`q`$ is the one whose narrowest spot is widest:

```math
w(q)=2\max_{\text{paths}}\;\min_{q'\in\text{path}}\delta(q').
```

This is Dijkstra's algorithm with "add" and "minimum" replaced by "minimum" and "maximum". The report quotes $`w`$. For the thousands of what-if rooms only the answer "at least $`p`$ or not" is needed, so all cells with $`\delta\lt(p-s)/2`$ are closed and the rest is flooded from the doorways. Both give the same answer.

**What the grid costs.** $`\delta`$ changes by at most 1 mm per mm.

- Between two neighbouring open cells no point is further than $`s/2`$ from one of them, so the clearance there is at least $`(p-s)/2-s/2`$. A path called wide enough is really at least $`p-2s=450`$ mm wide everywhere.
- Every point of the floor is within $`s/\sqrt2=17.7`$ mm of a grid point. A real path of width $`p+11`$ mm or more is always found.

A door narrower than $`p`$ is judged by its exact width, not by the grid.

**Under uncertainty**, the bad ends are taken as in section 13, with a narrow door leaf instead of a wide one. The standing zone in front of an item has the width of the item as entered and a fixed outer edge, so that larger furniture can only take floor away. The door is first replaced by the part of the doorway that is open wherever the door sits, which is on the safe side; if that fails, the door is moved along its wall in steps of 25 mm. Room sizes are tried where a gap between two obstacles reaches $`p`$ or $`p-s`$, diagonal gaps included.

Because of the grid, this check is **accurate to its resolution, not exact**. That is why the guarantee for it is stated separately: within 50 mm of path width.

## 15. What to measure first

If a check fails somewhere in $`B`$, the user needs to know which tape measurement settles it.

**One length at a time.** Move length $`i`$ alone and bisect for the value $`\ell_i^*`$ where the check flips. That gives "at least 3,200 mm", or for a position "within 51 mm of 1,520 mm". Its share

```math
\sigma_i=\frac{|\ell_i^*-\ell_i|}{\pm_i}
```

says how much of the stated error has to come true before it breaks. The list is sorted by $`\sigma_i`$, most fragile first.

**Only together.** Sometimes no single error does it, but two or three add up. Move all of them along the line from the stated sizes to the bad corner,

```math
\ell(\sigma)=\ell+\sigma\,(\ell_\text{bad}-\ell),
```

bisect for the largest $`\sigma`$ that still passes, and give each length its value at that point. Lengths whose limit can be dropped without breaking the check are dropped. If every remaining one meets its limit, the check passes, with everything else at its worst.

## 16. Open floor

The open share counts cells of 50 mm not covered by furniture. The "largest free spot" is the largest empty rectangle: an optimal one can be pushed outward until each side touches the edge of something, so only the edges of furniture, door swings and access zones have to be tried as sides. For the door, its square is used instead of the quarter disc.

## 17. Where the model ends

- **Rectangular rooms.** Columns and missing corners can be entered as blocks. Walls that are not square, or sloping ceilings, cannot be described.
- **Furniture square to the walls.** No diagonal placement.
- **One ± per item**, applied to width, depth and height alike.
- **Doors** are a flat leaf that opens 90° and stops at the wall.
- **Delivery** through the front door, lift and stairs is not computed. A tall cabinet that cannot be tipped up is pointed out when its diagonal $`\sqrt{h^2+\min(w,d)^2}`$ exceeds the lowest plausible ceiling.
- **The guarantee is conditional.** FITS means: it fits if every true length is inside its stated ±. Section 10 says how often that holds for photo estimates. Sizes entered as exact are taken at their word.

## Constants

| In the code | Value | Meaning |
|---|---:|---|
| `calibrate.RUNS` | 1500 | runs of the simulation |
| `calibrate.COVER` | 0.95 | share of the runs inside the ± |
| `calibrate.CLICK` | 0.0025 | click error, share of the long side |
| `calibrate.SENSOR` | 34.6 | mm, width of a 4:3 picture with the diagonal of 35 mm film |
| `calibrate.MIN_RELATIVE_TOL` | 0.035 | least relative ± |
| `calibrate.EDGE` | 50 | mm, least ± for things on a wall |
| `calibrate.LENS_STATED` | 0.03 | spread of a focal length from the photo file |
| `calibrate.WIDE` | 20 | mm, below this a lens counts as ultra-wide |
| `validate_fit.CELL` | 25 | mm, grid of the walking paths |
| `validate_fit.CHAIR_TUCK` | 350 | mm, how far a chair slides under a desk |
| `check_points.AROUND` | 80 | px, how far a clearer edge is looked for |
