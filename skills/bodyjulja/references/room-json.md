# room.json

All lengths are millimetres. The example below is complete and works as it is. More of them: https://github.com/VONxrica/bodyjulja/tree/main/examples

## Directions

Stand with your back to the **near** wall and look at the **far** wall, which is normally the one with the main window. **left** and **right** are as you see them from there. Compass directions are not used, because "south-facing window" means something else to the person living there.

Positions along the left and right walls count from the near wall. Positions along the near and far walls count from the left wall.

## Example

```json
{
  "version": 1,
  "name": "Small bedroom",
  "lang": "en",
  "currency": "KRW",
  "room": {
    "width":  { "mm": 2780, "source": "estimated", "tol": 90 },
    "depth":  { "mm": 3240, "source": "measured" },
    "height": { "mm": 2360, "source": "estimated", "tol": 80 },
    "skirting": 12
  },
  "doors":    [{ "wall": "left", "hinge": 100, "latch": 900, "height": 2100, "opens": "in" }],
  "windows":  [{ "wall": "far", "from": { "mm": 780, "tol": 60 }, "width": { "mm": 1150, "tol": 50 }, "sill": 1100, "height": 1000 }],
  "fixtures": [{ "wall": "left", "at": 1090, "z": 1180, "kind": "switch", "label": "light switch" }],
  "furniture": [
    {
      "id": "desk", "name": "Desk", "category": "desk",
      "brand": "IKEA", "model": "…",
      "size": [1400, 650, 730],
      "source": "manufacturer", "spec_url": "https://…",
      "place": { "right": 30, "far": 50 },
      "facing": "left",
      "access": [{ "side": "left", "mm": 650, "why": "pull the chair out" }],
      "price": 129000
    }
  ]
}
```

Unknown fields are errors, so a misspelled `access` cannot be skipped without anyone noticing. For your own remarks use `note`, or any name that starts with `_`.

## Lengths and where they come from

Room width, depth, height and window sill can be a plain number or `{ "mm", "source", "tol" }`. A plain number counts as estimated.

| `source` | Use it when | Default ± |
|---|---|---:|
| `measured` | someone used a tape or laser, or it is on a floor plan they trust | 10 |
| `manufacturer` | you read it on the linked product page | 5 |
| `estimated` | everything else | 200 for width and depth, 100 for height and sill, 50 for furniture and door leaf |

`tol` is how far off the number may be, 0 or more. Take it from `calibrate.py` when you have it. Room size, door width, sill and positions are checked in both directions, furniture and window size larger only.

A size the user typed from a shop page is neither `measured` nor `manufacturer`: use `estimated` with `"tol": 10` and ask for the link. A bed given as 1500 × 2000 is usually the mattress; the frame adds 50–200 mm, so ask, or use `"tol": 150`. Without a `spec_url`, `manufacturer` is treated as an estimate.

Positions along a wall (`hinge`, `from`, `at`) take the same two forms, with one difference: **a plain number is used exactly as written.** Write `{ "mm": 780, "tol": 60 }` whenever the position was read from footage; the report then says how close it has to be ("within 40 mm of 780 mm"). Without `tol`, an estimated position gets ± 50. A door moves as a whole: `latch` is a plain number and follows `hinge`; the ± of the door width is the door's own `tol`. The `width` and `height` of a window work like positions: plain means exact.

When the user measured a door with a tape, set `"source": "measured"` on the door and write plain numbers. "Opening" and "leaf" differ by a few centimetres; the opening is the safe one to use.

## Fields

**room** — `skirting` is the thickness of the skirting board; furniture on the floor cannot get closer to a wall than this, so a gap of 0 means "against the skirting".

**doors** — `hinge` and `latch` are the two edges of the door along its wall, so their order tells which side the hinge is on. `opens`: `in`, `out` or `slide`. `height` is the top of the opening and decides whether a wall cabinet above the door is in its way; unless the door is `measured`, it may be 50 mm higher. Add `source` and `tol` for the leaf width. Include every door, since walking paths start there.

**windows** — `from` is the edge nearer to the start of the wall, `sill` the height of the lower edge, `height` the height of the opening. Use as many as there are.

**fixtures** — `kind`: `switch`, `thermostat`, `intercom`, `panel` (must stay reachable; `z` is taken as exact, with 60 mm of room above and below) or `power`, `comms` (may end up behind furniture; you get a note).

**furniture**

| Field | Meaning |
|---|---|
| `size` | `[width, depth, height]` as printed on the product page. Never swap them for rotation; `facing` does that. The height may be `"ceiling"` for something built in, such as a column. |
| `place` | Gap to one of `left`/`right` and one of `near`/`far`. Use the walls the item belongs to, so it moves with them when the room size is corrected. |
| `facing` | The wall its front looks at. A desk against the right wall faces `left`. A bed's front is its foot end. A chair faces the desk. |
| `access` | Free depth needed on a side to use the item. `side` is a wall direction, `why` appears in the report. Use several entries if several sides matter. |
| `category` | `desk`, `table`, `bed`, `wardrobe`, `shelf`, `chair`, `sofa`, `monitor`, `pc` or `other`. Sets its shape in 3D. `chair` also counts as movable: it may slide up to 350 mm under a desk or table and never blocks a path or the space in front of something. Enter an armchair that stays in its place as `sofa`. |
| `on` | The `id` of the item it stands on. It then goes up and down with that item; leave `z` out. Use it for everything on a desk, chest or cabinet. |
| `z` | Height of the underside, for things that hang on a wall or from the ceiling. They stay at that height whatever is below them. |
| `owned` | Already there; not counted in the shopping total. |
| `price` | In `currency`. Leave it out if you did not see one. |

**rules** — `{ "path": 500 }` is the narrowest passage that still counts as a way through, at least 300. Raise it to 700–800 for a walking aid or a pram, 900 for a wheelchair.

**lang** — `en` or `ko`, for all reports, the plan and the viewer.

**version** — `1`. Optional. Files written for any 1.x release keep working in later 1.x releases; a file with a higher number is refused with a message to update the skill.

## Rooms that are not rectangles

Use the enclosing rectangle and fill the missing corner with an owned `other` item that reaches the ceiling. The same works for columns and pipe boxes.

```json
{ "id": "bathroom", "name": "Bathroom corner", "category": "other", "owned": true, "source": "measured",
  "size": [1200, 1500, "ceiling"], "place": { "right": 0, "far": 0 } }
```

A built-in item stands against the bare wall (no skirting) and is not checked against the ceiling. Its `tol` covers its size, its place and its `z` together, so give a column read from a photo the ± of the least certain of them. For a beam, set `z` to the height of its underside.
