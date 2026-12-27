# The capability envelope — what this engine proves today

> Status: LIVE, derived from the tree. Every row below names the shipped game
> (and where useful the test) that **proves** it — there are no aspirational
> rows. To re-verify any line: open `game/<name>/game.toml` (each header is a
> ruling ledger: what the rail is, what it composes, what it refused and why),
> then run its tests (`tests/test_<name>*.py` boot the ROM on the emulator and
> read rendered output). The generated supply census lives in
> [`docs/09_feature_register.md`](../09_feature_register.md) §3 and `make register`
> gates it against the tree. **Where any document and the tree disagree, the
> tree wins** — this document was written under that rule and is read under it.

The point of this file: triage "my idea" without archaeology.

- **Proven** — a shipped game already does it. Part 1 finds the game; Part 2
  finds it by capability.
- **Near** — existing features, new composition. Per-rail work, not engine
  work. Part 3 shows what "exactly that" looks like in the library.
- **New** — a fresh feature with declared claims. Part 3 names the checklist
  and the two gates a new composition must pass.
- **Doesn't fit** — the substrate refuses. Part 3 lists the refusals the
  allocator makes for you and the limits it deliberately does not model.

Of the 60 rails in Part 1, 47 build to 524,288-byte ROMs, five (`breaker`,
`platformer`, `room`, `shmup`, `split_v_fight`) to 65,536 bytes, and eight
to more: `sffx_hall`, `sffx_first` and `sffx_room` to 1 MB, `alpenglow`, `nightwheel`,
`ironworks_tour` and `warden` to 2 MB, `ironworks` to 4 MB. All are gated in the `Makefile`'s
`gates:` block (`make rail-registered` fails if one goes missing).

---

## Part 1 — the library: 60 rails, one line each

### Complete games (8)

| game | what it is → what it uniquely proves |
|---|---|
| `microzero` | Title → race → results and the edges between them; the smallest complete game. Globals survive scene edges; the race scene composes eleven features at once (perspective floor, streaming, HUD band, proportional text, collision, car). |
| `platformer` | The flagship: four-scene arc (title → play → over/win → title) with a battery-SRAM continue. Restart-as-transition; two-layer stepped-band HDMA parallax (`platformer_bg`). |
| `shmup` | Vertical shooter, two scenes. Proves the restart ruling from the other side: BG1 untouched by play, but a banner cannot be unprinted on a running frame — a running scene reaches VRAM only through `bg_text`'s one-cell VBlank queue. |
| `breaker` | Paddle-and-ball, two scenes. A wall of 180 cells can only be rebuilt in `play::enter` under forced blank — restart is spelled as what it physically is, a scene transition (`sm_request` refuses self-transitions). |
| `rpg` | Mode 7 perspective overworld walked on a tile grid, mosaic wipe into a Mode 1 town, opaque BG3 dialog with paged text, battery save, music surviving the swap. Debuts `dialog`; everything else composed. |
| `room` | Playable windowing: a carried lantern built from WH0/WH1 per scanline (`window_iris`), three scenes, one song persisting with per-room echo, a visit count that survives power-off, an OBJ pip HUD. |
| `racer` | Kart on the perspective floor: accel/coast, off-road drag with the map as collision ground truth, day-night COLDATA cycle, pause, race music. The channel-pressure rail: 7 of 8 HDMA channels, vblank/active phase sharing. |
| `brawler` | Two animated 32×32 fighters with an HP/FOE/WINS text HUD. The one allocator `partial` in the set: the second OBJ name table (resolution in `engine/features/brawler_obj/feature.toml`). |

### The Mode 7 line (9)

