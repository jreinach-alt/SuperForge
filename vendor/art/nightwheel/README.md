# nightwheel — the machine's pictures

First-party. Every picture here is made from numbers: `src/scene_nightwheel.py`
models and lights the machine in Blender 4.2 (Cycles) with no imported mesh,
image or font; `src/sprites.py` draws the small sprites; `src/compose.py`
turns the renders into SNES art (`src/quantize*.py`: palettes and tiles) and
`src/export.py` writes the indexed PNGs kept here. `src/mockups.py` and
`src/moon.py` draw stage 1's three stills.

| file | what |
|---|---|
| `tower_roof.png`, `tower_low.png` | the tower without its turning parts, 256 x 664 in two pieces, palette * 16 + colour; colour 0 of the roof is the sky |
| `front.png` | 32 x 83 cells: 1 = this tile stands before the live part |
| `wheel_256.png`, `wheel_128.png` | the great wheel, full and half size, 15 colours |
| `moon_256.png`, `moon_128.png` | the moon, likewise (`src/moon.py`: craters and seas from a seeded generator) |
| `pinion_128.png` | the pinion, 15 colours |
| `chain.png` | 16 lines of chain |
| `sprites.png`, `keeper.png` | steam, the crank, the bicycle, sparks; the keeper's 14 pictures |

`tools/gen_nightwheel_assets.py` packs these into the ROM's blobs. To render again:

The two scripts that run inside Blender are kept as `.py.txt`, because the
tree's own Python checks expect every `.py` to run without it: copy `src/` to a
scratch folder and drop the `.txt` first.

    blender -b --factory-startup -P scene_nightwheel.py -- out  3 64 wheel pinion
    blender -b --factory-startup -P scene_nightwheel.py -- out4 3 48 shaft roof body front
    python3 moon.py && python3 tall.py && python3 export.py ..

`soft.py` turns a part's render into its texture: edges that fall off into the dark
behind them, wear smoothed, so that a coarse nearest texel shows less.
