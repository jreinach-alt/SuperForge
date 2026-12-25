# Jam standing

Where this kit stands against the SNES DEV Game Jam 2026's technical
restrictions, rule by rule, with the in-tree evidence for each.

**This file states only what the tree can show.** Where the tree holds no
evidence for a rule, it says *not verified* rather than claiming compliance.

**What is recorded here.**
[`docs/93`](docs/93_pal_region_investigation.md) §1 records the jam
(submissions 2026-07-31 to 2026-10-31) and, in its 2026-08-23 addendum, all
**eight** technical restrictions quoted from the jam's own page
(<https://itch.io/jam/snes-dev-game-jam-2026>) — the four file-checkable
ones, the two machine-level ones (§9), and the two authorship ones the
original measurement pass had nothing to hold a measurement against. Read
the jam's page before submitting anyway; the page, not this file, is the
rule list. `docs/93` §12 item 6 also records that whether the jury tests
any of this, and how, was never established.

## The eight rules

| # | rule as recorded | standing | evidence |
|---|---|---|---|
| 1 | **LoROM** | **met** | `vendor/rom/header.inc:20` emits `$FFD5 = $30` (LoROM + FastROM) for every plain cart, and `docs/93` §1 read map mode `$30` back out of all 41 images built then. The linker configs a plain cart uses (`lorom_32k`, `lorom_64k`, `lorom_512k`) are all LoROM; the enhancement-chip boards have their own. |
| 2 | **≤ 512 KB** | **met, most of them at the cap** | 38 of the 43 games link to exactly 524,288 B, *at* the ceiling and not under it; five (`breaker`, `platformer`, `room`, `shmup`, `split_v_fight`) link to 65,536 B. Two chip rails, `alpenglow` and `nightwheel`, are 2 MB: over the cap, and not valid entries anyway (row 3). The ROM-size header byte is no longer hand-written: it is imported from the linker config that settles the size (`vendor/rom/lorom_512k.cfg:85`, `SF_LD_ROM_SIZE = $09`), and `tools/fix_checksum.py` **refuses to patch a header whose declared size is not the file's real length** on every build. Across the 88 images built on 2026-12-24, variants and probes included, 4 declare `$05` and are 32,768 B, 6 declare `$06` and are 65,536 B, 71 declare `$09` and are 524,288 B, 7 declare `$0B` and are 2 MB, and none lies (`docs/97` §2.1, §2.3). |
| 3 | **No special chips** | **met** | `docs/93` §1. Every game here is a plain cart except the seventeen enhancement-chip rails ([`docs/chips.md`](docs/chips.md)): `alpenglow`, `nightwheel`, `last_light`, `ironworks_tour`, `ironworks`, `warden`, and the `sffx_*`, `gsu_*`, `sa1_*` and `msu1_*` ones, which are **not valid jam entries**. A chip is opted into by composing its feature, so a game that composes none has none. |
| 4 | **No SRAM** — the wording is flat: "Game uses no SRAM" (`docs/93` §1 addendum, page read 2026-08-23) | **met by any submission that does not compose `save`** | Three library games — `platformer`, `room` and `rpg` — compose `engine/features/save` and are therefore **not valid jam entries as-is**; they are library demonstrations. An entry forked from one drops `save` from its `game.toml`, and the headers then truthfully declare cart type `$FFD6 = $00`, SRAM size `$FFD8 = $00` — both allocator-derived rather than hand-declared (`vendor/rom/header.inc:21-57`), so a header cannot claim SRAM the composition lacks. The other 40 games compose no `save` and already declare `$00`/`$00`. |
| 5 | **Game works on NTSC and PAL** | **met, and past the literal reading** | Two layers. *It runs on both:* the 37 games in the `docs/93` sweep boot, run and render under PAL with nothing crashing, hanging or corrupting, and no per-scanline table under-covering the taller frame. *It runs at the same speed on both:* **36 of the 43** compose `region` + `tick_scale` — every playable game, plus the five screen-effect rails — and **34 of those are measured** (`aurora` and `mill` are not), holding a real-time parity band of **0.994–1.027** against the **0.832** an uncompensated game reads ([`docs/98`](docs/98_region_fleet_landing.md) §1). The two rails added after that sweep were measured on 2026-08-28 at 0.99989 (`heathaze`) and 1.00127 (`lakeside`), inside the band rather than widening it. The mechanism and the header corrections it rides on are [`docs/97`](docs/97_region_r0_landing.md); the requirement it answers is [`docs/94`](docs/94_region_support_spec.md) §2. The seven that do not compose it are all determinism trials whose frame-indexed sweeps are the thing under test — each states its reason in its own `game.toml` (`docs/98` §1, §4). |
| 6 | **Works on real hardware** | **RUN ON A CART, 2026-09-19 — qualitative, one console, and NOT the whole tree** | **Somebody ran a cart.** The owner flashed the demos to an FxPak Pro and played them on their own SNES; all of them ran, and nothing crashed, hung or rendered wrong to the eye. That retires the flat "nothing here has ever run on hardware" this row carried for the project's whole life, and it is the single most load-bearing fact in this table, because every other row rests on Mesen2 agreeing with silicon and now something outside Mesen2 has agreed with it. **What it does NOT establish, stated so the row is not read past its evidence:** (a) it is an OWNER'S PLAY-TEST, not an instrumented measurement — it says the rails run and look right, not that any cycle count, parity figure or frame budget in these docs holds on silicon, and every number elsewhere is still Mesen2's; (b) the console was NTSC (owner-stated, and it was an FxPak Pro), so `docs/93` §12's PAL questions — what a PAL set actually shows, whether a real PAL SNES matches Mesen's 312-line model — are all still open, and a PAL run on that same flashcart is now the cheapest way to close them; (c) the images tested PREDATE the audio work, which reached `main` only on 2026-10-16 — the songs, the cues and the forked TAD driver have still never run on hardware, and the S-DSP is exactly where an emulator and a console are most likely to differ, so this row must NOT be read as covering them; (d) one console is one console, and the sample says nothing about revision spread. The design remains hardware-shaped by discipline — power-on RAM random under test, PPU writes blank-window only, DMA inside bank boundaries — and that discipline is now corroborated rather than merely argued. |
| 7 | **Done by yourself — no hacks, ripped music or graphics; free assets allowed** | **met for what the kit supplies; the rest is the entrant's** | Nothing in this tree is a hack or a rip: [`docs/92`](docs/92_provenance_audit.md) establishes what is not ours and how that was checked, and NOTICE plus the per-pack READMEs under `vendor/art/` carry each free asset's licence and author — exactly the "free assets" the rule allows, attribution ready to copy. What an entrant adds on top is theirs to keep clean. The rule does not say whether AI-assisted authorship counts as "done by yourself"; this kit is built for exactly that workflow, so ask the organisers rather than assume. |
| 8 | **Team projects allowed — state every member and their contribution** | **a submission-time obligation** | Nothing for the tree to prove; the crediting happens on the submission form. NOTICE and `docs/92` make the kit-side attribution copy-pasteable. |

## One thing a submission still has to decide

- **The destination byte.** `$FFD9` defaults to `$01` (North America) and is
  now overridable per game without editing a vendored file — `.ifndef
  SF_HDR_DEST` in `vendor/rom/header.inc:58`, exercised by
  `tests/test_rom_header.py`. Nothing in the tree overrides it. It declares a
  target market, not a runtime region: a cart composing `region` detects the
  console at boot and adapts, so `$01` stays truthful for a ROM meant for both
  machines. What reads the byte is a flashcart menu or a ROM-verification
  tool, neither of which is emulated here (`docs/97` §2.2).

## Re-checking any row

```bash
make bare-check                 # the landing gate: the whole gate block, from a clone of HEAD
python3 tools/rate_oracle.py --list          # the parity registry + every observable
python3 tools/rate_oracle.py scroller brawler --halves    # row 5's measurement, both regions
```
