# Blender scene and photorealistic renders

Optional. The verdict never depends on this, so finish stages 1–6 first. Start it only when the user wants to see realistic images or needs a `.blend` or `.glb` file.

```bash
bash $BJ/scripts/setup_blender.sh      # finds Blender, or installs headless bpy into .venv-blender; prints the command to use
```

Run the printed command. It writes `room.blend`, `room.glb` and quick previews `far.png` and `door.png`. Installing `bpy` downloads several hundred MB, so tell the user first.

## What you get

A room at exact size with openings, floor boards, lights and cameras, and simple furniture shapes whose outline equals the product size. Each product is one parent object named after its `id`, standing on the floor, so you can move it as a whole.

## Making it look real

Work in this order and look at a 720 px preview after each step:

1. **Replace the simple shapes** of the items people will look at. Model the real product from its photos, keep it inside the same outline, and parent it to the same object. Leave small things simple.
2. **Match the room**: floor colour and board width, wall colour, window type, lamp, all from the user's footage.
3. **Light**: daylight from the window first, then the ceiling lamp.
4. **View outside the window**: a plain sky is fine. If you generate a background picture, say so; do not present it as the real view.

Keep your changes in a separate Python script that opens `room.blend`. When the layout changes, rebuild the base and run your script again instead of repeating manual edits.

## Check each preview

- Everything stands on the floor, nothing floats or pokes through.
- Nothing large blocks the camera.
- Every product still has its listed outer size. If you scaled something to look better, undo it.
- The door side and the window match the user's footage.

## Final images

```bash
<printed command> --width 1600 --samples 64 --pano
python3 $BJ/scripts/build_viewer.py --room room.json --out out \
  --photo "From the door=out/far.png" --photo "Toward the door=out/door.png" --pano out/pano.png
```

Plan for a few minutes per image on a laptop GPU, and much longer on a CPU. Tell the user that the images show the estimated room: a render looks certain even when the numbers are not.
