# Warden | SuperForge FX
A live single-room combat test based on the Foundry rendering path. Runs on the emulator core that `make sffx-core` builds; it has not run on a console. The first 512 pictures follow a looping camera route. Hold SELECT to take over. D-pad up/down flies, left/right turns. L/R strafe. X/B rise/sink and Y/A tilt. START shows results, START again re-enters. Try standing still just after boot and then moving sideways as the chest lights up.

The 238-triangle original enemy uses eight mesh poses, a repeating hover patrol, and a heading table aimed at the camera. The 65816 samples XYZ at launch every 64 pictures. A depth-tested cutout bolt travels to that point in 32 updates, with a 48-update lifetime. Speed varies with initial distance. Collision uses the padded ground grid and a box around the viewer. Walls and pillars absorb shots. Each hit costs one health, shown by the cockpit frame turning red (13 pictures, in and out in steps); the picture itself never changes colour. The frame is `sffx_cockpit` (docs/sffx.md, section 4): the picture keeps its 144 lines and the bar lies in 8 that were black. Left pillar: pictures a second. Right pillar: the line of the screen on which the upload was over, at worst, which must stay under 36. The result page also reads the last picture back out of video memory and counts the words that are not what the chip drew. `WARDEN_BAR=0 make warden BUILD=build/b0` builds it without the bar, the figures over the picture's edge. After the fifth hit, HP refills automatically. H is the cumulative hit count, capped at 99 on the display. There is no player weapon, enemy death, sound, or pathfinding. The free camera can pass through the actor. This test isolates the cost of a single active threat. It is not a full-level performance test.

## Reproduction

Use the hall demo toolchain with cc65, Python, NumPy, Pillow, and the emulator core of `make sffx-core`.

    OPENBLAS_NUM_THREADS=1 make warden
    python3 tools/warden_probe.py tour
    python3 tools/warden_probe.py stand
    python3 tools/warden_probe.py dodge
    python3 tools/warden_probe.py cover
    python3 tools/warden_probe.py close
    python3 tools/warden_film.py warden.mp4

## Emulator results

The 512-picture tour fired eight shots and registered two hits. Standing still produced five hits in five shots. Strafing and cover each avoided all three shots. The five scenarios held 30 pictures per second with zero late transfers or dropped triangles. The worst observed render job took 21.00 ms. Logs are in build/warden-tests/<scenario>/. See [Ironworks](../ironworks_tour/README.md) for the larger maps.

The clip is taken off the emulator's screen, 30 pictures per second. Test logs include renderer jobs and sampled game state. A blocked shot is a bolt that struck a grid obstacle or left the arena, including misses hitting a wall. Stale projectile coordinates are unused when shot is zero. Timings are model results using default bus slots. No hardware capture is included.
