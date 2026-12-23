# nightwheel — the machine's pictures

First-party. Every picture here is made from numbers: `src/scene_nightwheel.py`
models and lights the machine in Blender 4.2 (Cycles) with no imported mesh,
image or font; `src/sprites.py` draws the small sprites; `src/compose.py`
turns the renders into SNES art (`src/quantize*.py`: palettes and tiles) and
`src/export.py` writes the indexed PNGs kept here. `src/mockups.py` and
`src/moon.py` draw stage 1's three stills.

| file | what |
|---|---|
| `body.png` | the machine without its turning parts, palette * 16 + colour |
| `front.png` | 32x28 cells: 1 = this body tile stands before the wheel |
| `wheel_256.png`, `wheel_128.png` | the great wheel, full and half size, 15 colours |
| `pinion_128.png` | the pinion, 15 colours |
| `sprites.png` | 320 OBJ names, 16 across: steam, the keeper, the bicycle, sparks |

`tools/gen_nightwheel_assets.py` packs these into the ROM's blobs. To render again:

The two scripts that run inside Blender are kept as `.py.txt`, because the
tree's own Python checks expect every `.py` to run without it: copy `src/` to a
scratch folder and drop the `.txt` first.

    blender -b --factory-startup -P src/scene_nightwheel.py -- out  3 64 wheel pinion
    blender -b --factory-startup -P src/scene_nightwheel.py -- out2 3 64 body front
    python3 src/compose.py && python3 src/export.py .
