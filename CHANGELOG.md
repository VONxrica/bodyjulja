# Changelog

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
