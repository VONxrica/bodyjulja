#!/usr/bin/env bash
# Optional. Bodyjulja's checks, floor plan and 3D viewer do not need Blender.
# Prints the command to run blender_scene.py with, installing headless Blender (bpy) if needed.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"

for b in "$(command -v blender || true)" /Applications/Blender.app/Contents/MacOS/Blender; do
  if [ -n "$b" ] && [ -x "$b" ]; then
    echo "Blender found. Run:"
    echo "  \"$b\" -b -P \"$here/blender_scene.py\" -- --room room.json --out out --render"
    exit 0
  fi
done

venv="${BODYJULJA_VENV:-.venv-blender}"
if [ ! -x "$venv/bin/python" ]; then
  # bpy wheels exist only for specific Python versions, so try the likely ones.
  for v in 3.11 3.13 3.12; do
    py="$(command -v "python$v" || true)"
    [ -n "$py" ] || continue
    "$py" -m venv "$venv"
    if "$venv/bin/pip" install --quiet bpy; then break; fi
    rm -rf "$venv"
  done
fi
if [ ! -x "$venv/bin/python" ]; then
  echo "No Blender, and no Python version that bpy supports. Install Blender from https://www.blender.org/download/ and run this again." >&2
  exit 1
fi
"$venv/bin/python" -c "import bpy; print('Headless Blender', bpy.app.version_string, 'ready. Run:')"
echo "  $venv/bin/python \"$here/blender_scene.py\" --room room.json --out out --render"
