# Bodyjulja

I was moving into a new apartment, so I used myself as a measuring stick and built an AI agent skill.

**From your body to your interior.** *Julja* (줄자) is Korean for tape measure, and here that's you. But Bodyjulja doesn't stop at measuring. Your height gives the size of the room, and from there your AI agent goes on to the layout, real products, a 3D view of the room and a shopping list.

**See if it fits before you buy.** It tells you what fits, what doesn't, and what to measure before you order.

**No LiDAR. No floor plan. Just your camera.**

[한국어](README.ko.md)

![Bodyjulja's 3D viewer: a bedroom with bed, wardrobe and desk, and the verdict "Measure first"](assets/viewer.jpg)

## From tape measure to interior

| | You | Bodyjulja |
|---|---|---|
| **1. Measure** | Film the room and give your height | Estimates width, depth and height, each with an error range |
| **2. Lay out** | Say how you want to use the room | Finds a place for bed, desk and storage, and checks doors and walking paths |
| **3. Choose** | Name your taste, budget and favourite brands | Finds real products for those places, with sizes and links |
| **4. Style** | Turn the 3D room around and say what to change | Reworks the layout and suggests colours, lighting, curtains and rugs sized for the room |
| **5. Order** | Measure only what matters | Shopping list that separates what's safe to order from what to measure first |

The order matters: first a layout that fits, then your taste on top. If you want, the agent can go on to photorealistic images in Blender.

## The answer comes before the pretty picture

Jiwoo is 172 cm tall and has two photos of the room they're moving into. This is what Bodyjulja tells them:

> **MEASURE FIRST.** It fits on paper, but some estimates are too rough to order on.
>
> | Length | Now | Must be | Otherwise |
> |---|---:|---:|---|
> | room depth | 🟡 3,310 ± 180 | **at least 3,200 mm** | no room to get in and out of bed |
> | door position | 🟡 1,520 ± 60 | **within 51 mm of 1,520 mm** | the door hits the wardrobe |

Jiwoo measures those two, gets 3,240 mm and a door where the photo put it, and can order.

Every check runs with the sizes as estimated, and again across the whole range each estimate could plausibly be off by.

| Verdict | Meaning |
|---|---|
| **Fits** | Passes even if the estimates are off. |
| **Measure first** | Passes on paper, but an estimate could break it. Tells you which one. |
| **Conflict** | Doesn't fit. Change the layout or the product. |

You also get a [floor plan](docs/images/plan-2.svg), a shopping list, and the 3D room as a single HTML file that works offline.

## Install

```bash
npx skills add VONxrica/bodyjulja
```

Or copy `skills/bodyjulja` into your agent's skills folder, for example `~/.claude/skills/` for Claude Code.

You need Python 3.9 or newer, and [ffmpeg](https://ffmpeg.org) if you start from a video. Nothing else to install. Blender is only for optional photorealistic renders.

## Use it

Film the room, and stand in one shot with your whole body visible. Then ask:

> Here are two videos of the room I'm moving into. I'm 172 cm tall. Will a single bed, a 1400 desk and an IKEA PAX wardrobe fit?

When you have been there with a tape measure:

> The room is 3,187 mm deep. Check again.

Once the layout is settled, move on to the interior:

> Let's go with this layout. I like light wood, and I have about $800. Pick lamps and curtains too.

Already have measurements or a floor plan? Start with those. They beat any estimate.

## How it works

Jiwoo and their room are invented, so we know the room's true size and can check every answer. The furniture is real.

**1. Jiwoo is the ruler.** Comparing Jiwoo with the wall in pixels gives a ceiling of 2,084 mm. The true one is 2,330: Jiwoo stands closer to the camera, so they look too big. Bodyjulja finds the horizon from the wall edges instead. The horizon crosses everything in the room at the height of the lens, so it works at any distance. Result: 2,350 ± 110 mm.

![Photo 1: wall edges meet at the horizon, which crosses both Jiwoo and the wall at lens height](docs/images/photo-1.svg)

**2. The ceiling is the next ruler.** Jiwoo only has to appear once. In the second photo, the ceiling height just found gives the depth of the room: 3,310 ± 180 mm.

**3. The layout is tested until it holds.** The ± goes into every check.

| First try: conflict | Bed turned: measure first |
|:---:|:---:|
| ![Floor plan with bed and wardrobe side by side, marked red](docs/images/plan-1.svg) | ![Floor plan with the bed turned sideways](docs/images/plan-2.svg) |
| 480 mm between bed and wardrobe, 600 needed to open it | Fits at 3,310 mm deep, fails below 3,200 |

**4. The tape settles it.** The true depth is 3,240 mm. The photos were 7 cm too optimistic, inside the stated ±, and it was the first length Bodyjulja asked Jiwoo to measure.

**[The full walkthrough](docs/how-it-works.md)** has the arithmetic, where the ± comes from, and how often the ± held on simulated photos, condition by condition. **[The mathematics](docs/math.md)** derives every formula and shows why a verdict of "fits" covers every room size inside the ±.

## Seven stages

| Stage | What happens |
|---|---|
| **Capture** | Collect photos, video, your height and anything already measured |
| **Calibrate** | Turn pixels into millimetres, each with an error range |
| **Reconstruct** | Build walls, windows, doors and outlets; you confirm the plan |
| **Research** | Find products that suit your taste and the space, from IKEA, Desker, iloom or any other brand |
| **Furnish** | Place the products at their real size |
| **Validate** | Check collisions, door swings, walking paths and space to use things |
| **Export** | 3D viewer, floor plan and shopping list |

Furnish and Validate repeat until the layout works. All of it lives in one readable file, [`room.json`](skills/bodyjulja/references/room-json.md), so changing your mind costs one line.

## Every number says where it came from

- 🟢 **Measured**: someone used a tape measure
- 🔵 **Manufacturer**: from the product page, with the link
- 🟡 **Estimated**: from photos, video, or a typical size
- 🔴 **Conflict**: not enough space

No link, no 🔵. A size the agent only remembers counts as an estimate.

## Know the limits

- **Estimates are estimates.** Jiwoo's photos are simulated; real ones are messier. In [three rendered rooms](examples/virtual) that agents measured from pictures alone, no "fits" was wrong and 23 of 24 room sizes were inside their ± at the first attempt. The miss was a wrongly picked point, which a new check now points out. Door and window sizes were less reliable. On real footage of one room, two separate runs agreed to within 6 cm, but that room hasn't been checked with a tape measure yet. Measure before you order.
- **Colour and mood are suggestions.** The scripts check size and space. The agent proposes a style, and you choose.
- **Rooms are treated as rectangles.** Alcoves and columns can be added as blocks.
- **Delivery isn't checked by the scripts.** Think of stairs, lifts and the door the wardrobe has to come through.
- **Your footage:** Bodyjulja's scripts run on your computer and upload nothing. Your AI agent does look at the frames, so its provider's privacy terms apply.

## Try it without an agent

```bash
cd skills/bodyjulja/scripts
python3 validate_fit.py     --room ../../../examples/jiwoo/2-turned-bed.json --out /tmp/bodyjulja
python3 render_floorplan.py --room ../../../examples/jiwoo/2-turned-bed.json --out /tmp/bodyjulja
python3 build_viewer.py     --room ../../../examples/jiwoo/2-turned-bed.json --out /tmp/bodyjulja
```

Open `/tmp/bodyjulja/viewer.html`. Change a number in `2-turned-bed.json` and run it again.

To run the tests, go back to the repo root: `python3 -m unittest discover tests`

## License

[MIT](LICENSE)