| game | what it is → what it uniquely proves |
|---|---|
| `m7_dungeon` | Rotating static-affine dungeon floor; the cast projected through the matrix transpose (`m7_project`, fixed pivot); tank controls, world-space `col_map`, wall-turn patrol, knockback, win card. |
| `m7_oshoot` | Run-and-gun on the spinning floor; the pivot re-pins to the player every frame (the moving-pivot stress `m7_dungeon` doesn't have); gameplay entirely in world space; `pool`'s second consumer; the scale-1.0 LUT used exactly as built. |
| `mode7_explore` | 512×512-tile overworld streamed through the 128×128 VRAM window as you walk; camera clamped off the toroidal seam; mosaic into a Mode 1 town interior and back — the mode swap spelled as a second scene so the allocator proves the two register owners never coexist. |
| `mode7_flight` | Free flight with input-controlled altitude driving the perspective scale. The 12.7 MB exact pose table becomes ~28 KB of baked factors joined per frame by the hardware multiplier (`m7f_cam`); day/night clock; zero dropped ticks over 240 worst-case frames (`tests/test_mode7_flight.py`). |
| `mode7_chamber` | Four cooperating per-scanline HDMA effects over one plane: barrel bow (`m7_barrel`, baked ROM matrix columns), perspective recession, a Mode 1 band at scanline 32, and a brightness vignette. |
| `railshooter` | On-rails forward shooter; `pool` debut; depth from a decoupled 1/z pinhole (explicitly *not* the matrix inverse) with pre-drawn size tiers and a depth-ordered OAM emit that never sorts. |
| `boss` | "The boss IS the screen": the Mode 7 BG layer scaled and rotated as one rigid image under a frame-indexed matrix track (`m7_track` debut) — reveal 5.0→1.5, free rotation at 1.5, death recede — with sprites and HP pips composited over it. |
| `boss_saucer` | The first reuse of `m7_track`, unchanged: the saucer grows in out of the star field and lunges at the camera — a 71 px disc to a 141 px one, the small end of what the wrap ceiling and the magnification floor leave — and fires a beam LANCED from its own emitter down onto your column; TAD audio composed into the fight. |
| `meteor_event` | Mid-level Mode 1 ⇄ Mode 7 cutscene: play freezes, BG platforms are captured into a declared 40-slot OAM claim, the meteor grows about a pinned pivot with a tumble, then the level is restored. Both swaps are SEAMLESS — no displayed frame is blanked; the images are boot uploads and the cut holds its forced blank inside one VBlank. |

### The split-screen line (8)

| game | what it is → what it uniquely proves |
|---|---|
| `split_v_demo` | The vertical window dual-view primitive: two cameras clipped to screen halves by PPU window 1, plus a seam bar. |
| `split_v_fight` | The seamless distance-driven split: two cameras onto one stage diverging with the fighters' distance, one VRAM copy, pixel-identical halves at zero separation; BG3 *is* the divider; second pad (`input2`). |
| `split_h_demo` | The cockpit raster split: BG3 instrument panel above, perspective floor below, HDMA rewriting BGMODE **and** TM at one seam — held under a live per-VBlank matrix rebuild. |
| `split_h_matrix_demo` | Two constant camera matrices swapped at the seam by HDMA: one world rendered at 8-px and 32-px checker periods in the same frame, for ~nil CPU. |
| `split_h_persp_demo` | Two full per-scanline perspective trapezoids stacked at a single-scanline seam, each a ROM-resident band-local pose streamed through indirect HDMA — four VBlank stores per frame. |
| `split_h_persp3_demo` | The same rail at three bands: the band count lives in a WRAM table's entry list, not the declaration — the pair of rails is the evidence. |
| `split_h_2p_demo` | Two pads, two independent Mode 7 cameras, one world, one frame; ROM pose streaming; sprites placed via `m7_persp_project`. |
| `split_h_irq_grad_demo` | Spends what the seam IRQ freed: two panning cameras, band 2's origin by IRQ, and a freed channel driving a per-scanline COLDATA gradient over the whole frame. |

### The screen-effect line (5)

| game | what it is → what it uniquely proves |
|---|---|
| `lakeside` | Real water: a drifting BG2 surface designated to the SUB screen and half-added onto the world by the PPU's own colour-math unit. The blend is asserted as an **equality** — `min((main + sub) >> 1, 31)` per 5-bit channel against CGRAM-decoded pixels — not a tolerance. Debuts the `[[claims.screen]]` / `[[claims.blend]]` vocabulary and the one-blender refusal set (`docs/99`). |
| `smelter` | Per-column vertical scroll for **zero HDMA channels**: in modes 2/4/6 the PPU reads BG3's tilemap as one scroll offset per 8-pixel column instead of as tiles, so the displacement rides the tilemap fetch a layer already pays for. Four plates on four harmonics over a melt that erupts column by column and CHURNS while it does (an 8-frame CHR swap under an unchanging tilemap) while a band of light drifts left to right across the wall behind it (a colour rotation over eight palette entries, 16 B a frame — the wall carries no pattern in its pixels at all). Both are motion the offset table has nothing to do with, shown apart from it by holding the flat control and watching them keep going; and WHICH mechanism each surface may have is decided by the constraint, not by taste — the wall must stay invariant under vertical displacement, and a palette cycle does not touch a pixel, with a knight standing on a plate and riding it — his collision reads the same word the picture is drawn from, which is what makes the offset a POSITION rather than a display trick. One 64 B VBlank transfer a frame, and 32 independent columns cost what 1 would. Debuts the `[[claims.video]]` / `[[claims.offset]]` vocabulary and the mode-dependent refusal set (`docs/100`), and generalises the per-scene disarm rule from a port to a whole LAYER'S IDENTITY. |
| `mill` | Mode 4: one word per 8-pixel column, and bit 15 of the word picks the axis, so hammers pump vertically beside belts that run sideways; a lift carries the player between two scenes ([`docs/100`](../100_video_mode_composition.md) §13). |
| `aurora` | Mode 3 with direct colour: a night sky drawn from 2048 colours on a palette budget of zero, leaving all 256 CGRAM words to the hills, figures and lettering ([`docs/100`](../100_video_mode_composition.md) §14). |
| `heathaze` | A mirage: BG1 displaced per scanline through `BG1VOFS`, so source rows are **duplicated and skipped** rather than sheared — the boiling a per-scanline `BG1HOFS` cannot produce — with a small `BG1HOFS` term beside it for turbulence. 65 baked phases at a 256 B stride put an animation frame one store from the channel's A1T high byte. Generalises the per-scene disarm rule from the blender to any HDMA-driven register. |

### Mechanics studies (11)

| game | what it is → what it uniquely proves |
|---|---|
| `sprite_game` | The OBJ-only catch game — no BG feature at all, a genuine `oam_sprites` isolation; `catch_dot` (`game/sprite_game/scenes/play.asm`) is the worked example of game-side AABB. |
| `hud_game` | The text-surface rail: one scene (edges are optional in the manifest schema), a movable sprite over a live SCORE line; the `backdrop`-not-BG-feature ruling. |
| `scroller` | The BG pipeline alone: a checkerboard scrolled four ways under a centred sprite. |
| `camera_follow` | The camera/world-space split: follow camera with world-edge clamp, sprite drawn at world − camera; carries the "allocator proves collision-freedom, not sufficiency" ruling. |
| `maze` | `col_map` against a hand-built walled map; the canonical per-axis move-check (diagonals slide along walls); the two-gate lesson — allocator OK, then the binding `.error` is the design review. |
| `jumper` | Jump physics end to end: take-off, ascent, head bump, apex, descent, landing snap, rest; display tilemap and collision world derive from one ROM blob, so what you stand on and what you see agree by construction. |
| `stomper` | Enemy resolution on jumper physics: land from above culls the enemy and bounces the player; side contact knocks back; a FOES counter and a CLEAR card. |
| `patrol` | The composition reference: sprites, BG terrain, text HUD, tile collision, jump physics and patrol beats all in one frame. |
| `scroll_run` | The page-seam world: a 512-px level across two BG pages with a platform straddling the seam, camera follow + clamp; its composition was probed before any ASM existed. |
| `platformer_stream` | Two-axis normal-BG streaming: a level four screens wide *and* tall through a 64×64-word four-page ring (`pfs_stream`) with no pop-in. |
| `four_pads` | Four players on four pads: a four-pad adapter in port 2 (`mtap`, docs/102) detected at boot, players 3-4 read every frame, each token moved by its own pad, a lamp per pad lit while it holds a button — and a player drawn only while ITS pad is connected (per-pad presence: an empty port 1 or 2, or an empty adapter slot, has no token and no lamp) (`tests/test_four_pads.py`, `tests/test_mtap.py`). |

### Engine trials (2)

| game | what it is → what it uniquely proves |
|---|---|
| `seam_irq_trial` | The scanline-IRQ debut: a seam V-IRQ delivers band 2's Mode 7 origin byte-identically to the classic HDMA control — proving a `wai` frame loop survives a second wake source and the seam HBlank fits four origin bytes, *inside* the engine spine every game uses. |
| `split_v_seamtrial` | The seamless split in isolation: zero new engine features — `split_v_bg` composed under a different director (a triangle-wave `spread` instead of fighter distance). |

### Enhancement-chip rails (16)

Two showcases (`alpenglow`, `nightwheel`); the rest are technology demos and hardware
tests, except `ironworks` and `sffx_room`, which are games.
[`chips.md`](chips.md) says which chip to reach for and what has run on a real
console.

| rail | what it is → what it uniquely proves |
|---|---|
| `gsu_demo` | The SuperFX (GSU-2) debut: up to 24 spinning flat-shaded solids, imported from `.obj` meshes, drawn by a hand-written GSU rasteriser into a 256x128 BG1 canvas and copied whole inside an NMI forced-blank band; a BG3 HUD of faces, triangles, measured fps and GSU clock. Game Pak RAM equals a Python reference render byte for byte; refuses to start the GSU behind a multiplayer adaptor (`tests/test_gsu_demo.py`, docs/notes/gsu.md). |
| `gsu_m7_demo` | SuperFX solids as **sprites** over a live Mode 7 floor. The camera flies and turns over a wrapping floor; up to 8 flat-shaded solids, spinning and hovering, are drawn by the GSU in OBJ mode into a double-buffered sprite atlas, placed by OAM (depth-sorted, edge-clipped, sized 16 or 32 to the drawn box), and shown at the camera they were drawn for. The next job starts from the GSU STOP interrupt. A BG3 HUD band shows faces, triangles, fps, clock and object count. The atlas, OBJ VRAM and OAM equal a Python reference; screenshots are pixel-checked (`tests/test_gsu_m7_demo.py`, docs/notes/gsu.md §8). |
| `alpenglow` | **A film drawn by a SuperFX** (docs/notes/alpenglow.md): 2:49, nine scenes, a picture every second frame, timed by one table. The GSU draws every solid into one 256x192 canvas in true perspective, clipped by the screen and lit by a moving evening; Mode 7 carries a ground streamed along the whole way, with a horizon that sinks and leans. **Not all of it is live:** ground, sky and far peaks are painted in advance and streamed, turned, scrolled and coloured live; the walls and ground of the canyon, 350 pictures in about 12 s, were drawn in advance and are unpacked by the GSU. A 2 MB image, the most the board maps (`tests/test_gsu_rom2m.py`). The test plays the film and compares it with the plan it was made from: matrix in every picture, ground in all but the recorded ones, tiles and sprites in every 9th, whole screens in every 40th (`tests/test_alpenglow.py`). The final film has not itself run on a console; the cut just before it was watched there, and an earlier one ran whole, none late ([`chips.md`](chips.md)) |
| `gsu_msu_proof` | **The SuperFX and the MSU-1 in one ROM**, and the console gate for that pair: one launch, no buttons. `gsu_m7_demo`'s scene at 60 fps while the MSU-1 plays a track and 64 KB is read from the `.msu` file, 1 KB a frame, every word checked; then 5 s of `msu1_fmv2` film on the SuperFX cart; then a result screen, PLAYED OK or PROBLEM and the first thing that went wrong. Tests read WRAM against the file byte for byte, a new picture in OBJ VRAM after every frame of a load, the film's VRAM and CGRAM against its records, the recorded audio's pitches and sides, and the SPC song when the chip or the track is absent (`tests/test_gsu_msu_proof.py`, `tests/test_gsu_msu_proof_audio.py`; docs/notes/gsu.md §9). |
| `gsu_copytest` | Not a game: a hardware test. One launch, no buttons, nine DMA copies that each differ from the last in one thing; it names any that stops the console. It found the fault in our test console (docs/01), and it is the one ROM the build lets fire that channel (`tests/test_gsu_copytest.py`, [`chips.md`](chips.md)). |
| `sa1_demo` | The SA-1 board, a second CPU on the cart. A 128×128 rotozoom drawn by ONE kernel on EITHER CPU (A switches) into a BW-RAM bitmap, delivered to VRAM by **character conversion type 1** every image; the HUD shows measured frames per image for each CPU. Tests read the SA-1's maths-unit product out of I-RAM, the bitmap out of BW-RAM against an independent Python re-render, the converted tiles out of VRAM against a Python planar encoding (pixel-order sensitive), 16 consecutive screenshots per CPU against whole renders (no torn frame), the self-check's MATCH and its detection of planted corruption, and the images/s gain off VRAM per real second on NTSC and PAL (`tests/test_sa1_demo.py`, `tests/test_sa1_cart.py`; docs/notes/sa1.md). |
| `nightwheel` | **Large parts turned and scaled live.** docs/notes/nightwheel.md: a 192-line wheel or a 136-line moon on BG1 and a 64-line pinion on OBJ, drawn by the SA-1 from ROM textures at any angle and any size at 30 pictures a second, inside a tower 664 lines tall that is streamed as the view climbs, with a light that stays put while the wheel turns. Tests compare consecutive screenshots, pixel by pixel, with an independent floating-point rotation of the source art (`tests/test_nightwheel.py`, `tests/nightwheel_reference.py`). A whole round ran on an NTSC console, none late and the emulator's pixels at 12 places, and the show was watched there: the picture is right ([`chips.md`](chips.md)). On PAL in the emulator only. |
| `sa1_boost_demo` | **Boost**: a game's whole per-frame update on the SA-1, the S-CPU doing the commit (OAM DMA, HUD, the present half). One source builds two ROMs: an SA-1 cart (`boost = true`: update state in I-RAM and BW-RAM) and a plain LoROM cart (`--board plain`: the same state in direct page and WRAM). Sparks chase an attractor; the D-pad sets the count, a boot sweep finds the largest count that holds full rate. Tests read how far each build's update loop gets in the same real time (the update-time ratio), the sparks' state out of BW-RAM / WRAM against a Python reference, every frame's OAM against the reference's images, and the frame rate from OAM changes per real second, on NTSC and PAL, both builds (`tests/test_sa1_boost_demo.py`; docs/notes/sa1_boost.md). |
| `sffx_room` | **The smallest 3D game on the SuperForge FX chip, and the one to copy** (docs/notes/sffx.md): a brick room, a block in the middle, a gem that moves when it is touched; the tenth ends the game. One scene file of 65816 code, a world made by 150 lines of Python. A pilot in the test plays all of it from outside; VRAM and CGRAM of six pictures are the reference model's, byte for byte (`tests/test_sffx_room.py`). Run in the emulator only |
| `sffx_hall` | The SuperForge FX chip's first game scene: a nave of lanterns flown freely with the pad, textured, lit and depth-buffered, 30 pictures a second, each one's cost shown over it; START ends on PLAYED OK or PROBLEM and what. Without the chip, or beside a multiplayer adapter, a text screen says so and the chip is left alone. Tests read every display list out of cart RAM against the same integers in Python, VRAM and CGRAM of 14 pictures against the chip's reference model, and a build with planted late windows (docs/notes/sffx.md) |
| `sffx_first` | **Has run on a console** (2026-12-24, 30 pictures a second, none late; docs/notes/chips.md). The ROM for the SuperForge FX chip's first run there: eight stages in 30 seconds without a button (the ROM's sum, all 128 KB of cart RAM, the chip's identity, its smallest job, one picture, 600 pictures on a fixed path with six of them read back out of VRAM, an abort, the ROM and all cart RAM again), a result screen that names the stage, nothing saved. Every expected value is the reference model's. Tests make a fault in each stage from outside and read the screen off VRAM (docs/notes/sffx.md §8) |
| `ironworks_tour` | **Two maps of sixteen industrial rooms on the SuperForge FX chip**, 30 pictures a second on the emulator: a camera ride of 51 seconds that SELECT turns into free flight. The room you are in and its neighbours are drawn; a door beyond them opens on black. About one free view in 2,000 needs more than the chip's 128 triangles on a line, and the flight then ends on the PROBLEM page |
| `warden` | **One fight in one hall on the SuperForge FX chip**: a 238-triangle sentry that patrols, faces you, charges and shoots, against the 65816's own collision; dodge or take cover, no shooting back. In `sffx_cockpit`'s frame, the picture at its full 224x144: a bar of 8 lines under it with health, a warning that counts the shot in, and hits; pictures a second and the upload's worst line in the pillars. A hit reddens the frame, never the picture. Run in the emulator only (tests/test_warden.py) |
| `ironworks` | **A first-person shooter in two zones on the SuperForge FX chip**, with sound: ten rooms on foot (two kinds of machines, two weapons, a brass key, a switch, slime, a secret, a lift), then the Warden in two phases; title, options, pause, three skills, a result page. 30 pictures a second, steps of 1/30 s on every console, a bar of 8 lines under the full 224 x 144 picture. Walking bodies, rays and doors are features (`fpw_world`, `fpw_body`, `fpw_ray`); what can be seen is worked out on the PC, square by square. Played on a console (2026-12-25, docs/notes/chips.md; tests/test_ironworks.py) |
| `msu1_demo` | The MSU-1 chip (`msu1` + `msu1_fmv`, docs/104): CD-quality music streamed from `<rom>-1.pcm` with a loop point, a fade and a half-volume toggle; a 224×128, 20 fps, 90-colour video streamed from `<rom>.msu` into BG1 by VBlank DMA straight off the data port, double-buffered; and a fallback to the SPC song when the chip or the track is absent — the status line says which. Proven on recordings (loop, volume, fade against the source PCM), VRAM/CGRAM byte for byte against the file, and a busy-simulating twin that proves every wait waits (`tests/test_msu1_demo.py`, `tests/test_msu1_audio.py`). The music and video files are generated (`make msu1-content`), not committed. |
| `msu1_fmv_demo` | MSU-1 full-motion video v2 (`msu1_fmv2` + `blank_bands`, docs/105): a ~40 s film of this tree's rails — 224×144, 8bpp, 256 colours a frame, 30 fps (25 fps from its own stream on PAL) — streamed off the data port through a forced-blank letterbox the scene declares to the allocator, double-buffered in 64 KB of VRAM, with its soundtrack started on frame 0's flip. Proven byte for byte in VRAM/CGRAM at every park, pixel for pixel on screen, 2 parks a frame on both regions, every DMA window inside its deadline, A/V lock and 0.14 ms drift over 62 s on recordings (`tests/test_msu1_fmv_demo.py`, `tests/test_msu1_fmv_audio.py`). The film is generated (`make msu1-fmv-content`), not committed. |
| `last_light` | LAST LIGHT, a 70 s racing film for MSU-1, on a loop (docs/notes/106): the same player as `msu1_fmv_demo` (`msu1_fmv2` + `blank_bands`) with a film modelled, rendered and scored in this repo. START starts it again; SELECT, held, shows a verdict and the player's fault totals; without its files it says in plain words what to do. Proven from power-on on a short synthetic pack: every picture byte for byte, the loop's seam pixel for pixel, the verdict in both directions, the PAL stream (`tests/test_last_light.py`). The film is generated (`make last-light-content`), not committed. |

---

## Part 2 — the capability map

Capability → proving game(s) → feature(s). Features live under
`engine/features/<name>/`; the full claims-per-feature table is docs/09 §3.

| capability | proven by | feature(s) |
|---|---|---|
| **Scene flow** — multi-scene arcs, edges, enter/exit under forced blank | `microzero` (3), `platformer` (4), `shmup`/`breaker`/`rpg` (2 each), `room` (3) | `scene_mgr` (INIDISP commit, frame sync, phase machine), `fade` |
| **Persistent globals across edges** | `microzero` (results read the race), `rpg` (overworld camera survives the town), `platformer` (continue) | `[global]` blocks in `state.toml`; global-lifetime claims |
| **Single-scene games** — no edges, honestly declared | `hud_game`, `scroller`, `camera_follow`, `jumper`, `stomper`, `patrol`, `maze`, `sprite_game`, `scroll_run`, `platformer_stream`, most demos | `[[edge]]` is optional (`allocator/schemas.py`) |
| **Restart = scene transition** (a running scene cannot rewrite its map) | `breaker`, `shmup`, `platformer` | `scene_mgr` (`sm_request` refuses self-transitions) |
| **Mode 7 static-affine floor** (uniform matrix, scale 1.0) | `m7_oshoot` (the LUT exactly as built), `m7_dungeon`, `mode7_explore` | `m7_affine` (256-heading LUT) |
| **Mode 7 per-scanline perspective** (ROM-baked pose, indirect HDMA) | `microzero`, `racer`, `railshooter`, `rpg`, `split_h_demo` | `mode7_persp` + `pose_rom` |
| **Mode 7 world streaming** (4096×4096 world through the 128×128 window) | `microzero`, `racer` (at kart speed), `mode7_explore` (on foot, toroidal clamp) | `mode7_stream` (+ a floor feature's seed upload) |
| **Normal-BG streaming, two axes** | `platformer_stream` | `pfs_stream` — a sibling mechanism, not a `mode7_stream` parameterisation (its header says why). Verified in the tree (`tests/test_pfs_stream.py`, `tests/test_platformer_stream.py`); docs/09 §1's STREAM row still says "normal-BG streaming unproven here" — the tree wins. |
| **Altitude driving perspective scale** | `mode7_flight` | `m7f_cam` (separable hybrid: baked factors × hardware multiply) |
| **Scale-ramping affine tracks** (zoom/rotate composed, frame-indexed) | `boss` (debut), `boss_saucer`, `meteor_event` — each rail bakes its own track blobs | `m7_track` (player; format + contract in its `feature.toml`) |
| **Per-scanline matrix columns** (barrel/bow) | `mode7_chamber` | `m7_barrel` (baked ROM column sets, indirect by construction) |
| **Mode 7 ⇄ Mode 1 swaps** | `mode7_explore` (town), `rpg` (town), `meteor_event` (mid-level, with BG-to-sprite capture) | spelled as scene edges — one register owner per scene, proven by `check_reg_ownership` |
| **How the plane reads on screen** — the camera-style fact, stated plainly: FLAT OVERHEAD (a rotating map seen from above) is the static-affine set; TILTED INTO THE DISTANCE (a road-view horizon) is the per-scanline perspective set; FREE FLIGHT over it adds altitude | flat overhead: `m7_dungeon`, `m7_oshoot`, `mode7_explore` · tilted: `microzero`, `racer`, `railshooter`, `rpg`, `split_h_demo` · flight: `mode7_flight` | the same fact the two rows above state by mechanism (`m7_affine` vs `mode7_persp` + `pose_rom`; `m7f_cam`) |
| **Projection onto the floor** | `m7_dungeon` (fixed pivot), `m7_oshoot` (re-pinned pivot), `split_h_2p_demo` (perspective bands), `railshooter` (decoupled 1/z pinhole) | `m7_project`, `m7_persp_project`, rail-side pinhole |
| **Vertical split (PPU windows)** | `split_v_fight`, `split_v_demo`, `split_v_seamtrial` | `split_v_bg` (window 1 clip, seam bar) |
| **Horizontal raster band split** (BGMODE + TM at a seam) | `split_h_demo` (cockpit); as a Mode 1 band over the Mode 7 plane: `microzero`, `racer`, `railshooter` (HUD band, with `sky_band` — docs/09 §6.A), `rpg`, `mode7_chamber` | `split_band` (+ `sky_band`) |
| **Two cameras, one frame** | `split_h_matrix_demo` (two matrices), `split_h_persp_demo` (two trapezoids), `split_h_persp3_demo` (three bands), `split_h_2p_demo` (two pads) | `shm_cam`, `shp_cam`, `sh2_cam` |
| **Scanline IRQ mid-frame CPU** | `seam_irq_trial` (proof), `split_h_irq_grad_demo` (applied) | `irq` + `sit_cam` / `shg_cam` |
| **Windowing as a game object** (lantern) | `room` — incl. the disarm-on-exit path | `window_iris` (WH0/WH1 per scanline) |
| **Input: 1, 2 or 4 players** — auto-read pads with edge detection; players 3-4 behind a four-pad adapter in port 2, detected at boot, with a player-indexed `pad_btn` / `pad_btnp`, and per-pad presence (`pad_here`: which of the four pads is connected) | every game (`input`); `room`, `split_v_fight`, `split_h_2p_demo` (two pads); `four_pads` (four) | `input`, `input2`, `mtap` (docs/102 §7.2, measured: without the adapter 136 mc/frame and presence is the boot census only; with it, a call made after the automatic read costs 2,256 mc (1.65 lines), 2,594 / 2,626 mc (1.90 / 1.93 lines) on the two census calls in every 33; a call made at the top of VBlank, before the read starts, waits it out: 6,274-6,886 mc, 4.6-5.0 lines) |
| **SuperFX (GSU-2) coprocessor** — a cart whose header, Game Pak RAM map and bus hand-off are derived from claims; a GSU program assembled by our own assembler at its allocator-placed offset; flat-shaded polygons drawn into a 256x128 16-colour BG1 canvas, copied atomically in an NMI forced-blank band (never torn). Measured in Mesen2's GSU model (no frame rate was measured on a cart) at 21.48 MHz: ≈64 faces drawn at 60 fps and ≈191 drawn at 30 fps (140 and 420 faces in the scene, back faces culled), with small faces (≈68 lit pixels each); the full faces-vs-fps table at both clocks is docs/notes/gsu.md §5. A HUD self-check line compares a CRC of the canvas in Game Pak RAM with one of the canvas in VRAM (boot, and on X) and shows the GO-timeout code. Refuses to start the GSU when a multiplayer adaptor is attached at boot (power draw). It has run on a real console ([`chips.md`](chips.md)) | `gsu_demo` — Game Pak RAM equals the Python reference renderer byte for byte, VRAM equals Game Pak RAM, every canvas pixel of a screenshot checked, fps counted off screenshots step for step, the band release caught on INIDISP, the self-check CRCs equal Python's, the GO bound measured (`tests/test_gsu_demo.py`) | `gsu` (runtime), `gsu_poly` + `gpoly_rom` (renderer); the `gsu_ram` claim class; `tools/gsu/` (assembler, reference, fps table) |
| **SuperFX polygons as sprites over Mode 7** — the GSU's OBJ mode (`height = "obj"` screens in the `gsu_ram` claim class: SCMR, SCBR per buffer, tile prefix), a double-buffered sprite atlas copied as one linear 4 KB DMA, the next job started from the GSU STOP interrupt, OAM built with a depth sort, edge clipping and per-object sprite size, and the Mode 7 floor shown at the picture's own camera. Measured in the emulator: 60 fps to 320 faces at 21.48 MHz and 120 faces at 10.74 MHz; 640 faces give 36 / 21 fps (docs/notes/gsu.md §8.4). Worst line is 32 slivers of 34. Rates are the minimum over six different cold starts (power-on seed and load-write frame). The VBlank margin to HDMA init is about 6.0 lines NTSC (6.09 worst over a pad-driven input matrix, HDMAEN write by breakpoint; PAL 56.1), with a late-start guard; the allocator charges its 920 B of NMI hook CPU time (measured with the pad driving it) and scene_mgr's 234 B, and admits 284 B of extra `own_channel` DMA beside it; a late HDMA re-arm cannot tear the floor; it still owns OAM. Under the engine's per-frame re-arm rule it composes with other vblank DMA claims (a synthetic claim and `vwf` build and show the solids); `dialog` is refused on the VBlank budget and `oam_sprites` on the budget and by name (`gsu_obj.asm`), never a black screen. Hardened like v1: bounded enter job, NMI watchdog, region-aware fps, a HUD CRC self-check (Y). It has run on a real console ([`chips.md`](chips.md)) | `gsu_m7_demo` — atlas equals the reference, OBJ VRAM equals the atlas, OAM equals the reference's placement, screenshot pixels checked over the floor, fps counted off screenshots step for step, HDMAEN line on NTSC and PAL, no WRAM / Game Pak RAM read before written, first atlas equals the reference, sprites and floor re-rendered from OAM/VRAM/CGRAM/pose bins, watchdog / GO bound / self-check exercised (`tests/test_gsu_m7_demo.py`, `tests/test_gsu_opoly_ref.py`) | `gsu_obj` (OBJ runtime), `gsu_opoly` + `gopoly_rom` (renderer); `tools/gsu/opoly_ref.py`, `tools/gsu/opoly_fps_table.py` |
| **Sprite pipeline** — 544-B shadow, boot park, one VBlank DMA | every game with OBJ; isolated by `sprite_game` | `oam_sprites` |
| **Sprite pools** (spawn/despawn lifecycles) | `railshooter` (debut), `m7_oshoot`, `boss`, `boss_saucer` | `pool` |
| **Sprite priority** — OAM index order *is* priority; pinned slot ledgers | `railshooter` (`engine/features/rs_obj/feature.toml`'s front-to-back ledger), `room` (pips over heroes) | per-rail `*_obj` claims |
| **Second OBJ name table** | `brawler` — the set's one allocator `partial` | `brawler_obj` |
| **Fixed-cell text + live HUD cells** | every HUD game; live counters via the one-cell VBlank queue (`text_queue_cell` / `text_vblank_commit`) | `bg_text` + `text_dp` + `font_rom` |
| **Proportional (VWF) text** | `microzero` | `vwf` + `vwf_rom` |
| **Paged dialog panel** | `rpg` (open/page/close/reopen proven on screenshot pixels, `tests/test_rpg.py`) | `dialog` |
| **HUD regimes** | `hud_game` (BG3 text), `room` (OBJ pips), `boss` (sprite HP pips — BG3 does not exist in Mode 7), HUD band over Mode 7 (`microzero` etc.) | `bg_text`, per-rail `*_obj`, `split_band`+`sky_band` |
| **Tile-map collision** (world-space probe) | 12 games compose `col_map` — `maze` (hand-built map), `jumper` (map agrees with display by construction), `racer` (off-road ground truth), `mode7_explore`, `rpg`, `stomper`, `patrol`, … | `col_map` — measured 951.9 mc/query (`tools/measure_col_map_cost.py`); world bound by the includer |
| **Box collision (AABB)** | game-side inline, by ruling: `sprite_game`'s `catch_dot` is the worked example; `boss`/`boss_saucer` took the same ruling | (no engine feature — deliberate) |
| **Physics precedents** | `jumper` (full jump cycle), `stomper` (stomp), `breaker` (ball), `racer` (accel/coast/drag), `microzero` (car physics, `tests/test_microzero_physics.py`), `scroll_run` (page-seam runs) | per-rail game logic |
| **Audio** — music, SFX under music, persistence, echo | 28 games and 3 chip rails compose `audio`; `room` proves one song across three scenes + per-room echo (S-DSP asserted, `tests/test_slice_b_audio.py`); `racer` (pause + race music); `boss_saucer` (composed into a fight) | `audio` + `tad_rom` (vendored driver; `spc` claims) |
| **Streamed CD audio + full-motion video (MSU-1 cart)** — 44.1 kHz stereo tracks with a loop point, volume and fade; a data file streamed into VRAM/CGRAM by DMA off the chip's port; detection with an SPC fall-back when the chip or a track is absent | `msu1_demo` (311 KB/s of video in three VBlanks a frame, worst VBlank 5,248 B in two transfers) | `msu1` (program-wide `[[claims.msu1]]` occupant, the `MSU1` port name, bounded busy waits proven on a busy-simulating build) + `msu1_fmv` (`source = "msu1_data"` DMA claims); docs/104. Needs a flash cart that supports MSU-1; it has run on a real console ([`chips.md`](chips.md)) |
| **Letterboxed 8bpp FMV in sync with its music (MSU-1 cart)** — 224×144, 256 colours a frame, 30/25 fps, ~0.98 MB/s off the data port through forced-blank bands + VBlank; soundtrack locked to the VBlank count | `msu1_fmv_demo` (16,384 B a display frame in three windows; bottom band ends line 221, top band line 39) | `blank_bands` (the INIDISP gate, `gate_of` + the owner's `gates` consent) + `msu1_fmv2` (`phase = "blank"` GP-DMA claims, scanline IRQ via `irq`); `msu1_cue`/`msu1_go`; docs/105. Checks for a console run: every band/VBlank DMA's DAS (the S-CPU-A erratum; the gate uses its BBAD $FF workaround), a per-record sequence word (the cart's buffer), the console clock at every flip, with re-seek; a V-counter guard that skips any top-band step too late to finish before the picture; and fail-closed recovery (a failure after the shared region began shows black, never a torn picture); a 20 fps slow stream as the fallback (B). Hardware risk: the cart's sustained data rate is untested |
| **SuperFX + MSU-1 together** — polygons, a CD track and a background load from the data file in one frame, and the 8bpp film in another scene of the same cart | `gsu_msu_proof` — 60 fps with 1 KB a frame loading (94 mc a byte by CPU, no DMA channel, 0 VBlank bytes); VBlank margin 5.76 lines NTSC. On a console the solids, music and data were right and the film was not (docs/notes/chips.md) | `msu1_block.asm` (`msu1_read_block`), `gsu_obj_exit.asm` (`gobj_disarm`), `tap_check` + `boot = true` register claims; docs/notes/gsu.md §9. One coprocessor per cart: SuperFX beside the SA-1 board is refused |
| **Battery saves** | `rpg` (CRC-gated payload; test power-cycles and checks SRAM bytes *and* restored screen), `room` (visit count survives power-off), `platformer` (continue) | `save` (2×32 B slots, CRC-16, reject semantics — geometry "a choice, not a law") |
| **Transitions** | fades everywhere (`scene_mgr` phases); mosaic wipes: `mode7_explore`, `rpg`; freeze/capture/restore: `meteor_event` | `fade`, `mosaic`, scene edges |
| **Day/night + gradients** | `racer` (COLDATA day-night cycle), `mode7_flight` (free-running clock + horizon fog), `mode7_chamber` (vignette), `split_h_irq_grad_demo` (per-scanline COLDATA); `rgb_gradient` composed by 6 games | `rgb_gradient`, `rc_grad`, `shg_grad`, `met_glow` |
| **Colour math** — a layer designated to the SUB screen, blended onto the MAIN one by the PPU's own unit | `lakeside` — half-add asserted as an equality on decoded pixels (`tests/test_lakeside.py`), including the hardware's two edge behaviours: where the sub screen has no pixel the fixed colour substitutes and halving is DISABLED | `water` + `water_rom` + `lake_bg`; the vocabulary is `[[claims.screen]]` / `[[claims.blend]]` and the allocator holds one blender per scene — refusal set R1–R7, `docs/99` §5 |
| **Per-scanline layer displacement** — the picture bent, not redrawn | `heathaze` — `BG1VOFS` per line duplicates and skips source rows (the vertical axis is the whole character; `BG1HOFS` only shears); a second channel adds a small horizontal term | `haze` + `hz_rom` + `hz_bg`; 65 baked phases at a 256 B stride, so advancing the animation is one 8-bit store to A1T high rather than a table rebuild |
| **Per-column layer displacement, for no channel** — offset-per-tile: a BG's tilemap read as scroll data | `smelter` — every gap column's crust line and every plate column's top edge asserted at exactly `map row - word - 1` against the word the ROM holds for that column, on BOTH layers out of ONE table (`tests/test_smelter.py`). Three hardware rules measured on the binary: a column's word displaces the column to its RIGHT; screen column 0 cannot be displaced at all; and a layer's own `BGnVOFS` is the value for EVERY column whose word drives the other layer, so the fallback port is a whole-screen quantity and not column 0's (`docs/100` §12.1 — the defect that taught it, and the trade it forced). **And a player stands on it**: the knight's feet, read off the rendered frame, on the plate's top edge, read off the same frame, at the height the ROM's own word puts it — through a jump, a fall out of the world, a death by lava and the flat control. **And it SCROLLS**: four screens off one world-space table, the camera moving the DMA's read head rather than rebuilding anything, asserted at a camera two screens in | `smt_opt` + `smt_rom` + `smt_bg`; the vocabulary is `[[claims.video]]` / `[[claims.offset]]` and the allocator holds one mode per scene and refuses the table outside modes 2/4/6 — refusal set O1–O8, `docs/100` §5. **And the table can be read in BANDS**: `mill`'s melt reads three rows of it in one frame — the machines from the hall's row, the deck from a row with no enable bit, the channel from a ripple row — through `[[claims.offset_bands]]`, the composition's own HDMA channel on BG3VOFS (O10, `docs/100` §13.7); the same screen column carries a horizontal word in one band and a vertical one in another, asserted off the picture |
| **The VIDEO MODE as a declaration** — which layers exist, at what depth, and whether offset-per-tile runs | `smelter` (mode 1 and mode 2 across one edge, on identical art) | `[[claims.video]]` composes BGMODE; a screen designation of a layer the mode never renders is refused as inert (O8), which is R5's rule on the mode axis |
| **Per-scene disarm of a shared port** — the off state is a *composed feature*, not a convention | the blender: every rail composing `blend_off`; an HDMA-driven scroll port: `heathaze`'s `title` scene composing `hz_flat`; a whole LAYER'S IDENTITY: `smelter`'s `title` re-pointing BG3SC away from a page of scroll words | `blend_off`, `hz_flat`, `bg_text`'s BG3 `scene_writes` — Part 3 item 8 |
| **Camera regimes** | `scroller` (free scroll), `camera_follow` (follow + world clamp), `scroll_run` (clamp + page seam), `platformer`/`platformer_stream` (side-view), `racer` (steerable kart), `mode7_flight` (flight), `m7_oshoot` (rotate-to-face), the split line (two at once) | per-rail; the split `*_cam` features |
| **A second CPU on the cart (SA-1)** — the board declared by a feature, not by the rail: header bytes, BW-RAM size and slow-ROM MEMSEL derived from claims; I-RAM / BW-RAM as allocator classes; a one-job mailbox to run a routine on the SA-1; its maths unit, normal DMA and character conversion type 1 | `sa1_demo` — measured on the emulator, same kernel on either CPU. **Pipeline throughput** (images presented per real second, off VRAM): one image every **4.0 frames (NTSC) / 3.0 (PAL)** with the SA-1 drawing against **14.2 / 12.6** with the S-CPU — a **3.5× / 4.2×** gain for this demo's pipeline, not a CPU-speed ratio: the SA-1 is busy only ~3 of every 4 frames (2 of 3 on PAL), the S-CPU mode also waits out each present, and the baseline is a **slow-ROM** S-CPU (an SA-1 board forbids FastROM). **Pure compute**, sampled per frame from the mailbox and the S-CPU's kernel block: **≤3.0 vs 12.2** frames per image NTSC, **≤2.0 vs 10.5** PAL — **≈4×–5×** (a floor; docs/notes/sa1.md §7). Every hardware wait is bounded and reports to a WRAM diagnostic record, and a conversion self-check (VRAM read back vs the bitmap) shows MATCH/MISMATCH on the HUD. An earlier build has run on a real console (docs/notes/sa1.md §9) | `sa1` (`cart = "sa1"`, `[[claims.iram]]`, `[[claims.bwram]]`); demo content `sa1d_rz` / `sa1d_bg` / `sa1d_rom` |
| **Boost — the whole update on the SA-1** — `boost = true` on an SA-1 cart: the allocator moves boost claims and all user state into an I-RAM page and a BW-RAM block, the update runs on the SA-1 under one contract (D = page, DB = block), the S-CPU publishes and DMAs a double-buffered OAM image and keeps the HUD and present half; `--board plain` builds the same game for a LoROM cart | `sa1_boost_demo` — measured on the emulator. **Update time: Boost takes 0.26× (NTSC) / 0.27× (PAL) of the plain cart's time per object**, from how far each build's update loop gets in the same real time. The plain cart is the same game code on the S-CPU (FastROM, generic multiply through the PPU's signed multiplier), with no hand specialisation: both multiplies in the loop have constant k that a hand-tuned S-CPU version would reduce to shifts, which could roughly halve the plain time (not built). So the ratio is this demo's workload, not the best an S-CPU could do. Largest object count at full frame rate, on this multiply-heavy workload: **NTSC 27 plain vs 105 Boost (3.9×), PAL 32 vs 126 (3.9×)**, from OAM changes per real second. Both builds' state matches one Python reference at the tested snapshots, including at 128 objects where every update spans frames. A refused or timed-out SA-1 update is never published; the HUD shows the cause. The plain build's multiply must not be interrupted by writes to BG1HOFS/VOFS or M7A-M7D (shared latch; documented, not enforced). An earlier build has run on a real console (docs/notes/sa1_boost.md §7) | `boost` (+ `sa1`); demo content `sbd_obj` |
| **Textured, depth-buffered 3D on our own coprocessor (SuperForge FX)** — our own chip: an emulator core you build here, and an FPGA core for the FXPak Pro that is not published yet, nor is the cart firmware it needs. `sffx_first` and `ironworks` have run on a console. 224×144, 256 colours, 30 pictures a second from display lists the 65816 writes; the board declared by a feature, its shared RAM an allocator class, cart RAM writes possible only between jobs | `sffx_room` is the one to copy; `warden` has a moving enemy and a HUD. `sffx_hall`, measured in the emulator: 14.5 ms a picture mean, 21.4 worst over 1,970 pictures of a random flight (8–240 triangles), no late window, no cart RAM write beside a job; 34.8 worst and 44 slow pictures if the console leaves the chip one access a cycle and none during DMA. Limits: 368 triangles and 768 vertices a picture, 128 triangles on any one scanline; SlowROM; no multiplayer adapter (docs/notes/sffx.md) |
| **Region parity** — the same ROM at the same REAL-TIME speed on NTSC and PAL, opt-in per rail | 37 of the 60 rails under `game/` compose it — every playable plain-cart rail, the five screen-effect rails, and `sa1_demo` — and 34 of the 37 are measured, at a band of **0.994–1.027** against the **0.832** an uncompensated rail reads (`docs/98` §1); `four_pads` measures 0.99989 on its token's OAM X and 0.99919 on the x word behind it (`tools/rate_oracle.py four_pads`, 2026-11-13). The three not measured are `aurora` and `mill`, which compose it but are not in the oracle's `RAILS` registry (found during the four-pad remediation; not measured there), and `sa1_demo`, whose turn rate is scaled per elapsed frame and whose test measures images per real second on both regions instead (`tests/test_sa1_demo.py`). `sa1_boost_demo`, added after this count, composes `region` but not `tick_scale`: its sparks move per UPDATE by design, and its test measures frame rate per real second on both regions. `smelter` measures 0.99989 on `column_phase` AND, since it gained a player, 0.99989 again on `knight_cycle` (his run and his gravity jointly, which the phase's observable could not see) — to five places the same as `heathaze` all three times, because a shared scaler applied to different constants rounds the same way. **A rail that gains a moving character owes a second observable**: a region error in the physics leaves the animation's ratio untouched. Of the other 22, seven are determinism trials whose frame-indexed sweeps are the thing under test, and fifteen are chip rails (`sa1_boost_demo` above, `gsu_demo`, `gsu_m7_demo`, `gsu_copytest`, `gsu_msu_proof`, the five SuperForge FX rails, `msu1_demo`, `msu1_fmv_demo`, and the three showcases, which keep time on PAL by means of their own). NTSC is pixel-identical against every pre-change image | `region` (reads the console's region line once at boot, publishes `ES_RGN_PAL`) + `tick_scale` (the `TS_STEP` macro; no claims of its own, `depends = ["region"]`). Part 3 item 7 is what a consumer still has to decide |

---

## Part 3 — composing, and reading the edges

### Near vs new — how to tell

**Near** means: the mechanism already ships, and your rail supplies data and a
director. The library's own examples of *exactly that*:

- `split_v_seamtrial` — **zero new engine features**: `split_v_bg` composed
  under a different director (a frame counter instead of fighter distance).
  Everything below the (mid, spread) pair is untouched.
- `boss_saucer` — the first reuse of `m7_track`: the player, blob format and
  test shape are the boss rail's, unchanged; what is new is five track blobs
  and a cast. Its header states the norm: *"a composing rail that needed to
  change one would be an escalation, not an edit."*
- `m7_oshoot` — "NO NEW ENGINE FEATURE": renders at the exact scale the
  `m7_affine` LUT tabulates, consumes `pool` as shipped.

Expect near-work to include your rail's own `*_bg` / `*_obj` / `*_rom`
features — that is **per-rail work, not engine work**. The keystone BG pattern
(a tilemap built from declared geometry, written under the enter-time forced
blank) has a long chain of instances to crib from — `jumper`'s header lists
the seven before it (room/breaker/shmup/platformer/pfs/scroller/cf), and
`stomper_bg` / `brawler_bg` follow it. Per-rail `*_bg` exists
because the display features are welded to their art blobs by name —
`room_bg.asm` resolves six `room_rom` symbols, so composing it renders the
*room*'s art, not yours (`camera_follow` and `maze` both carry this ruling).

**New** means a fresh `feature.toml` with claims. The checklist is docs/09
§4.6; the fourteen claim classes are in `allocator/schemas.py`. Probe the
composition *before* writing ASM — `scroll_run`'s manifest was its first
commit, so an infeasible list would have stopped the build before any code.

**Two gates, and you must read both.** The allocator proves the claims
compose; it holds no opinion on whether the composition can produce your rail.
`maze` is the worked case: `room_bg` + `col_map` allocate OK, then `col_map`'s
six `.error`-guarded binding symbols stop the *assembly* because the room blob
has nothing they can point at. "The undefined-symbol error is the design
review." Run `allocate.py` AND ask what the bound symbols would render.

**Doesn't fit** shows up two ways. (1) The allocator refuses: two mechanisms
for one register set (`mode7_persp`'s HDMA claims own M7A–D, so it cannot sit
beside `m7_affine`'s CPU writes in one scene), two owners of BGMODE/TM in one
scene (why mode swaps are scene edges). These refusals are the product working.
(2) The substrate refuses and the allocator deliberately does *not* model it —
docs/01: at most 32 sprites / 34 slivers per scanline (hand-count crowded
rows; `railshooter`'s ledger shows the discipline), and BG3 does not exist in
Mode 7 (HUDs there are sprites or a `split_band` Mode 1 band).

### Composition prerequisites you cannot see from a distance

Each verified against the implementing file; open them before composing.

**1. `enter_scr` must be armed in `globals` — and the failure arrives late.**
Eight features' enter-time upload routines run through the shared 8-byte DP
scratch `ES_ESCR` (`room_bg`, `breaker_bg`, `shmup_bg`, `shmup_obj`,
`mode7_floor`, `split_v_bg`, `platformer_bg`, `platformer_obj` all reference
it), but none of them lists `enter_scr` in `depends` — its claims sit on the
**companion** because the shared code is top-level
(`engine/features/enter_scr/feature.toml` explains; docs/09 §4.1 names the
pattern). So the allocator will not drag it in: if your `game.toml` composes
one of those features without `enter_scr` in `globals`, allocation succeeds
and ca65 fails later with an undefined `ES_ESCR` — the symbol reaches
`engine_state_globals.inc` only when the feature is in the composition
(`allocator/allocate.py`, `emit`). The fix is one word in `globals`; the
detection is grepping the feature's `.asm` for `ES_ESCR` before you compose
it. (`bg_text`'s companion `text_dp` does *not* have this trap — `bg_text`
declares the dependency, so it is dragged in.)

**2. `rpg_logic`'s `t0` is a documented transient share — treat it as such.**
`engine/features/rpg_logic/feature.toml` declares `+14 t0 (2 B) shared
TRANSIENT scratch, consumed inside one call`; `rpg_logic.asm` adds the rule:
`rpg_town` and `rpg_obj` both use it, "never across a `jsr` that could reach
the other". `game/rpg/scenes/town.asm` (~line 400) shows the discipline in
action: a destination is carried on the *stack* across the `rpgt_blocks` call
because that routine uses the very same byte pair as its own index scratch —
an earlier form parked it in `RPG_T0` and read back garbage. If you extend the
rpg rail (or copy its shape), audit every value you hold across a call against
the callee's scratch use.

**3. `save`'s CRC LUT is bound by a label the *game* provides.**
`engine/features/save/save.asm` reads the table as `lda f:crc16_lut_bin, x` —
a blob label the feature references by name but does not define. Every
composing game's `main.asm` supplies it: a `crc16_lut_bin:` label +
`.incbin "crc16_lut.bin"` + two `.assert`s pinning `^crc16_lut_bin` and
`.loword(crc16_lut_bin)` to the emitted `ES_R_CRC16_LUT_ROM_BANK/_ADDR`
(`game/rpg/main.asm`, `game/room/main.asm`, `game/platformer/main.asm` are the
three worked instances — the asserts refuse the build if the `.segment` drifts
from the allocation). This label-plus-assert arrangement is the standard shape
for *every* `rom` claim (AGENTS.md "ROM claims"), and `make rom-unbacked`
gates that each claim's `.incbin` actually fills it. Also note the stated
non-init: SRAM cannot appear in `[init] zero` (an init-zeroed save is not a
save) — gate on `sv_load`/`sv_exists`'s `$FFFF`/`$FFFE` codes, never on raw
SRAM bytes.

**4. The `role` vocabulary — what a dir under `engine/features/` even is.**
Every `feature.toml` declares a `role`, and the build refuses an unknown one
(AGENTS.md's list): `feature` (supplies a demanded capability) · `blob` (ROM
data, no behaviour) · `companion` (holds claims for shared top-level code) ·
`consumer` (game-side user of an engine feature) · `game_logic` (game code
living there only because that is where the allocator looks) · `fixture`.
The census counts today: 73 feature, 44 blob, 3 companion (`enter_scr`,
`text_dp`, `text_chr`), 25 consumer, 10 game_logic. Read a `game_logic` dir
(`rpg_logic`, `race_logic`, `m7x_logic`, …) as a worked example of *your*
side of the line, not as engine surface. A new dir also owes a
`supplies / serves` line in docs/09 §3.1 — `make register` refuses one
without the other.

**5. The allocator does not police symbol REACH — the contracts do.** The
build refuses an undeclared *claim* and a raw *literal*, but a feature's ASM
that names ANOTHER feature's emitted symbol assembles fine once both are
composed — nothing checks that the use was agreed. That is what the binding
conventions exist for: includer-bound symbols behind named `.error` guards,
contract blocks at the top of the `.asm`, and the emulator test as the only
proof. Before consuming a symbol you did not declare, find its owner's
contract block; if there isn't one, you are proposing a new contract, not
using an existing one.

**6. Where a feature's contracts and clobbers actually live.** Three places,
in order: (a) the **`feature.toml` header** — ownership and binding contracts
(`m7_track`'s "THE CONTRACT — who binds, who indexes, who advances";
`mode7_stream`'s and `col_map`'s binding contracts continue at the top of
their `.asm`: includer-bound symbols, each missing one a named `.error`, plus
the multi-chunk `.assert` obligation the feature file cannot state for you);
(b) **per-routine comment blocks** in the `.asm` — register clobbers
(`room_bg.asm`: "`ES_ESCR+0` = source bank. Clobbers A, X, Y."); (c)
**`; WIDTH-RISK:` markers** on exported routines — the entry/exit width
contract (`col_map.asm`: "entered A16/I16, EXITS A8/I16"). These markers are
load-bearing, not decoration: the width lint cannot see cross-file callers
(CLAUDE.md rule 6), so the marker is the only statement of the contract your
call site must satisfy — and the emulator test is the only check.

**7. `tick_scale` scales a RATE — and what a number *means* decides whether it
is one.** Composing `region` + `tick_scale` does not make a rail
region-correct; it hands you `TS_STEP`, and you still classify every number you
feed it — by DIMENSION, not by where it sits (`docs/98` §2). A **velocity**
(px per frame) takes the ratio once. An **acceleration** (px per frame²) takes
it twice, and since `TS_STEP` applies exactly one, the second goes into the
BASE on the PAL arm — `game/jumper/scenes/sky.asm` is the one place that
arithmetic is spelled, and it re-asserts the rail's own no-tunnel bound on the
*scaled* constants rather than assuming a tuned number survives a scale. A
**playhead** into a baked per-frame table scales the cursor and leaves the
table byte-identical (`brawler`'s animation divider is untouched; what is
scaled is how fast the clock advances — `docs/97` §3.3). An **integer countdown
or duration** stays an integer and its consequence is disclosed rather than
rounded away — a PAL swing window is 20% wider. An **event per button press**
is not a rate at all, and is never scaled. What a consumer declares is two
`u16@dp` per scaled rate — the carried fraction and this frame's published
whole-unit step — in its own `state.toml` (`game/jumper/state.toml` is the
worked two-rate case, one pair for the run and one for gravity); `tick_scale`
claims nothing itself, and its `depends = ["region"]` makes the allocator
auto-include the flag, so listing only `tick_scale` in `globals` builds the
same bytes as listing both.

**8. A port a TRANSFER drives needs a per-scene OFF state, and that off state
is a composed feature.** `blend_off` exists because the composed blend state is
per scene and nothing carries it across an edge: a successor composing no blend
claimant writes nothing and inherits whatever CGWSEL/CGADSUB the predecessor
left. That was read as a colour-math fact. It is not. `heathaze` shows the same
hole on a scroll port — `haze` drives `BG1VOFS` per scanline, so at the end of
the scene the port holds whatever the last scanline of the last armed frame put
in it, up to six pixels of arbitrary displacement, and the next scene inherits
that. So `title` composes `hz_flat`, whose whole content is that port's flat
base, exactly as it composes `blend_off` for the blender. The rule is general:
**any register a transfer drives needs a claimant in every scene that must not
show its residue**, and the allocator will not infer one for you. Nor can one
feature cover both cases — where a transfer claims the port the CPU write must
be declared a `seed` the transfer overrides, and a seed with nothing overriding
it is itself refused (`allocate.check_reg_ownership`, checks 2 and 3), so the
port belongs to whichever feature answers for it *in that scene*.

`smelter` takes the same rule one step further, off a port entirely. Its
`works` scene is mode 2, where BG3's tilemap is **not a tilemap** — the PPU
reads its entries as per-column scroll offsets and never draws the layer — so
what the scene hands its successor is a BG3SC pointing at a page of scroll
words. A successor that drew text on BG3 without re-pointing it would render 64
bytes of vertical scroll positions AS GLYPHS. So the general form is not "any
register a transfer drives": it is **anything a scene establishes and its
successor does not re-establish**, up to and including what a layer MEANS.
Here the discharge is `bg_text`'s — all four of its BG3 registers are in
`scene_writes` and the title's enter writes all four — and
`tests/test_smelter.py::test_the_title_returns_with_bg3_a_layer_again` asserts
the returned title pixel-identical to the one before the works ever ran.

### Reading order for a new composition

1. Part 1 → pick the nearest game; read its `game.toml` header end to end —
   the "NOT COMPOSED, each for a reason" ledgers are case law you inherit.
2. Part 2 → for each capability you need, open the proving feature's
   `feature.toml`, then its `.asm`'s contract block and `; WIDTH-RISK:` lines.
3. Write your `game.toml`/`state.toml` first and build — let the allocator
   answer feasibility before any ASM exists (`scroll_run`'s method).
4. docs/09 §4 (architecture map + checklist) when something is genuinely new.
