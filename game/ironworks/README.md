# Ironworks v2 • SuperForge FX
Two original industrial test levels for the SuperForge FX core on FXPak Pro Mk. III. These ROMs need your custom core. The normal stock GSU/FX3 core will not render them. No cartridge or firmware changes are included.

## Run
Use the same custom core and NTSC console setup as your SuperForge FX first run. Choose either SFC. Each boots directly into a 1,536-picture loop, around 51.2 seconds at 30 Hz. Camera poses are in ROM. The chip draws all pixels from textured triangles on each pass. Both maps are silent.

Press SELECT during the tour to take over. D-pad up/down flies forward/back, left/right turns, L/R strafes, X/B rises/sinks, Y/A looks up/down. START shows the flight result. Restart the flight from the result screen to resume the tour. This is a free camera with horizontal collision, not a walking player. No enemies, physics, AI or game simulation are timed.

## Hardware comparison
Record the display for one full loop before taking control. Check the HUD after its first second. 30/S is the flip count, MAX is the highest chip time, L00 means no late uploads. Photograph the START result with picture count, maximum, late, slow and failed transfers. Watch the doorway transitions at 1.6 and 4.8 seconds, then every 3.2 seconds. Try looking diagonally through a portal from the edge and turning close to a column. Any geometry drop, recurring hitch or failed transfer merits investigation even with a 30/S reading.

## Scope
Each map has 16 chambers on a 2,048 × 2,048 world grid with a 16-edge circuit plus four cross-links. Original materials include brick, oxidized metal, numbered plates, vents, emissive lamps, crates, caution stripes and sump surfaces. Both maps share architectural modules. They are scale proxies, not measured copies of a retail map. Rendering selects the current chamber and direct neighbors with the same geometry and vertex lighting. Beyond that, doors can open onto darkness, and fog now darkens distant openings sooner. Pools are opaque and lighting uses the chip colormap, vertex shading and fog.

## Reproduction
Use the same cc65, Python, Pillow, numpy, vendor/sffx_core.py and Mesen SFFX setup as the hall demo. The second layout needs its own build directory. Use a fresh directory when changing WORKS.

    OPENBLAS_NUM_THREADS=1 WORKS=0 make ironworks BUILD=build/foundry
    OPENBLAS_NUM_THREADS=1 WORKS=1 make ironworks BUILD=build/undertow
    python3 tools/bench_iron.py build/foundry final
    python3 tools/bench_iron.py build/undertow final
    python3 tools/bench_iron.py build/foundry pad
    python3 tools/bench_iron.py build/undertow pad
    python3 tools/export_iron.py build/release

## Evidence
The default NTSC chip model sustained 30 pictures per second. Foundry averaged 18.39 ms and peaked at 22.98 ms. Undertow averaged 18.67 ms and peaked at 23.16 ms. See [Warden](../warden/README.md) for the separate combat test.

Mesen SFFX default bus model, NTSC. Each tour test drives 3,120 display frames including boot and loop rollover. Results use the first 1,536 complete jobs for timing. CSV includes the extra jobs. Clock conversion is 8 MHz × 161 / 15. Across both tests the displayed count advanced once every two display frames after warmup, with zero reported late, slow or failed transfers and zero dropped triangles. Separate pad tests ran 817 display frames per map. Video previews decode shown VRAM tiles and CGRAM from the tour in order, scaled 3× at 30 fps without the separate text overlay. They are not live hardware captures or independent timing evidence.


## Lighting revision
One shared mesh per chamber now keeps fixtures, floor panels and lighting interpolation identical across thresholds. Post trim uses a texture in place of extra geometry. The fog range is 350 to 544 units and the lowest shade row meets the black background. The floor uses a 2×2 grid in standard rooms, the ceiling a single quad. These are fixed costs, independent of the viewer's room.

After rebuilding, run python3 tools/check_iron_seams.py build/foundry build/undertow from the SDK checkout. This creates diagnostic ROMs in the seam subfolders only, leaving playable files intact. Each pair crosses a room boundary by 1/256 world unit with camera angles and lamp animation held constant. We count pixels with absolute change of at least 32/255 in any RGB channel from the displayed VRAM and palette. Across 16 doors per map, Foundry went from 84,270 to 882 such pixel changes, Undertow from 85,917 to 919. This measures discontinuities in the sampled views, including changes from fog, geometry and shading. The controller tests hit 111 active triangles on Foundry and 125 on Undertow, close to the 128 per line limit. No physical FPGA run is included.
