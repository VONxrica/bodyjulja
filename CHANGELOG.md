# Changelog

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
