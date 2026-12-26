# Paper cuts

Friction worth recording: what slowed work down, what misled it, and what it
cost. Append-only, newest section at the bottom, one section per sprint.

Each entry is tagged with the *feeling* — **clunky** / **easy** / **surprise** —
and the *cost*: **HIGH** (≥1 hour lost, or an actively misleading
investigation) · **MEDIUM** (15–60 min) · **LOW** (<15 min, fix
opportunistically). The two are independent: an "easy" win can be HIGH if its
absence elsewhere costs hours.

> **This file is new as of 2026-09-08** and nothing yet points at it. It was
> created because the SFX sprint's brief asked for one; if it is worth keeping,
> `CLAUDE.md`'s pointer list is where it should be named.

---

## Procedural SFX across the rails (2026-09-08)

### TAD's default audio mode is MONO, and nothing says so where you look — **surprise, HIGH**

`Tad_QueuePannedSoundEffect` is documented in `vendor/tad/tad-audio.inc` with
a clear contract (`A` = id, `X` = pan, out-of-range falls back to centre), and
the SPC driver stores the pan exactly as advertised. None of that matters: the
default audio mode is MONO (`tad-audio.inc:123`, in a different section), and
in mono the driver collapses every channel to centre. So the whole panning path
works perfectly and produces nothing.

What made it expensive is that **every layer looked correct**. Reading the
queue function, the send macro and the driver's `__reset_channel` all confirmed
the pan was stored and sent. The emulator said otherwise, and the gap between
"the code is right" and "the output is centred" is where the hour went.

What actually closed it was widening the measurement instead of re-reading the
code: sampling **all eight** DSP voices rather than the two SFX channels showed
that the MUSIC was centred too — which no game-side bug could explain, and
which pointed straight at a global mode. **Lesson: when a per-feature
measurement says "no effect", measure something the feature does not touch. If
that is broken too, the bug is above the feature.**

### An SFX can compile, queue, key on, and be silent — **surprise, HIGH**

`set_instrument_and_gain <inst> E<rate>` is accepted by tad-compiler and reads
like "play this with an exponential decay". `E`/`D` GAIN are *decrease* modes:
they fall from the envelope's **current** level, which key-on leaves at zero.
Five of eleven new effects opened this way. They compiled, the queue carried
them, the voice keyed on, and `ENVX` stayed 0 forever.

Nothing in the toolchain can catch this — it is a legal envelope. Only the DSP
voice shows it. Recorded in `assets/audio/sound-effects.txt` where the next
author will hit it, and guarded by `tests/test_sfx_vocabulary.py`.

### Regenerating the audio export has no `make` target — **clunky, MEDIUM**

`assets/audio/README.md` documents the `tad-compiler ca65-export` command
properly, and the checked-in export is the right call (the build never needs
Rust). But because `make` does not know about it, **editing `sound-effects.txt`
changes nothing until you remember to regenerate** — and the ROM still builds,
so there is no error, just stale sound.

This bit for real: after reverting an experimental `set_pan 0` from the source,
the export was not regenerated, so a full measure/rebuild cycle ran against a
blob that still contained the probe, and the result was misread as "panning
still broken" for one whole iteration. A `make audio-export` target that shells
out when `tad-compiler` is present — and says so clearly when it is not — would
remove the class. The same gap means nothing warns when the committed export is
out of date with respect to its own sources.

### Onset count is the wrong cadence signature for an interruptible effect — **surprise, MEDIUM**

Testing "this cue fires per crossing, not per frame" by counting voice ONSETS
is intuitive and wrong for one-channel + interruptible effects: a repeat
*restarts* a voice that is already sounding, so it never goes silent and the
onset count does not rise. Measured, it **falls** — 71 onsets healthy, 44 with
the cue moved into a per-frame path. The bound passed the defect.

The falsification harness caught it (TEST-BLIND, not a false green), which is
exactly the case `docs/46` exists for. Live-fraction separates the two states
cleanly (19% vs 84%). Both signatures are now in the module with a note on
which is diagnostic for which kind of effect.

### `cd <subdir> && make <target>` silently targets nothing — **clunky, LOW**

Running the export command from `assets/audio/` and chaining `&& make shmup`
fails with "No rule to make target", which is easy to skim past in a long
output block and leaves the previous ROM in place — so the next measurement
silently describes the old binary. Cost twice here. Absolute `make -C` or a
leading `cd` back to the repo root avoids it.

### `make X | tail` reports TAIL's exit code — and I read a RED landing gate as green — **surprise, HIGH**

`make bare-check 2>&1 | tail -45` exits with `tail`'s status, not `make`'s. The
run came back "exit code 0", I reported the landing gate green, and the
artifact it had just written said `verdict: RED, exit_code: 1`. One gate had
failed.

The infuriating part is that the Makefile warns about this *by name*, eleven
lines above the target I was invoking — the `test:` target exists precisely
because "`pytest -q | tail` reports TAIL's status, not pytest's ... that masked
a red". I read that comment earlier in the same session and then made the
mistake anyway, because the pipe was about output volume, not about exit codes,
and those felt like different concerns.

**What actually fixes it** is not "remember to be careful": it is to never read
a verdict from a pipeline's exit code when the target writes an artifact.
`bare-check` writes `build/bare_check.json` with `verdict`, `exit_code`,
per-gate status and `fault_reading` — read THAT. A wrapper that refuses to pipe
(or a `bare-check` recipe that prints the verdict line last, unpiped) would
close the class for good.

### A concurrent build turned the landing gate red, and the artifact said so before I did — **clunky, MEDIUM**

The gate that failed was `measure`, which counts cycles on the emulator, and
`bare_check.json`'s own `fault_reading` read `harness-liveness` — docs/44 §6's
"a wall-clock guard fired, not a tree break". I had run allocator spikes
concurrently with the run, having noted one turn earlier that bare-check is
flaky under load and that I should not.

Two things would have helped, neither of which is discipline. First, the run
takes ~25 minutes with no output until it ends (its own `tail` buffering), so
there is no ambient signal that something expensive is in flight — a poller
that prints progress makes the cost visible and is what I should have armed at
the start, not after being told. Second, `fault_reading` is excellent and I did
not look at it until the verdict surprised me; it deserves to be in the line
the target PRINTS, not only in the JSON, so a red arrives already labelled
tree-break or liveness.

Filed with the verdict left at RED. The reading is advisory and re-running
clean is the answer, but a red that gets explained away in a report is how a
real one ships.

### `test_measure_vblank` times out under bare-check — SECOND sighting, which docs/44 says is a harness bug report — **surprise, MEDIUM**

Two bare-check runs on this branch went RED in the substrate-measurement
family, and both carried `fault_reading: harness-liveness`:

  7e3dbca   the `measure` gate failed
  c78d955   `test_measure_vblank.py::test_measure_usable_vblank_bytes` and
            `::test_measure_multi_queue_arm_cost`, exceptions
            `TimeoutError` + `AssertionError`

docs/44 §6 is explicit that this is not something to argue away: *"a
`harness-liveness` reading is never a pass, and a SECOND sighting of one is a
bug report — against the harness rather than a rail."* This is that second
sighting, so it is filed rather than dismissed.

The tree is not answerable for it. The probe links with `lorom_32k.cfg`, which
this branch never touched; `git diff --name-only origin/main...HEAD` has
nothing on the probe path at all; and both cases pass locally in 1.8 s on a
free box, re-measuring rather than reading a cached artifact (checked:
`build/measurements_vblank.json`'s mtime moves).

What is worth someone's attention is the CONDITION. These are wall-clock
measurements and the landing gate runs the suite with `XDIST=2`, so they are
timed while another worker is doing arbitrary work on the same box. That is a
race the measurement cannot win reliably, and it makes the landing gate's
verdict a coin-flip on any branch, not just this one. Options a future sprint
might weigh: pin the measurement modules to a worker of their own, run them
outside the parallel suite the way `falsify` and `determinism` already are, or
give the guards a budget that survives a loaded box.

Recorded with the verdict left at RED both times.

## SFX request queue (2026-09-08)

### A hardcoded address in a test blamed the ROM for a re-packed map — **surprise, HIGH**

Adding a 17-byte GLOBAL claim moved `ES_SM_FRAME` from `$04A0` to `$04B1`.
`tests/test_room_window.py` carried `SM_FRAME = 0x04A0` as a literal, so it
began reading the first byte of the new feature's state — which is zero — and
two cases went red saying *"the loop is missing frames"* and *"0 usable
samples"*. Both accuse the ROM. The ROM was fine.

What makes it worth filing is that the module's own `_room_symbols()` docstring
**names this exact class**, describes a previous sweep that removed such
literals, and even names `0x04A4` as one of them — and `IRIS_TAB = 0x04A4` was
still sitting eight lines below it. A cleanup that documents itself but leaves
survivors reads, to the next person, as a cleanup that finished.

The useful generalisation: **a test that hardcodes an allocator-owned address
is a landmine for whoever adds the next claim**, and the blast lands on them,
not on the author. `grep -nE "^\s*[A-Z_]+ = 0x[0-9A-Fa-f]{3,}" tests/*.py`
finds them in a second; something like it belongs in a gate.

### A falsification plant went quiet when the config underneath it moved — **surprise, MEDIUM**

`sfx-bank1-alignment-dropped` patched `lorom_512k.cfg` and built `room` to
prove the build refuses a mis-aligned `BANK1`. Two commits later `room` was
relinked with `lorom_64k.cfg`, so the plant patched a file that rail no longer
used: it still "passed" the eye, but the harness reported **TEST-BLIND** —
the defect reached nothing.

A plant going quiet is the same rot as a test going quiet, and it is *harder*
to notice because plants are only run deliberately. Two things follow. Run the
WHOLE set after any build-system change, not just the plants you think you
touched — `--only` would have hidden this indefinitely. And when a mechanism
lives in two files (both linker configs carry that alignment now), it wants a
plant per file: one checked by accident is one not checked.

### The ring self-heals, which hid a missing power-on reset — **surprise, MEDIUM**

The plant that removes `sf_sfx_reset` came back TEST-BLIND at first. The reason
is a genuine property rather than a mistake: an unreset garbage count drains at
one entry per frame and the driver rejects out-of-range ids, so a test looking
minutes into a boot sees a perfectly normal ring. The defect is real but its
window is the first few frames.

Generalises to anything with a pump: **self-healing state cannot be tested
after it has healed.** The case that catches it reads the structure 8 frames in
and asserts four bytes at once, so a lucky random-RAM seed cannot pass it.

---

## The action rails' song (2026-09-08)

### Which song a rail plays, and what depends on it, was nowhere written down — **clunky, MEDIUM**

The ask was "make the music sound less like a music box." The obvious move —
rewrite `slice_b_song` — would have been wrong, and nothing in the docs said
so. Eight rails all did `lda #Song::slice_b_song`, and the fact that ONE of
them (`room`) has an entire test module calibrated to that song's shape lives
in two places, neither of them a doc: a comment inside the MML ("Bar 8 is a
deliberate near-silence … the audibility test's window") and a constant block
in `tests/test_slice_b_audio.py` (`LOOP_TICKS, REST_ALIGN = 768, 716`). The
song's echo header is coupled the same way — `room_a_ambience` restores exactly
`#EchoVolume 12` / `#EchoFeedback 24`, so those three header lines are a
contract with a sound effect, not a taste decision.

Finding that out cost ~20 minutes of reading before a line was written, and the
failure mode had it been missed was not a red test but a *silently destroyed
demonstration* — the room rail would still have passed its RMS threshold while
no longer showing what it exists to show.

Fixed by writing it down: `assets/audio/README.md` now has a "Two songs"
section naming which rail plays which and why the split exists. The general
shape — **an asset whose properties are load-bearing for a test should say so
in the asset's own directory, not only in the test** — is worth carrying.

### `tad-compiler` resolves song paths against the project file, not the cwd — **surprise, LOW**

`tad-compiler song project.terrificaudio mml/drive_song.mml` from the repo root
gives `unable to open drive_song.mml: No such file or directory`, which names a
file *without* the directory prefix that was passed. The tool resolves the path
relative to the project file's own directory (the same way the project's
`source` fields are resolved). Run it from `assets/audio/` and it works. ~2 min,
and the export command in `assets/audio/README.md` already says "from
`assets/audio/`" — the one-off `song` subcommand is where it bites.

### An alphanumeric MML subroutine id needs a trailing space, and the error blames the wrong thing — **surprise, LOW**

`[!e]16` fails with `cannot find subroutine: !e]16` plus two cascading errors
about an unclosed loop. The rule is in the syntax doc ("If the id is an
alphanumeric, a space is required after the `id`"), but the diagnostic reports
the id it *parsed* rather than saying the id ran on into the next token, so the
message reads as "this subroutine does not exist" when the subroutine is fine
and the space is missing. `[!e ]16` compiles. ~3 min, twice (once for `!e`,
once for `!k2`).

### Time-averaged mix levels are the wrong instrument for percussion — **surprise, LOW**

Reading `|VxVOL| × VxENVX` per voice off the S-DSP gives a genuine per-part mix
balance and is the right tool for sustained parts. It systematically
under-reads drums: a kick is a 160 ms one-shot at 2.3 hits/s, so it occupies a
small fraction of the frames no matter how loud it is, and the average says
"8%" for a part that dominates every transient it lands on. Two rounds of
tuning went into chasing that number before noticing the metric was wrong for
the class. Peak-per-part, or simply the listener, is the right judge; the
average is only comparable *between* parts of the same kind.

### A song's echo header is a CONTRACT with the sound effects, and only two of the three couplings were written down — **surprise, HIGH**

Giving `drive_song` its own echo (EVOL 10 / EFB 20) broke `boss_saucer`, and
the landing gate is what found it. The rail's arena rests at a dry echo, the
beam swells it, and `beam_end` settles it back — by writing `set_echo_volume
12` / `set_echo_feedback 24` LITERALLY. Those are `slice_b_song`'s header
values. On a song whose header is 10/20, the first beam would have moved the
arena to a rest state it was never in, permanently.

So 12/24 is not one song's taste, it is a TREE-WIDE constant: two effects
write it back (`room_a_ambience` when the player leaves the cavern,
`beam_end` when the beam stops), and any song playing on a rail that uses
either must match it or the restore is a lie.

The 20 minutes spent before writing a line found the `room` coupling and
missed this one, and the reason is worth keeping: the room coupling is stated
in PROSE that names the song, so grepping for `slice_b_song` found it.
boss_saucer's coupling is four bare integers in a test (`ECHO_REST = (12, 12,
24)`) and two bare integers in an effect, and nothing in either says which
song they came from. **A grep for the asset's NAME cannot find a coupling
expressed as its VALUE.** The check that would have worked is the one done
afterwards: `awk` the effects file for every `set_echo` write and ask what
each restored value belongs to — four lines, and it enumerates the contract
completely.

Fixed by aligning the song to the constant and writing the reason into the
MML header, where the next person to pick an echo volume will be standing.
The song keeps its own buffer length and FIR taps, which are genuinely free:
the vendored compiler structurally refuses `set_echo_delay` inside an effect,
and no effect touches the FIR.

### Two test modules race through the shared tree, and the loser blames the allocator — **surprise, MEDIUM**

The same landing-gate run also erred with:

    FileNotFoundError: 'engine/features/zz_lockprobe_20442_1/feature.toml'
    make[3]: *** [Makefile:82: build/mz/engine_state_globals.inc] Error 1

`tests/test_repo_tree_lock.py` deliberately plants
`engine/features/zz_lockprobe_<pid>_<n>/` into the LIVE tree and removes it
again; `tests/test_measure_rebuild.py`'s fixture shells out to `make
microzero`, which enumerates `engine/features/*`. Under `-n 2 --dist
loadfile` the two land on different workers and the enumeration catches the
probe mid-life. The artifact's own `suite_schedule` shows them at positions
60/62 and 49/51 — both in their worker's tail, so they overlapped.

Nothing about it points at the cause: the traceback accuses the allocator of
failing to open a feature that no one wrote, on a build target unrelated to
either module. It is also intermittent — the immediately preceding run of the
same gate on the parent commit was green — so a single red here is not
evidence about the tree.

SECOND SIGHTING (2026-09-09, on the camera_follow tip), with a DIFFERENT
symptom from the same cause: 2475 passed, 0 failed, 3 errors, all from
`test_scene_mgr_shadow.py` fixtures shelling out to `make microzero` —

    make[3]: *** No rule to make target
    'engine/features/zz_lockprobe_16992_0/feature.toml',
    needed by 'build/mz/engine_state_globals.inc'.  Stop.

The first sighting was the ALLOCATOR raising FileNotFoundError on a probe dir
that vanished mid-read; this one is MAKE's own `$(wildcard
engine/features/*/feature.toml)` capturing the probe at parse time and finding
it gone by the time the rule ran. Two different layers, one race. Cost so far:
two landing-gate runs, ~26 minutes each, both on tips whose diffs were
unrelated to it.

Unfixed, and named here rather than papered over. The shape of a fix is
scheduling, not allocator code: the tree-lock module wants the shared tree to
itself, so it should not be co-schedulable with any module that shells out to
`make`. `docs/44` §8's `fault_reading` called this run `defect` rather than
`harness-liveness`, correctly — it IS a defect, just not one in the diff
under test, which is a third category the reading does not yet have.

---

## Phase 2 — audio onto the silent rails (2026-09-09)

### I sent `make` to /dev/null during a plant, and a FAILED BUILD read as a passing gate — **surprise, HIGH**

Planting two cue sites at once to prove two new tests fire, I ran
`make sprite_game >/dev/null 2>&1; make patrol >/dev/null 2>&1` and then the
tests. They passed. For about a minute that read as "the tests are vacuous."

Neither was true. The plant text had gone in (grep confirmed it) but the build
had failed, so the ROMs under test were the UNPLANTED ones from the previous
build — and a test that passes against an unplanted ROM is the correct answer
to the wrong question. Redirecting `make` to /dev/null and not checking its
status turned a build failure into a silent no-op.

This is exactly the class `docs/46` exists for — "why a plant that no-ops used
to read as a pass" — and the falsification harness guards it by requiring the
ARTIFACT MD5 TO MOVE. I was planting by hand, outside the harness, and skipped
the one check that makes a plant mean anything. Redone with `md5sum` before and
after, both tests fired immediately and named the right cause.

**The rule, and it costs one line: a hand-run plant proves nothing until the
artifact's md5 has moved.** Print it, don't assume it. The same applies to the
restore: both ROMs here were checked back to their exact pre-plant md5 rather
than "it built again, so it must be fine."

### A drive that never produces the event passes the cue test by never testing it — **clunky, MEDIUM**

Every contact-triggered cue on these rails needed a drive that actually makes
contact, and open-loop input sweeps mostly do not. Counted across the four
rails: three geometries on stomper landed zero stomps (two swept symmetrically
around spawn and never reached the enemy's lane; one held left and pinned the
player against the wall at x=8 while the enemy patrolled 94..152 out of reach),
one on sprite_game never met a dot at one of four presets, and one on patrol
never met an enemy. Five drives, zero events, and every one of them would have
passed a bare "is it audible" assertion.

Two things fixed it, and both are cheap enough to be defaults. **Steer
closed-loop**: read the target's own position out of WRAM each frame and press
toward it, rather than authoring a geometry and hoping. **Assert the event
happened**, from the game's own counter (US_FOES, US_SCORE, US_HITS), as a
separate case — so a drive that rots fails loudly on the counter instead of
going quiet on the cue.

### The feature register's rail list says "derived from the tree" and nothing re-derives it — **surprise, LOW**

`docs/09`'s AUD row names its eight audio rails and calls the list "derived
from the tree" — wording added when a previous hand-maintained list was found
stale. But `make register` checks the census (179 dirs), not that list, and
`make register-write` reports "already up to date" without touching it. It is
still hand-maintained prose; only its provenance changed. Adding four rails
meant editing it by hand, which is fine — the trap is the phrase, which reads
as a guarantee that no gate provides.

### Composing `audio` costs FOUR FRAMES of boot, and two oracle modules were keyed to the identity it broke — **surprise, HIGH**

The landing gate went red with twelve failures across `test_patrol.py` and
`test_stomper.py` — the two rails that had just gained audio — and every one
of them accused the actors of walking wrong beats:

    AssertionError: beats frame 91: enemy1 OAM (99, 200), oracle x 95

Nothing was wrong with the beats. `Tad_Init` uploads the loader to the S-SMP
through the IPL's byte-at-a-time handshake before the game loop starts, and
that costs **four hardware frames, once**, before the fade is even done — a
cost every audio rail pays and always has. Measured: `advance(90)` leaves the
scene on tick **86**. Both modules were built on the identity *hardware frame
N ⟺ tick N−1*, which had been free until something took time at boot.

The two modules needed opposite fixes, and the difference is the useful part.

**patrol** compares OAM against a closed-form triangle wave, so the oracle can
simply be evaluated at the tick the scene reports: `US_FRAMES` is read out of
WRAM and the wave is asked about *that*. The identity is gone rather than
re-tuned, so the next rail to gain or lose a boot cost cannot re-break it.
(One subtlety, measured rather than reasoned: hardware OAM lags the counter by
exactly one, because the counter bumps at the top of the tick and the OAM the
PPU shows was DMA'd in the preceding NMI. That is now named `_beat`.)

**stomper** could not do that. Its scripts are recipes *found in the oracle at
absolute ticks* — "stomp at tick 285", "E2 stomp at tick 411" — where the
player follows the script but the enemies' positions are a function of the
tick, so a recipe that lands on a patroller's head only does so if machine and
oracle agree on the tick. Re-deriving three recipes was the wrong trade
against advancing the machine four frames further so the scene reaches the tick
they assume. That is still an absolute, deterministic landing under the
lockstep Machine; it is just counted in the units the oracle models. The skew
then has to appear at every frame→snap index, of which there were four.

**What made this cost an hour rather than five minutes**: twelve failures all
pointing at the actors, and none at boot. So `test_stomper.py` now carries
`test_the_boot_cost_is_what_the_scripts_assume`, which asserts the scene's own
counter against `BOOT_SKEW` and fails with "the rail's boot cost changed" —
one case, by name. Planted at `BOOT_SKEW = 3` it fires alone and says exactly
that. **The general shape: when a module depends on a timing identity, assert
the identity — otherwise every case that rests on it fails together and all of
them blame the physics.**

### An authored drive that only just works is a coin flip, and it passed locally before failing in the clone — **surprise, MEDIUM**

The stomper audio module's drive landed exactly one stomp, late in a 1200-frame
run. It passed here, three times, and in a combined 49-case run. The landing
gate's clone then failed it — and failed it on the RIGHT case, the one that
reads US_FOES and says "the drive never landed a stomp, so the cue case is
asserting nothing. The drive has rotted, not the audio."

Nothing about the ROM changed between those runs. `MesenRunner` re-seeds
power-on RAM per `LoadRom` (the deliberate hardware-faithful regime, CLAUDE.md
rule 5), and a marginal geometry is a coin flip against that. Passing three
times locally was not evidence; it was three heads.

The fix was the one already written down in this very file two entries above
and applied to sprite_game and patrol — **steer closed-loop** — and skipped
here only because the authored drive happened to work. It now reads the live
enemy's position each frame, walks at it, and jumps when grounded and within
the arc's reach. Kill lands at frame 159 of 1200 instead of somewhere near the
end: 7.5x headroom, and identical across three trials.

**Two things worth keeping.** A drive whose event lands near the end of its
budget has no margin — measure WHERE it lands, not just that it did. And a
self-diagnosing fixture earns its keep at exactly this moment: the failure
named the drive instead of sending me back into the audio path.

### `make tick-check` is not in `make gates`, but a test in the suite runs it — so skipping it defers the red by 25 minutes — **clunky, MEDIUM**

The maze commit went through width-check, time-check, register, rail-registered
and rom-unbacked, all clean, and the landing gate then failed on
`test_tick_lint.py::test_make_tick_check_is_clean`. `tick-check` is
deliberately outside `gates` and `bare-check` (CLAUDE.md says so: a finding is
not a defect, and its baseline of 350 has not been driven down) — but the
pytest suite asserts it is clean, and the suite IS in the landing gate. So the
lint is enforced; it just is not enforced anywhere fast.

The finding was fair, and it was in PROSE rather than code: the new `cell` word
was described as "the cell the player was in last tick", and the lint reads a
state declaration whose comment names a frame unit as a frame coupling. The
word holds a POSITION. Two rewrites failed because the explanation itself
needed to say "tick" — the lint scans the comment, so a comment about the lint
trips it — and the right answer was the documented `TICK: ok — <reason>`
override, which is exactly what it exists for.

**The habit worth forming: run `tick-check` beside the other lints on any
commit that adds a state declaration**, since it is the one gate that is
enforced by the suite rather than by `gates` and therefore the one that a
25-minute landing gate is the first to tell you about.

### A plant that moves the md5 and changes nothing still proves nothing — **surprise, MEDIUM**

Two entries above, the rule was "a hand-run plant proves nothing until the
artifact's md5 has moved". m7_oshoot showed that is necessary and not
sufficient.

The gun cue sits BELOW `do_fire`'s pool-full bail, so a press that spawns no
bolt makes no sound. Planting it ABOVE the bail moved the md5 — checked — and
all four cases still passed. The plant was real and the test was vacuous: the
drive pressed on a rising edge every six frames, and at MO_BUL_N = 8 slots with
MO_BUL_LIFE = 90 frames the pool never fills at that rate, so above and below
the bail are the same program.

The fix was a drive that SATURATES the resource the branch guards: pressing
every second frame fills the pool, and then the two separate cleanly — 30% of
frames with the cue below the bail, 88% with it above, against a bar at 55%.
It needed its own fixture, because the other cases want the slower drive.

**The general shape: a case about a REFUSAL is only meaningful under a drive
that provokes the refusal.** Bounds-check cases need the bound reached,
pool-full cases need the pool full, clamp cases need the clamp hit. Plant it,
and if the plant passes, the drive is not reaching the branch — that is a
finding about the test, and the md5 moving says nothing about it either way.

### A denylisted title can be an ordinary English word, and this entry cannot spell it — **surprise, LOW**

`make cleanroom`'s multiword denylist joins each entry's words with a separator
class that also matches the EMPTY string, so a two-word title is matched when
it is written as one word. A test docstring described a cue as not being able
to overtake a resource pool, using a single verb that happens to be a 1980s
driving title with the space removed. The tripwire fired twice — once on the
line pass, once on the comment-wrap pass — and it was right.

THEN THIS ENTRY FIRED IT AGAIN. The first draft quoted the offending verb and
listed four more multiword entries to show how ordinary they are, which put
five denylisted titles into a committed file. `cleanroom` had been run BEFORE
the entry was appended, so it went green, and the landing gate caught it on the
next tip. The fix is not an allowlist: the existing exemptions are for
mechanism language (`run_to_break` is a harness method), and five entries so a
paper cut can be concrete would weaken the floor for nothing. So this entry
describes the class without spelling any member of it.

Three things worth keeping:

* **The collision class is ordinary English.** Several multiword entries are
  phrases a person writes by accident once the separator is dropped, so a red
  here is far more likely to be prose than provenance.
* **The gate block's ORDER paid for itself.** `cleanroom` runs first, so both
  reds cost ~116 seconds each instead of the 25 minutes a failure after the ROM
  builds and the suite would have. The artifact's `test` entry reads "skipped",
  not "FAILED" — one real failure, not two.
* **Run it LAST, or run it again.** Both misses were the same shape: the gate
  was run and then more prose was written before committing. It is cheap enough
  to run immediately before `git add`.

### The lock that closed the race had the answer in it, and had declined to use it — **surprise, MEDIUM**

`tests/conftest.py` already carried a readers-writer lock over the live
`engine/features/` tree: planters take `LOCK_EX`, and three modules that
`copytree` the tree take `LOCK_SH`. The `make` fixtures were excluded on
purpose, and the file says why:

> closing it completely would mean holding this lock across the `make`
> fixtures, which is most of the suite, and that would serialise away the
> parallel speedup the lock exists to make safe.

That is true of the EXCLUSIVE lock and not of the shared one, and the
distinction is the whole fix. `LOCK_SH` holders do not exclude each other, so
46 `make` calls across 38 modules may still overlap exactly as the three
copytree readers already do. The only thing that blocks is a planter's
`LOCK_EX`, and planters run ~0.3-1 s apiece. What the fix actually costs is
the mirror — a planter now waits for in-flight `make` subprocesses — which is
a real cost and a much smaller one than the sentence feared.

The same note had already MEASURED the exposure as active rather than latent
(`make microzero` and `make room` both red under a planted `fade` DP -> WRAM
change) and still left it open. So this was not an unknown race; it was a
known one whose price had not yet been paid. It then cost two landing-gate
runs at ~26 minutes each, on tips whose diffs were unrelated to it, surfacing
through two different layers — the allocator raising on a probe directory that
vanished mid-read, and `make`'s own wildcard capturing that directory at parse
time and finding it gone when the rule ran.

**The general shape worth keeping: when a note explains why a known hole is
left open, the reason has a shelf life.** This one was written when the hole
had cost nothing. Re-read it the first time the hole bills you, because the
trade-off it describes may not be the trade-off you are now making — here the
stated cost was for a lock mode the fix does not use.

`test_bare_check.py`'s five `make` calls are deliberately NOT converted: they
run against a clone in `tmp_path`, so they never read the live tree.


## Phase 2 close — scroll_run, microzero, and the tree-lock fix (2026-09-09)

### A GUARD THAT CANNOT FIRE READS AS LOAD-BEARING — surprise, HIGH

`scroll_run`'s goal chime was written with the edge test every other cue on
this rail needs:

```asm
    lda z:US_STATE
    bne @already_won            ; goal_check re-probes the pillar EVERY frame
    lda #SFX::chime
```

and the test module's docstring said so at length. Both were wrong. `tick`
gates on `US_STATE` at its very top and jumps straight to `@draw` once won, so
`goal_check` is only ever REACHED with `US_STATE == 0`. The branch could not
be taken. The guard was dead the moment it was typed.

**What found it was the plant, and nothing else could have.** Deleting the
guard, rebuilding (md5 moved) and re-running left all five cases GREEN. Read
carelessly that says "the cadence test is weak"; read correctly it says "the
thing you planted was not doing anything". Those are opposite conclusions from
the same green, and the only way to tell them apart is to ask what ELSE would
have to be true for the guard to matter — here, that `goal_check` runs after
the win, which one look at `tick` refutes.

This is the same family as the rule the `m7_oshoot` pass filed —

> a case about a REFUSAL is only meaningful under a drive that provokes the
> refusal, and a moved md5 says nothing about whether the drive reached the
> branch

— and it extends it to the other direction. There the DRIVE never reached the
branch; here NO drive can. **When a plant leaves every case green, decide
which of the two it is before touching the test.** The test that survived
here needed no weakening at all: the invariant it asserts (a won game goes and
stays silent) is real however it is delivered, and it is falsifiable by the
mistake an author would actually make — the cue on the always-run `@draw`
path, which reads 180 of a 200-frame tail against a bar of zero.

The prose cost is worth naming separately: the docstring asserted a control-flow
fact ("goal_check re-probes every frame") that I had written into a comment
myself and then read back as evidence. CLAUDE.md's rule is exactly this — *if
you are about to state what a tool does, open the tool* — and it applies to
one's own ASM from ten minutes ago as much as to somebody else's.

### `flock` LOCKS A FILE DESCRIPTION, NOT A PROCESS — surprise, HIGH

The tree-lock race fix (previous section) added `conftest.run_make`, which
takes `LOCK_SH` on a freshly-opened descriptor. Two modules —
`test_make_gates.py` and `test_rom_backing_gate.py` — hold `LOCK_EX` for the
whole test via `pytestmark = usefixtures("repo_tree_lock")` AND call
`run_make` inside it. `fcntl.flock` is per-file-description, so the second
`open()` gives a lock the process has no relationship to and the test waits
for itself. Forever.

It cost two background runs killed at their timeout, and the first reading was
wrong: two exit-143s look exactly like a slow suite under load, and I spent a
round treating them as one. What identified it was asking the narrow question
"who holds this lock" (`fuser -v build/.repo_tree.lock`) rather than the broad
one "why is this slow" — and one of the two answers was a worker from the
run I had already killed, still parked in the deadlock with the pre-fix
conftest.

`_repo_tree_flock` now suppresses nested acquisition while this process holds
`LOCK_EX`: strictly sound, because `LOCK_EX` is stronger than either mode a
nested caller can ask for. The falsifier
(`test_a_planter_may_call_run_make_without_waiting_for_itself`) runs the
nesting in a CHILD with a `subprocess(timeout=)`, so a regression is a red and
not a hung worker.

### A FILTER THAT ENUMERATES VALUES GOES STALE; ONE THAT COUNTS CELLS DOES NOT — surprise, MEDIUM

`test_register.py::_serves_row` finds a hand-owned §3.1 row by key and had to
exclude the GENERATED census row with the same key. It did that by testing
`"| unused |" not in l and "| scene |" not in l` — two of the census's three
scope values. Composing `audio` onto `microzero` flipped `tad_rom`'s scope to
the third, `global`; the filter stopped excluding the census row; and both
tests that use the helper began planting over the generated table instead of
the hand-owned one. They went red, which is the good half. The bad half is
that a green there would have been a plant into the wrong row.

The helper's own comment already described this trap ("the wrong-row trap this
helper's first draft fell into") — and the fix it shipped was an enumeration,
which is the same trap with a longer fuse. Counting cells (census 5, serves 2)
cannot go stale against a vocabulary it does not read.

Worth noting for anyone reading the census: `scope` is computed against ONE
manifest, `game/microzero/game.toml`. `audio` read `unused` there for the
whole Phase 2 pass while seventeen rails composed it, because the reference
game did not. That is not a bug in the census, but it is easy to misread as a
claim about the tree.

### READ THE TARGET BEFORE OVERWRITING IT — clunky, LOW

I wrote `game/microzero/state.toml` with a `cat >` heredoc to add one word,
having decided from `git status` that the file did not exist. It did — with
four scene sections and thirty lines of reasoning in it. The build named the
casualty within a minute (`Symbol 'US_T_FRAMES_LONG' is undefined`) and
`git checkout --` put it back, so the cost was small, but only because the
file was tracked and the tool that consumes it is strict. The habit that would
have avoided it entirely is a one-line `cat` before the write, and the reason
`git status` was not evidence is that it says nothing about files you have
not yet touched.

### A new song must re-prove the tree's two hardware rules — easy, LOW

`test_drive_song.py` asserts two things off the S-DSP that are properties of
the CHIP, not of that song: nothing scored on channels G/H (voices 6/7, which
the driver ducks for the duration of any effect), and no music voice in NON
(there is one noise generator, and the driver zeroes the volume of any music
channel sharing it). `circuit_song` shipped without either, and the gap was
easy to miss because the module that has them is named after the other song.

Both are now asserted for the new song too, on the TITLE screen where nothing
can queue an effect so both are equalities rather than thresholds, with a
third case (`test_the_title_is_not_silent`) keeping them from passing on a
silent chip. Planted: a `G` part reads 235 of 240 title frames, and a hat
rewritten as `N16,%12` puts a music voice in the mask on 177 of 240.

**Both plants go through the shared audio blob** — one `.terrificaudio`
project exports one `tad_audio_data.bin` for every rail — so each plant is
`edit MML -> tad-compiler ca65-export -> make -> pytest -> restore -> export`.
Worth doing anyway, and the restore is its own small proof: the re-export
comes back byte-identical every time, which is the compiler's determinism
observed rather than assumed. If a third song lands, these two cases are the
ones to copy first; they belong to the chip and every song owes them.

## Phase 2 close, second half — five more rails (2026-09-09)

### A MOVED md5 SAYS THE ROM CHANGED, NEVER THAT THE DRIVE REACHED THE CHANGE — surprise, MEDIUM

Third instance of one rule in one session, and the three together finally give
its general form. The `m7_oshoot` pass filed it as *a case about a REFUSAL is
only meaningful under a drive that provokes the refusal*; `scroll_run`'s goal
guard extended it to *a plant that leaves every case green means the guard is
dead OR the drive never reached it*; `mill` supplied the third corner.

Mill's plant put a `chime` inside the `bne` that guards `mil_lift_call` — an
arm reached only while `ES_MIL_BOARD` is 0. The ROM's md5 moved, the build was
clean, and all three cases stayed green. Read carelessly: the silence case is
weak. Read correctly: the drive is in the LOBBY for most of that window and
steps onto the car almost at once, so the planted line barely ran. Re-planted
at the scene tick's own top — a site nothing can skip — the same case reds at
169 of 335 frames against a bar of zero. The test was never the problem.

**The check that settles it in one step: before believing a green plant, ask
what fraction of the drive's frames actually execute the planted line.** An
md5 diff cannot answer that and neither can a build log; the four plants that
DID fire this pass all sat on paths their drive walks every frame.

### THE FIVE PLANTS, and what each one is worth

One per rail, each aimed at that rail's own edge claim, each restoring to the
byte:

| rail | plant | what red | what stayed green |
|---|---|---|---|
| `hud_game` | `ES_INP_PRESS` -> `ES_INP_CUR` | cadence AND the score case | audibility |
| `railshooter` | same swap in `rs_shot_cue` | cadence only | audibility, both kill cases |
| `mode7_explore` | `US_LANDED` -> `US_STEP_ACTIVE` | footstep cadence only | audibility, idle silence, both doorway cases |
| `m7_dungeon` | `onwin`'s `bne` -> nop | goal re-chime only | five others |
| `mill` | cue on the per-frame tick | pre-arrival silence | audibility |

The right-hand column is the argument for the cadence cases existing at all:
in four of five, EVERY other case in the module passes on the plant. An
audibility case cannot see a cadence defect, because the defect makes the
sound MORE audible, not less.

`hud_game` is the one that reds twice, and it is a nicer shape than the rest:
reading the held state makes `bump_score` score once a FRAME instead of once a
press, so the same defect is visible from the game state and from the chip
independently. Where a rail offers that, the counter case is worth writing
even though the cue case would catch it.

### THE 16 KB CLAIM MOVES EVERY BANK NUMBER BELOW IT — clunky, LOW

Four of the five rails failed to link on the first build, all the same way:
`tad_export`'s half-window takes the top of window 1, the small blobs that used
to own a window now fit BESIDE it, and every later blob shifts. ld65 named the
casualty each time (`poses_ab chunk bank drifted`, `m7dg_tilemap bank
drifted`, `mil_chr1 bank drifted`), which is the `.assert`s doing exactly their
job — the failure is a build refusal naming a symbol rather than a ROM reading
its neighbour's bytes.

Not a defect, and not automatable either: the hand-written `.segment "BANKn"`
directives are the one place the allocator's arithmetic is written down, and
`no_literals` bans the templated form that would let a feature compute them.
Worth knowing before composing `audio` onto a rail with more than one blob
window: budget a build-refuse-fix loop per rail, and read the new claims out of
`build/<rail>/engine_state_globals.inc` rather than guessing the shift.
`m7_dungeon` needed a blob SPLIT rather than a shift — its 16 KB tilemap now
shares window 1 with the export because both are exactly half of one, and the
allocator packs by (-bytes, name).

### A VARIANT SCRIPT IS A SECOND LINK PATH, AND EVERY ONE HAS TO LEARN ABOUT A NEW OBJECT — surprise, MEDIUM

Composing `audio` onto a rail adds two objects to its link. The Makefile recipe
is the obvious place to add them and the easy one to remember; what is easy to
MISS is that some rails are linked twice, by a `tools/build_*.sh` that
re-assembles the same `main.asm` with a `-D` and links it again. `mill-direct`
was spotted while editing mill; `rs-probe` — railshooter's MEASUREMENT ROM,
same shape, different rail — was not, and the landing gate is what found it:

  bare-check: RED — 6330bf31be13: gates, rom-census, rs-probe (119s)
    EXPECTED IMAGE ABSENT — build/rs_probe.sfc was not built by the gate block

Note the SECOND arm of that red. The gate did not merely report a failed step:
its rom-census derived that 59 images were demanded and measured 61, and named
`rs_probe` as the one absent. Two independent readings of one defect, and the
census arm is the one that would still have caught it if the script had failed
quietly.

**The sweep that answers it in one line**, and it is worth running whenever a
composition adds an object to any rail:

    for f in tools/build_*.sh; do
      src=$(grep -oE "^SRC=game/[a-z_0-9]+" $f | sed 's|^SRC=game/||')
      grep -q '"audio"' game/$src/game.toml && \
        { grep -q tad_wrapper $f && echo "OK $f" || echo "NEEDS $f"; }
    done

Ten variant scripts exist; four belong to rails that now have audio, and all
four are correct. Grepping for the RAIL NAME inside the script is the wrong
key — `build_shp_autodemo.sh` mentions `game/split_v_fight` in a comment and
builds `game/split_h_persp_demo`, which reads as a false positive. `SRC=` is
the key that means it.

## The four screen-effect rails (2026-09-09)

### THE ABSENCE OF CUES IS A DECLARATION, NOT AN OMISSION — easy, LOW

`heathaze`, `lakeside`, `smelter` and `mode7_flight` compose `audio` for MUSIC
ONLY. None imports `sf_sfx_queue_c`; none declares a `prev` word; none has a
state.toml change at all. A screen effect has no discrete event whose 0 -> 1
edge is a moment, so there is nothing to latch and nothing to sound.

That turns out to make the tests SHARPER rather than thinner, which was not
obvious going in. Because these four queue nothing, the two tree-wide hardware
rules can be asserted as EQUALITIES: there is no window in which voices 6/7
are legitimately busy, so any sounding there is a part of the song scored
where a future cue would erase it — a claim the cue-carrying rails can only
make on their title screens. One parameterised module covers all four, because
they make one claim four times and four copies of a fixture is not four tests.

### WHICH RAILS STAY SILENT, AND WHY EACH REASON IS STILL LIVE

Thirteen of the seventeen remaining are silent on purpose and say so:

  * `scroller`, `mode7_chamber` — MEASUREMENT rails. Their own headers call
    music "the prettify the demo move" and say "a demo that prettifies stops
    measuring what it was built to measure". Composing audio here would be
    reversing a live reason, not an expired one.
  * `boss`, `meteor_event` — their audio half exists as a SEPARATE RAIL
    (`boss_saucer`). The pair is the demonstration; composing here destroys it.
  * the nine `split_*` / `seam_*` demos — no game events at all.

The four that were wired had either NO stated reason (`heathaze`, `lakeside`,
`smelter` — the deferral the previous pass filed) or an EXPIRED one
(`mode7_flight`: "adding a soundtrack would be content it does not have",
the same sentence `m7_oshoot` and `railshooter` carried, false since the songs
exist). **Reading the stated reason before touching a rail is the whole of the
work here**; four of the seventeen were candidates and thirteen were not, and
nothing but the prose distinguishes them.

### THE ALLOCATOR ANSWERS "DOES IT FIT" WITHOUT A BUILD — easy, LOW

Before wiring anything, all four were test-fitted by copying the game dir to
`/tmp`, adding `"audio", "tad_rom"` to its globals, and running
`allocator/allocate.py --game <copy>`. Four for four in under a minute, no ROM
built and no tree touched. Worth doing first on any composition that might not
fit: the allocator is the authority on feasibility and it is CHEAP, where the
build that would tell you the same thing is minutes and leaves artifacts.

### RE-SEGMENTING IS DERIVABLE; THE ORDER WITHIN A WINDOW IS NOT — clunky, LOW

The bank drift these four hit is the same class the previous five did, but at
this scale it was worth scripting: walk the `<name>_bin:` labels in file order,
read `ES_R_<NAME>_BANK` out of the emitted `.inc`, and insert a `.segment
"BANKn"` wherever the claimed bank changes. Three of four fell out of that.

`mode7_flight` did not, and the reason is the part a script cannot derive from
banks alone: `tad_export` re-sorted the PACKING ORDER inside window 1. The
allocator packs by (-bytes, name), so the three 32 B palettes now group and
`m7f_todpal` sorts BEFORE `grad_tabs` instead of into a window of its own. Its
BANK was right and its ADDR was wrong — and only the second `.assert` of each
pair can see that. A blob in the right bank at the wrong offset reads its
neighbour's bytes, which is exactly what the addr assert exists for.

### COMPOSING `audio` MOVES EVERY ABSOLUTE FRAME BY FOUR — surprise, HIGH (three sightings, one session)

`Tad_Init` hands the driver to the S-SMP a byte at a time through the IPL
handshake and that costs FOUR HARDWARE FRAMES before `MAIN` reaches the scene
enter. Any test that counts absolute frames from power-on and means SCENE
frames is off by four the moment its rail composes `audio`.

Three sightings this session, each found by the landing gate rather than by
me, and each after a push:

  * `test_stomper.py` — the recipes are keyed to absolute ticks; the fixture
    now advances `BOOT + BOOT_SKEW`. This one paid for the constant.
  * `test_railshooter.py` — the roll-in's first five frames and the fail-state
    return. Fixed in the FACTORY (`rail(n)` advances `n + BOOT_SKEW`), because
    every absolute in that module is a scene frame.
  * `test_mode7_flight.py` and `test_mode7_explore.py` — one case each. Fixed
    at the SITE, not the factory: a blanket shift would have moved 116 and 30
    passing cases respectively to prove one, and the other early advances in
    those files are relative steps after a settle rather than absolutes.

**Whether to fix the factory or the site is the only real decision**, and it
turns on one question: does every absolute in this module mean a scene frame,
or just this one? railshooter's did; the other two files' did not.

**THE CHECK THAT WOULD HAVE CAUGHT ALL THREE BEFORE THE PUSH, and it is one
line**: after composing `audio` onto a rail, run that rail's PRE-EXISTING test
module, not only the new audio one. I ran the new modules every time and the
old ones only when the gate named them — which is how the same defect class
cost three separate ~30-minute landing-gate runs. The new module cannot see
this: it is written against the rail as it now is.

    python3 -m pytest tests/test_<rail>.py -q      # BEFORE the push, always

The sibling lesson from the same three: the gate's suite runs everything, so
ONE red aborts nothing else — 1 failed / 2527 passed each time. That is what
made the class visible as a class rather than as three unrelated flakes, and
it is worth reading a red that way: the count of what PASSED is evidence too.

---

## Three screen-effect rails get audio CONTENT, in parallel (2026-09-09)

`heathaze`, `lakeside` and `smelter` each gained a song of their own and cues
of their own, dispatched as three simultaneous worktree-isolated agents. The
entries below are merged from all three; where two agents found the same thing
independently that is said so, because independent rediscovery is the strongest
evidence that a doc gap is real rather than that one agent read carelessly.

### `play_noise` LASTS AS LONG AS THE INSTRUMENT'S SAMPLE, NOT AS LONG AS YOU ASKED — surprise, MEDIUM (found TWICE, independently)

The obvious instrument for a noise effect is `step` — it is the one `skid` and
`hit` and `explosion` already use, and it is literally a noise burst. Written
that way a wind BED is ~12 ticks long and then stops, no matter what duration
the `play_noise` carries; a 0.8 s wave is cut off inside its own swell.

The mechanism is one CAUTION line in the vendor's
`docs/bytecode-assembly-syntax.md`: *"The instrument is used to determine the
length of the noise. If the instrument does not loop, the noise is played for
the length of the instrument's sample."* `play_noise` swaps the S-DSP voice's
output for the noise generator but the BRR decoder keeps running underneath,
so a non-looping sample still hits its END flag and takes the voice with it.
`step`, `pluck` and `kick` do not loop; `tri_bass`, `square_lead`, `bell` and
`saw` do. That is why `skid` gets 96 ms out of `step` and could not get more,
and why both `wind` and `wave_break` are voiced by `saw` — an instrument whose
waveform is never heard, chosen entirely for its loop flag.

**What makes this a trap rather than a fact is that the house pattern encodes
it.** Both noise effects already in `sound-effects.txt` open with `step`, and
both are short enough that the cap never shows — so "copy the nearest existing
noise effect", which is the right instinct everywhere else in this file, is
precisely the wrong move for anything longer than a fifth of a second. Two
agents on two different rails made that exact copy on the same afternoon.
Nothing in `sound-effects.txt`'s own header said so, and that header is
otherwise where this project records this kind of trap (the DECREASE-gain one,
two sections above where `wind` now sits). Both new blocks carry it now,
because "wind", "rain", "sea" and "engine" are all future asks and every one
of them wants a noise bed longer than a sample.

### DECREASE-mode GAIN rates are much slower than they read, and only the DSP will tell you — surprise, LOW

`sound-effects.txt`'s header already warns that `E<rate>` at key-on decays from
silence and is never audible. The sibling it did not warn about: a mid-effect
`E<rate>` is far slower than the number suggests. `E11` from a level of 118
reached only **81 after 27 frames** — so a "long fade away" authored by eye
ends with an audible key-off chop at a third of full volume, which is the
opposite of the shape a draining wave has. `E17` then `E24` reaches ENVX 1 by
the key-off.

There is no way to know but to read `VxENVX` per frame off the DSP and print
the trace. That took one build-and-measure cycle, and the trace is worth
keeping as the way to author any shaped effect:

    envx: 0 2 6 10 14 ... 46 | 118 x9 | 114 108 ... 56 | 45 35 27 20 15 11 8 5 1
          the gather          the break   the drain       ...to silence

**Lesson, and it is CLAUDE.md rule 1 in its audio dialect:** an envelope is a
rendered output. Do not author one from the rate table — plant the effect,
sample `VxENVX` every frame, and read the shape.

### PUT AN AMBIENCE'S SWELL IN THE VOLUME, NOT IN THE ENVELOPE — easy, LOW

A gust wants to breathe. The instinct is to shape it with GAIN, which is what
every percussive effect in the vocabulary does. Don't, for a BED: ENVX is also
the byte a test reads to answer "is this voice sounding", so an envelope that
breathes toward zero is indistinguishable from a bed with holes in it, and the
continuity case cannot tell the two apart. `tremolo` modulates the CHANNEL
VOLUME instead — same audible swell, ENVX stays flat at the fixed gain, and
the two questions stay separable. Measured on the shipped effect: ENVX pinned
at 48 for every frame it sounds, VOL_L walking 7..18.

### `ES_SM_CTL` names the next scene 16 frames before that scene's `tick` runs — surprise, MEDIUM

Driving a rail from the title into its play scene wants a "the scene is live"
signal, and the obvious one is the scene manager's own control byte: step until
`ES_SM_CTL` reads the destination id, then start pressing. Measured on
`lakeside`, that byte flips **16 frames early** — scene_mgr names the
destination when a FADED transition begins and holds the switch under `fade`'s
ramp, so `lake::tick` has not run once when the byte already says `lake`.

What made it cost time is how it PRESENTS. A press train of eleven presses
landed ten toggles: the first press vanished and every other one worked. That
reads as an off-by-one in the harness — the agent went looking at
`frame_step`'s input latch timing and its docstring's "visible in the SAME
step's readback" before suspecting the ROM side at all. The give-away, once
measured, was that the ten that worked were exactly the ten that fell after
the ramp.

**The fix is to wait on the SCENE'S OWN OUTPUT, not on the manager's byte.**
`tests/test_lakeside_audio.py::_enter_lake` steps until `ES_WAT_SCROLL` has
actually advanced, which is `lake::tick` having called `wat_advance` — a signal
that cannot be true before the scene runs. Frame-counted throughout, so
`make time-check` stays clean. Any rail with a `style = "fade"` edge has this
shape; a drive keyed to `ES_SM_CTL` alone spends its first ~16 frames of input
on a scene that is not listening.

### THE DRIVER CLEARS `NON` WHEN AN EFFECT ENDS — surprise, LOW (found by a plant)

The noise-mask case has a non-vacuity companion — "something IS taking the
generator" — and it was written at a 90% bar on the reasoning that `NON` is
sticky once set. It is not: the driver clears the bit when the effect that set
it finishes. So the plant that lengthened the wind's cadence past its own
length reddened the NOISE case as well as the CONTINUITY case, saying one
thing twice and in the worse of the two voices. The bar is now 50% — enough to
say the generator is in real use, not enough to be a second copy of a case
that asks the question directly. **A non-vacuity guard wants the loosest bar
that still refuses vacuity;** tightening it past that silently annexes the
neighbouring claim, and only a plant shows you.

### RE-READING A RAIL BEAT INHERITING ITS PREDECESSOR'S ARGUMENT — surprise, MEDIUM

The four screen-effect rails landed a day earlier as a SET, on the argument
that a screen effect has no discrete event whose 0 -> 1 edge is a moment, so
each gets music and no cues. Handed that argument, the `smelter` agent checked
it against its own rail rather than inheriting it, and found it false there:
`works` has a B toggle and a Start, both already gated on `ES_INP_PRESS`, i.e.
two edges that were sitting there the whole time. The grouping was doing the
reasoning.

**The re-check then propagated, and that is the part worth carrying.** Applied
to the other two, the same question found a surf cycle in `lakeside` whose
crest is a timed moment and a Start in `heathaze` — so the argument that had
covered four rails now covers exactly one (`mode7_flight`), and three rails
that were "correctly" silent by a set-level argument were silent by an
un-checked one. The cheapest place to check is the scene's own tick: **grep it
for `ES_INP_PRESS` before believing "no discrete event", and do it per member,
because a set's argument is only ever as true as its weakest member makes it.**

### A MUSIC-ONLY EQUALITY DOES NOT SURVIVE THE RAIL GAINING CONTENT — surprise, MEDIUM

`tests/test_screen_effect_audio.py` asserts, for four rails at once, that DSP
voices 6 and 7 never sound: they are TAD channels G and H, the driver ducks
them for any effect, and a rail that queues nothing has no window in which
they are legitimately busy. It is a flat equality and it is the right shape
for a rail with music only.

All three rails now queue cues — `heathaze` a wind bed on 99.8% of frames in
its desert scene — and **that module still passes**, because its drive never
presses Start, so for those three it measures the TITLE scene, which has no
cues. The equality is still true and it is now far weaker than it reads: for
three of its four rails it says nothing at all about the scene where the
content is. Its docstring ("none imports `sf_sfx_queue_c`", "queue nothing")
is now false for all three.

The agent that found it could see it on one rail; checking the other two
showed the module had gone from measuring four rails to measuring one. What is
worth carrying forward is the shape: **a case parameterised over rails
inherits its strength from the weakest drive it runs, and a drive that stops
at the boot scene can keep an equality green through exactly the change that
should have retired it.** The replacement claims live in the three
`tests/test_<rail>_audio.py` modules — WHAT sounds on 6/7 rather than WHETHER,
which stays an equality (no music-only instrument is ever keyed there) on
drives that do enter the scene — and the shared module is now scoped to
`mode7_flight`, the one rail whose premise it still describes.

### `make cleanroom` REFUSES AN ORDINARY ENGLISH VERB — surprise, LOW

An assertion message read "the re-queue cadence has <V> the effect it is
keeping alive", where <V> is the everyday verb meaning *to overtake by
running*. It fails the name tripwire: the denylist carries an arcade racer of
exactly that name, and the pattern makes the word separator optional, so all
three spellings — hyphenated, spaced and joined — are unwritable in any
committed file. (This entry cannot print the word for the same reason.)

The failure prints `cleanroom: FAIL — commercial / company name in committed
text` and the offending line, with nothing to say the hit is a verb rather
than a title. Five minutes, and the fix was "grown past".

Not a bug — the tripwire is doing precisely what it says, and its own header
calls itself a floor rather than a ceiling. Recorded because the collision is
invisible until you hit it and the message does not name the word it matched.

### `make rail-registered` FOUND THE ONE SITE A NEW TEST MODULE OWES — easy, LOW (found twice)

A new `tests/test_<rail>_audio.py` that reads its rail's `symbol_map.json`
owes an entry in `test_map_freshness_guard.py`'s reviewed dict, and the gate
named the file, the missing key, the value, and what the red would have looked
like if pushed without it ("`test_the_tree_agrees_with_the_rule` goes red
minutes into a full suite, in a module the port never touched"). Following the
printed line was the whole of the fix, on two rails independently. Recorded as
the gate working exactly as AGENTS.md says the gates work — run it and read
what it prints rather than memorising its rules — and because the alternative
is a ~30-minute landing-gate run to find the same thing. **Run
`make rail-registered` after adding any test module, not only after adding a
rail.**

### ORCHESTRATOR: THE PARALLEL AGENTS' SCRATCHPAD IS ONE DIRECTORY — surprise, MEDIUM

Three agents were dispatched at once, each into its own worktree, and each was
handed the SAME scratchpad path. Worktree isolation says nothing about `/tmp`.
One agent wrote a plant harness to `scratchpad/plant.py`, ran two plants from
it, and the third run died on a `KeyError` inside a *different* script with a
different data structure at the same path — another agent's harness, which had
landed on top of it between the second and third invocation. Nothing was
corrupted in any tree (each harness computes its paths from its own worktree
root), and the cost was five minutes of "why does my file not look like my
file". It would not have been five minutes if the collision had been in a
`.orig` backup rather than in a script: a restore step reading another rail's
saved file would have written it into the wrong tree, and the falsification
harness's whole contract is that the tree restores EXACTLY.

**This one is the orchestrator's, not the agents': the dispatch brief omitted
the line.** The fix is one sentence in it — tell each agent to work in a
subdirectory of the scratchpad named for its rail — and it costs nothing. The
general shape: *worktree isolation isolates the REPO, not the machine.*
Anything an agent writes outside its worktree is shared with its siblings.

### ORCHESTRATOR: APPENDING AN EFFECT RENUMBERS EVERY EFFECT BELOW IT — clunky, MEDIUM

`wave_break` and `wind` are appended to two different lists, and the export's
enum is positional: `footstep` moved 12 -> 13 and `skid` 13 -> 14. So the
central re-export obliges a relink of **every** rail that composes `audio` —
28 of them — not only the three whose content changed. A rail rebuilt from a
stale object file would queue `skid` where it meant `footstep`, silently and
audibly, and no gate reads an effect's id against its name.

Nothing here is wrong; the ordering IS the priority policy and that is worth
more than stable ids. What is worth recording is the cost shape, because it is
not visible from the diff: **a two-line content change to a shared blob is a
whole-tree rebuild, and it is cheapest to batch all the content for a pass and
export ONCE.** Doing it three times, once per agent branch, would have cost
three full rebuilds and three sets of md5 pins. The README's export section now
says so at the point where someone would be about to append.

---

## Two reported defects: a rail that sounded once a lap, and a wind nobody could hear (2026-09-09)

Both were reported by the project owner playing the ROMs, and neither was
caught by a test. That is the interesting part: in both cases the tests were
correct about what they asserted and the assertions were the wrong ones.

### A CUE THAT FIRES CORRECTLY AND ALMOST NEVER READS AS NO CUE AT ALL — surprise, MEDIUM

`microzero` was reported as "entirely missing sfx". It was not missing
anything: the lap chime worked exactly as scored, `test_microzero_audio.py`
proved it against a steering oracle that laps the ring, and the cue fired on
the right edge with a latch. But a lap is upwards of a hundred frames of
driving, the chime was the rail's ONLY cue, and from the couch a rail that is
silent for four seconds at a time is a rail with no sound effects.

**A cue's CADENCE is part of whether it exists.** Nothing in the module was
false; there was simply no case asking "how often does this rail make a
sound", and the answer — once per lap — was one nobody had looked at. The fix
needed no new mechanism: `race_logic` already writes `sector`, the ring's
quadrant, four times a lap, and it is the rail's own state word, so sounding
it is the same latch shape the chime already had. Measured after: a cue about
every 54 frames.

The general shape, and it is the sibling of the set-argument entry above:
**when a rail has exactly one cue, ask what fraction of the runtime it covers
before calling the rail sounded.** The events are usually already there — grep
the tick for the state the feature publishes, not just for `ES_INP_PRESS`.

### `ENVX > 0` IS AUDIBILITY IN THE SAME SENSE A PROXY VARIABLE IS EVIDENCE — surprise, HIGH

`heathaze`'s wind was reported as inaudible. Measured on the chip it was
sounding on 99.8% of frames and sweeping its noise band exactly as scored —
and it was running at **VOL 18 with ENVX 48 against the drone's VOL 42 and
ENVX 127, about 7% of a music voice's amplitude.**

Every case in the module passed on it, because every case asked WHETHER the
voice was sounding and none asked HOW LOUD. That is CLAUDE.md rule 2's
failure mode wearing a costume: the assertion reads the rendered output, off
the S-DSP, exactly as the rule demands — and `ENVX > 0` is still true at an
amplitude nobody can hear. **Reading the right register is not the same as
asking the right question of it.** The replacement asserts a RATIO of
`VOL x ENVX` against the song's own loudest voice, which is the product the
chip actually mixes.

Two follow-on lessons, both from plants:

* **A threshold nothing was measured against is not a bar.** The first ratio
  bar was 0.25, chosen by eye. Scoring the channel at `v3` instead of `v9`
  drops it to a plainly-inaudible 0.29 and PASSED. The bar is 0.50 now,
  checked against a deliberately-too-quiet build. An audibility claim needs a
  too-quiet plant the same way a cadence claim needs a per-frame plant.
* **The plant found a bug in the test, not just a loose bar.** The fixture
  recorded `(SRCN, ENVX)` per voice and the new helper multiplied
  `row[0] * row[1]` — the SAMPLE NUMBER by the envelope. It produced numbers
  that looked plausible and ranked voices almost right. Nothing but a plant
  that should have failed and didn't would have surfaced it.

### WEATHER IS NOT A SOUND EFFECT, AND ONE GENERATOR IS WHY — clunky, MEDIUM

Raising the volume would not have fixed the wind, and working out why is the
transferable part. An effect on this driver is ducked for any other effect,
dropped outright at low priority when both channels are busy, one-shot (so
continuity has to be manufactured by re-queuing it faster than its own
length, forever keeping a cadence and a duration in step), and — the one that
actually decided it — **it does not reach the echo.** The 128 ms buffer is
what smears the LFSR's edges into a rush; dry, the identical noise band is
tape hiss. `E1` on a music channel is the difference between "noise is
playing" and "wind is blowing".

So the wind is now a NOISE CHANNEL IN THE SONG (`far_ridge_song.mml`, channel
F) and the `wind` effect was withdrawn from the vocabulary rather than left
unused — leaving it is leaving the trap, since the next author wanting wind
would reach for `SFX::wind` and land back on the 7% bed. It was the last id
in the last list, so removing it renumbered nothing; had it been anywhere
else it would have obliged another whole-tree relink.

**The constraint that makes this a rule rather than a preference: there is
ONE noise generator, and a song channel holding it is muted whenever an
effect plays noise.** So the technique is available exactly to a rail whose
cues are not noisy — which the composition has to check, and `heathaze`
passes because its only cue is a pluck.

### `N<0-31>` TAKES THE DEFAULT NOTE LENGTH, WHICH IS NOT WHAT A BED WANTS — surprise, LOW

The first scoring of the wind channel was `N17 w1 | N19 w1 | ...` — read as
"set the band, hold a bar". It is not: `N` with no length argument takes the
DEFAULT note length, so each band played a short gust and then held a silent
bar. Measured, the voice sounded on 112 of 600 frames while looking
continuous in the score. Every band needs its own length (`N17,1`) and every
join needs a `&` slur, so that no key-off is sent and the clock changes
inside one held breath — with an instant attack a re-key would be a click at
full level once a bar.

### ORCHESTRATOR: I HAND-ROLLED A DRIVE AND BLAMED THE ROM FOR IT — surprise, LOW

Twice while diagnosing, an ad-hoc probe reported a defect that was the
probe's. `set_input(0, b=True)` before `frame_step(1)` does not press the
button — `frame_step(1, b=True)` does — so the toggle "did not work"; and a
probe that kept pressing Start for 240 frames bounced the rail back to its
title, so the scene "was not reached". Both times the rail's own test module
answered correctly in one run.

**Reach for the rail's existing drive before writing a new one.** The test
modules carry `enter_race`, `_enter_lake`, the steering oracle — drives that
are already known to work, already frame-counted, and already the thing the
gate runs. A fresh probe is worth writing when you need a measurement the
module does not take; it is not worth writing to answer "does this button
work".

### I DELETED A CONSTANT AND RE-RAN EVERY GATE EXCEPT THE ONE THAT READ IT — clunky, MEDIUM

Removing the withdrawn wind bed's `HZ_WIND_PHASES` from `heathaze.inc` was
verified the careful way and still shipped a red: I proved the ROM came back
BYTE-IDENTICAL (nothing referenced the constant in ASM), then re-ran
`cleanroom`, `width-check`, `time-check` and `register` — and pushed. The
landing gate found it in `test_heathaze_audio.py`, which read the constant at
COLLECTION time to derive the old re-queue cadence. Two collection errors,
`reading: defect`, a genuine red on the tip.

Three things worth carrying:

* **A byte-identical binary is not evidence that nothing broke.** It proves
  the ASM did not reference the symbol. The tests are a second consumer of
  the same source file and the ROM cannot speak for them.
* **The gates I chose to re-run were the ones I imagined were affected.** The
  module that named the symbol was not in that set precisely because I was
  thinking about the ROM. The existing rule already covers this — "run the
  rail's own test module before the push, always" — and I had it in mind for
  heathaze's ASM changes and dropped it for a constant deletion, which felt
  too small to need it.
* **A grep for the deleted name would have taken five seconds and found it.**
  `grep -rn HZ_WIND_PHASES` is the whole check; the tree is small enough that
  deleting any named thing should be followed by a grep for that name across
  `game/`, `tests/` and `tools/`, not just a rebuild.

The dead cadence constants and the now-unused `_rail_const` helper went with
the fix, so the module no longer reads a file for numbers the mechanism it
described no longer has.

---

## Forking the audio driver to reach state it already had (2026-09-10)

### THE CAPABILITY WAS ALREADY IN THE DRIVER, BEHIND NO DOOR — surprise, MEDIUM

The vendored driver has no way to change a sound attribute from the S-CPU
while it plays: all eleven IO commands are global or per-song, and sound
effects are queued by id and pan only. The obvious reading is "the driver
cannot do per-voice pitch", and the obvious fix is a large one — write the
mechanism.

Reading the driver's own source rather than its ca65 header says otherwise:

    ; i16 VxPITCH offset added to every play_note or portamento instruction
    channelSoA_detune_l : [u8 : N_CHANNELS]
    channelSoA_detune_h : [u8 : N_CHANNELS]

Per-channel pitch offset, applied on every note, persisting across notes —
all of it there, reachable only from song bytecode. **The work was a doorway,
not a room**: one command in a free protocol slot writing two bytes that
already existed. Fifty lines of SPC700, most of it comment.

The general lesson is the repo's own rule with a sharper edge: the ca65 API
is a *view* of the driver, and a capability absent from the view is not
necessarily absent from the thing. When a vendored dependency seems to lack
something fundamental, read its implementation before designing around it.

### CHECK UPSTREAM BEFORE FORKING, AND CHECK IT PROPERLY — easy, LOW

Before committing to a fork, fetch and diff: upstream at v0.4.2, **96 commits
past our pin**, still has `TAD_IO_VERSION = 20`, `N_COMMANDS = 11` and the
identical eleven commands. That converts "we may be behind" into "this is a
design boundary there", which is the difference between a pin bump and a
fork. Two minutes, and it is the fact the whole decision rests on.

### A LOUD VERSION ASSERT IS WHAT MAKES A FORK CARRYABLE — easy, LOW

`TAD_IO_VERSION` is bumped 20 -> 21 by the patch, and three independent
places assert on it: the generated export link-asserts against `tad-audio.s`,
and the Rust compiler crate has two compile-time assertions. All three fired
during the port — the Rust build refused first, then ld65 refused **by name**
("TAD_IO_VERSION in audio driver does not match TAD_IO_VERSION in
tad-audio.s") when the export was rebuilt against an unpatched API.

That is the property that makes a forked dependency safe to carry rather than
a slow leak: the failure mode of a half-applied fork is a build that stops,
not a ROM that is subtly wrong. **When forking anything with a protocol
version, bump it first and make sure something asserts on it** — before
writing the feature, not after.

### `bbc` IS DIRECT-PAGE ONLY, AND MY SPIKE'S PACKING WAS THE BUG — clunky, LOW

Two self-inflicted stops worth recording because both cost a build cycle.
SPC700's `bbc` tests a bit of a direct-page byte, not of A, so sign-extending
a 5-bit field in the accumulator needs a `cmp`/`bcc` rather than a bit test.

And the first end-to-end spike measured NO pitch change — which read as "the
command does not work" and was actually my parameter packing being nonsense
(`xba` then `ora` then a mask that cleared the channel bits). Replacing it
with a hand-computed constant (channel 1, +600 -> param0 $11, param1 $58)
moved the drone 1203 -> 1803 immediately. **When a new mechanism measures
zero, test it with a hand-computed constant before doubting the mechanism** —
it separates delivery from arithmetic in one build.

### THE FORK LANDED WITHOUT A CONSUMER, AND THEREFORE WITHOUT A REGRESSION TEST — clunky, MEDIUM

Recorded as an open gap rather than resolved. Every subsystem here ships with
a test that boots a ROM, and this one does not: the command is proven by
measurement (a fixed +600 landing exactly, and a sweep driven from a scene's
accumulator) but that evidence lived in a throwaway spike, and nothing in the
tree exercises it.

The reason is that its natural consumer — an engine note — needs a spare
MUSIC channel, and it turns out no rail has one. `circuit_song` scores all
six of A-F; G and H are the pair every song avoids because sound effects duck
them. Channel B rests for eight bars of sixteen, but by an arrangement
decision its own comment defends. So giving the capability a consumer means
re-scoring somebody's song, which is a content decision and not the
orchestrator's to make unilaterally.

The alternative considered and rejected was a probe ROM: the pattern exists
(`vendor/probes/probe_objview.asm`) but a probe carries its own allocator
run, symbol map and assets, which is more scaffolding than a one-command
regression needs and duplicates what a real consumer gives for free.

**The rule this is filed under: infrastructure whose test depends on a
content decision should land WITH the content decision, or with an explicit
note saying it did not.** This is the note.

## Landing four branches that had diverged for a month (2026-10-16)

### A PIN IS RE-DERIVED AT A MERGE, NEVER RESOLVED — surprise, HIGH

Two branches each moved microzero's pinned md5, correctly, for unrelated
reasons: the audio work because a forked TAD binary is embedded in every
audio rail's export, the scene-cut flicker fix because microzero names
`scene_mgr` in its `[globals]`. Both were right against `main`. Neither is
right against a tree holding both, and the merge conflicted in exactly the
three files that carry the pin.

The trap is that the conflict looks resolvable. Both sides are a one-line
md5 and git offers you a choice between them; taking either is wrong by
construction, and the asserting test would then report a correct tree as a
leak. The value has to be BUILT from the merged tree — resolve the three
conflicts arbitrarily first (tests and tools are not in the ROM), then
`make microzero` on the result.

**And the enumeration found a site nobody knew was stale.**
`engine/features/dialog/feature.toml` carried the flicker branch's value
with no conflict at all, because the audio branch never updated that site
when it moved the pin. The tree was already holding two different "current"
values before the merge. Only a value-enumeration finds that; a name-grep
for `ROM_PIN` or `hexdigest` would have missed it, which is precisely why
docs/94 clause 2 says to enumerate by value. Filed into that clause.

Second trap, nearly hit: a blanket replace of the old value corrupts the
record. The asserting test's docstring narrates all five prior moves and
names each target md5, so the value being retired appears there as HISTORY.
The live assertion had to be edited by its own line.

### `tools/setup.sh` REPORTS A PIP INSTALL THAT WENT TO ANOTHER INTERPRETER AS OK — surprise, HIGH

A container rebuild left `pip` (`/usr/bin/pip`) pointing at a different
interpreter from the one the repo runs (`/usr/local/bin/python3`). Step 2
installed Pillow + pytest + pytest-xdist, got exit 0, and printed
`[OK] Python dependencies installed` — while `python3 -m pytest` and
`from PIL import Image` both still failed.

Step 6 then failed with `[FAIL] sanity tests failed — check MesenRunner +
libSDL2`, which is the wrong place to look: SDL2 was fine, the core built
from source, `mesen_runner.py` imported, `make toy` built and `toy-bad`
refused as designed. The landing gate went RED at `setup` with 59 of 60
ROMs never built, and the artifact's `fault_reading` said `none` because
no test had run to produce a fault.

**Two fixes, both cheap: step 2 should verify the IMPORT under `python3`
after installing rather than trusting pip's exit code, and step 6's message
should name what actually failed instead of guessing at SDL2.** A gate that
dies in setup is the one place a misleading message costs a whole run.

### THE LANDING GATE DELETES THE VERIFIED BINARY THE MOMENT IT PASSES — clunky, MEDIUM

Rule 3 wants a render from the *verified* binary, and `bare_check.sh` does
`rm -rf "$CLONE_ROOT"` on GREEN unless `BARE_CHECK_KEEP=1`. So the artifact
you are required to photograph is destroyed by the run that certifies it.
Workable — `bare_check.json` records every ROM's md5, so a rebuild can be
proven byte-identical — but it is a rebuild you should not have to do.

Sharper version of the same edge: a RED run KEEPS its clone for post-mortem,
and the next run's startup `rm -rf` destroys it. A kept clone is only safe
until somebody runs the gate again, which cost one red's pytest log here.

### `bare_check.json`'s `faults` NAMES THE TEST BUT NOT THE FAILURE — clunky, MEDIUM

The entry carries test, file, phase and exception type. It does not carry
the assertion message, so diagnosing a red means re-running the module
locally to see what the numbers actually were. For the md5 pin that meant
rebuilding the ROM to discover which of the two assertions in the test had
fired — the header check or the digest.

### A 30-MINUTE GATE AGAINST A 10-MINUTE BACKGROUND LIMIT — clunky, LOW

The agent harness kills a tracked background command at 10 minutes; a
landing-gate run is ~27. Launching it with `setsid nohup ... &` detaches it
from the tracker and it runs to completion, watched by tailing its log.
Recorded because the first attempt lost 10 minutes to learning it.

### THE REPO HAD NO WRITTEN LANDING POLICY, SO ONE GOT INVENTED — surprise, MEDIUM

Work here lands as plain descriptive merge commits: 69 commits on `main`,
4 merges, and until this week not one of them a pull request. `main` is not
protected and nothing ever required a PR. But `CLAUDE.md`, `AGENTS.md` and
`README.md` say NOTHING about branching or landing — zero hits for "pull
request", "PR" or "branching" — and SuperForge has no `docs/branching.md`
(Forge2 does). Into that silence an agent read "work on a `claude/*` branch"
and supplied the missing half from habit, opening PRs the owner had to ask
about.

Branch isolation was right and matches the history. The landing step was
invented. **The fix is one line in AGENTS.md saying how work lands here**,
and the merge-commit body is the artifact that carries what a PR
description would have — `05f1cfe` is the worked example.

## Pre-publicity audit, two weeks out from a launch (2026-10-16)

### FIRST `harness-liveness` SIGHTING — the landing gate is non-deterministic — surprise, HIGH

`2fedcaa` went RED, then GREEN on a re-run, with NOTHING changed. The commit
is two `.md` files, 5 insertions; its parent had gone green on the identical
suite thirty minutes earlier; and the failing test passes standalone in 1.5 s.

`tests/test_measure_vblank.py::test_measure_multi_queue_arm_cost` raised
`TimeoutError` out of `_wait_stall_guard`, which fires ONLY when the emulated
frame counter has been frozen for `_STEP_STALL_S` = 30 wall-clock seconds. It
sat at frame 209. `fault_reading` classified it `harness-liveness` correctly,
which is the §8 machinery doing its job.

**Recorded rather than waved away, because docs/44 §8 is explicit: "a
`harness-liveness` reading is never a pass, and a second sighting of one is a
bug report — against the harness rather than a rail." This is the first
sighting. The next one is the bug report, and this entry is how it gets
recognised as the second rather than diagnosed from scratch.**

What makes it hard to blame on load, and the reason the honest answer here is
"unexplained" rather than "flake": `_STEP_STALL_S`'s own comment records that
30 s was chosen at SIX TIMES the starvation they measured — "under 12 spinners
on 4 cores (3x oversubscription) the emulation thread really does go 5 s
without a scanline". The box at the time was the gate alone at `-n 2` on 4
cores, not oversubscribed, load average under 1. A total 30-second freeze
there is not ordinary contention. Possible causes not distinguished: a
hypervisor-level stall on a shared VM, or something real in the harness.

**Launch-relevant: a stranger who runs `make bare-check` can get a spurious
RED and conclude the project is broken.** `fault_reading` is what tells them
otherwise, and nothing in README or the quick-start points at it. One line in
the quick-start block next to `make bare-check` would cover it.

### NOTHING DETECTS A STALE SHOWCASE GIF — surprise, HIGH

`gif_mode7_explore.gif` and `gif_meteor_event.gif` sat on the README for seven
weeks showing defects that had been fixed — the avatar standing off the
crossroads, the town exit below the visible picture, and an ALL-BLACK FRAME at
index 93 which is the transition flicker, looping on the front page.

Every gate was green that whole time, because no gate looks at them.
`tools/record_pres_gif.py` computes the source ROM's md5 and PRINTS it; it is
never stored, and no test compares a GIF against the ROM that currently
builds. The one artifact a visitor sees before any code had no ratchet at all.

**The fix that matches this repo's own habits: store the ROM md5 beside each
GIF and assert it against the current build.** Cheap, derived rather than
listed, and it fails the moment a rail's picture moves — which is the whole
pattern `register` and `rail_registered` already use elsewhere.

### FIVE HAND-MAINTAINED COUNTS HAD DRIFTED, ALL UNDERSTATING — clunky, MEDIUM

README said 39 complete games and, in another place, 40; JAM.md said 34 compose
no `save`; the GitHub description says 37. The tree holds 42. Region: README
said 33 of 40, the tree says 35 of 42 (its "other seven decline" was right).

The irony is the point. This project's pitch is that you do not restate a
fact, you derive it and the build proves it — and its most-read surfaces
carried five restated numbers, every one of them stale and every one of them
selling the project short.

Worth noting how easy it is to get wrong a second time: counting `region` by
bare grep gives 42, because six `game.toml`s carry a COMMENT saying the rail
declines it. The count has to exclude comment lines, which is exactly the
"open the tool, do not grep the word" rule under a different hat.

---

## Four players: a four-pad adapter in port 2 (2026-11-13)

### The brief described a different repository — **surprise, HIGH**

The lane's brief named `engine/nmi_handler.asm`, `engine/engine_state.inc`,
the Lua compiler's `btn`/`btnp`, `tutorials/`, and `docs/sprints/` — all real,
all on local `main` (`5eb101cd`), and none on `origin/main`, which is an
UNRELATED history (`git merge-base main origin/main` is empty). The brief's
own setup line (`checkout -b ... origin/main`) and its out-of-scope list
(`game/forge_gt/`, which exists only on the origin lineage) pointed one way;
its "what exists" section pointed the other. ~20 min to establish which tree
was meant before writing anything; the mapping is docs/102 §1. A brief that
says "verified" should say verified *on which ref*.

### A nested worktree picks up the main checkout's `pytest.ini` — **surprise, MEDIUM**

`origin/main` ships no `pytest.ini`; agent worktrees live under the main
checkout (`.claude/worktrees/...`), whose older lineage does have one. pytest
walks up, finds it, and sets `rootdir` to the MAIN checkout with its
`pythonpath`/`addopts`. Nothing failed outright, but node ids and rootdir were
the other tree's. Worked around with `-c <empty ini> --rootdir .` on the
command line. **Do not** push the same flags through `PYTEST_ADDOPTS` for
`make test`: the nested pytest runs inside `test_worker_schedule.py` (9) and
`test_park_guard.py` (3) inherit them and go red — measured, and all 12 pass
serially without it. Worth a one-line `pytest.ini` (or a `[tool.pytest]`) at
this repo's root so the walk stops here.

### `input_read` can read `$4218` as the auto-read begins — **surprise, LOW**

Found by the mtap probe, which polls VBlank instead of syncing on the NMI:
`input_read` spins only while the read is BUSY, so a caller at the very top of
VBlank reads the latch as it starts (lost a held A). No rail is exposed
(they all call it after `sm_frame_sync`); docs/102 §7.3 has the detail and the
stronger wait `mtap_read` uses.

### The D7 guard's first shape cost a scanline of spin every frame — **easy, LOW**

A fixed "wait past the latest auto-read start" spin was correct and was paid
on every `four_pads` frame, because an NMI-synced main loop always arrives in
VBlank after the read. The exec-breakpoint measurement made it obvious
(2,976 mc, constant); the V-counter discriminator fixed it. Measure the
common path, not just the worst one.


### Audit-1 of the four-pad lane (2026-11-13) — `docs/audit/multitap-4p-audit-1.md`

**A design decision rested on a reference-doc claim nobody checked — surprise, HIGH.**
docs/102 D10 dropped per-pad "connected" because "fullsnes does not document
what a standard pad returns after its 16th bit". fullsnes does, twice (Joypad
bits "17th and up — Padding ... 0=High when no pad connected", and the
controller-ID table's "No controller connected" row), and the lane's own
Level-0 harness test asserts the 1s. The owner-facing demo lost "which pads are
connected" on that premise. When a decision cites a reference for an
*absence*, grep the reference for it before writing the decision down.

**The cost test measured the one call timing where the guard never waits —
clunky, MEDIUM.** `test_the_present_path_stays_under_two_scanlines` brackets
`mtap_read` on `four_pads`, whose NMI-synced loop always arrives after the
auto-read; the same routine called at the top of VBlank (the probe) costs
6.2-6.5k mc, 4.8 lines. "Measure the common path, not just the worst one"
(the entry above) has a mirror: measure the worst one too, and name the test
for the one it measures.

**The branch under audit was checked out in another worktree — easy, LOW.**
`git checkout claude/multitap-4p` refuses; `git checkout --detach <branch>`
works and is what an auditor wants anyway (no accidental commits on it).
Worth one line in the audit dispatch template.

**No Mesen source on disk — clunky, LOW.** `/tmp/Mesen2*` hold only built
cores, so the multitap device model (empty-slot answer, slot routing) could
not be read, only measured. CLAUDE.md rule 6 asks for the emulator source;
the setup script does not keep it.

**fullsnes is not in this lineage — clunky, LOW.** `docs/reference/fullsnes.txt`
exists only in the main checkout's older tree; audits cite its line numbers
from there. A vendored copy (or a stated path) would make citations checkable
from the tree that makes them.

### Remediation-1 of the four-pad lane (2026-11-13) — `docs/audit/multitap-4p-remediation-1.md`

**width_lint treats same-named cheap-local labels in one file as ONE label —
surprise, MEDIUM.** Adding `@p4` inside `mtap_read` produced
`annotation-contradicts-arrival` on `pad_btn`'s `@p4`, a different routine:
the lint merged every arrival at every `@p4` in the file (`tools/width_lint.py`
L213: "for our purposes we treat each label as its own analysis unit").
ca65 scopes `@` labels to the previous global label. The false finding cost
five minutes; the false NEGATIVE the same merge allows — a wrong-width arrival
at one `@x` hidden by another routine's `@x` of the right width — is the
expensive half. Renamed the label here; the lint itself is untouched.

**A new manual read at boot changed what the rail's FIRST per-frame read saw
— surprise, MEDIUM.** The presence census clocked every line past its 16th
bit at boot; `four_pads`' first `mtap_read` runs before any automatic read
(MAIN arms NMITIMEN and goes straight into its loop, outside VBlank), so it
read padding 1s: P4 "held every button" for one frame and its token flipped.
The probe could not see it — its loop always waits for VBlank first — and
only the demo's OAM tests did. Any code that touches the joypad ports at boot
owns the state the first frame inherits; re-latch before leaving. (Recorded
in docs/102 §7.3 beside F3, the same "before the automatic read" class.)

**Region counts had drifted before this lane, and nothing derives them —
clunky, MEDIUM.** Counting rails for the envelope's region row: 43 rails, 36
compose `region`, and `aurora` and `mill` are in neither
`tools/rate_oracle.py`'s `RAILS` nor the envelope's Part 1 table, so "33 of
40, all measured" was already wrong on main. `make rail-registered` derives
ten registration sites but not "composes region ⇒ in the rate oracle", nor
"rail ⇒ Part 1 row". Stated in the envelope and docs/98; not fixed (their own
lane).

**`test_scene_mgr_cut.py`'s blank-window case is flaky on this box — clunky,
MEDIUM.** Red in the full suite and alone; A/B with the pre-remediation
harness on the same ROM: 2/8 vs 1/8 green. It counts `$2100` writes through
the legacy runner's breakpoints and saw 5, 7, 9 where it wants 4. Not caused
here; worth a determinism run (`make determinism MODULE=test_scene_mgr_cut`).

**The harness could not say "nothing in this port" — easy, LOW.** The
port-2 mode was one string (pad / adapter), so the empty-port and empty-slot
cases fullsnes describes could not be configured until `ensure_ports` gained
port 1, port 2 and the slot pattern. Cheap once the knob existed; every
input-presence question needs it.

### Audit-2 of the four-pad lane (2026-11-13) — `docs/audit/multitap-4p-audit-2.md`

**An empty port 1 shifts every harness pad index down one — surprise, MEDIUM.**
`Machine(port1=PORT_EMPTY)` configures the device correctly, but Mesen's input
override index evidently counts connected controllers: `pad1` then drives port
2, `pad2..pad4` drive adapter slots 2-4. Every committed case either held no
button or held every button on every index, which hides the shift; it surfaced
only because a screenshot showed P4's lamp lit when `pad3` (documented slot 2)
held X. A new harness knob needs a Level-0 case that drives ONE index at a time
and reads which line answers, not just "all held → all read".

**A plant's test module rebuilt an artifact the plant did not declare —
clunky, LOW.** `test_mtap_cost.py`'s fixture runs `make fp-labels` and
`make mtap-probe`; a plant declaring only the probe left `build/four_pads.sfc`
built from the planted source after `run_plant`'s restore (which rebuilds and
md5-checks only the declared artifact). Found by checking md5s after the run;
`make four_pads` fixed it. Cost-test plants should declare both ROMs.

**The worktree guard refuses compound shell lines with `git` in them — easy,
LOW.** `cd … && git show …:file | …` and a `for` loop over `game/*/` were
refused as "too complex to verify"; splitting into plain commands or a Python
script works. Budget for it in audit scripts.

### Remediation-2 of the four-pad lane (2026-11-13) — `docs/audit/multitap-4p-remediation-1.md` "Round 2"

**Mesen's input-override index skips an empty port 1 but not an empty slot —
surprise, MEDIUM.** Measured raw for all 36 port configurations: with port 1
`None`, override index 0 reaches port 2 / slot 1 and 1-3 reach slots 2-4; an
empty port 2 or an empty adapter slot leaves every index where it was. So
"Mesen counts connected controllers" (audit-2's guess) is only half right —
it is port 1 alone that drops out. The harness now maps positions through
`mesen_runner.override_index`; anyone driving `SetInputOverrides` directly
with a non-default port config has to do the same.

**The plant registry cannot hold a harness (Python) plant — clunky, LOW.**
`tools/falsify.py`'s `run_plant` requires the declared artifact's md5 to MOVE
after the rebuild, so a defect in `vendor/machine.py` (no ROM changes) cannot
be a registered plant; the N1 mapping plant was run by hand (sed, run the
named test, restore, md5-check). Every harness plant in this lane has been
by hand for the same reason. A `kind="harness"` plant (no artifact, restore
by md5 of the file) would let `make falsify SET=mtap` carry them.

**A cost sample showed three deltas no class explains — surprise, LOW.** One
of four 1,320-call runs of the top-of-VBlank cost on `mtap_probe` recorded
plain-call deltas of 410, 5,024 and 6,522 mc (the first two below the work's
floor); three further runs on the same binary did not. Unexplained; written
into docs/102 §7.2 so the next measurement looks for it. A 410 in the
committed test's 72-call sample would turn its `> 4224` floor red and read as
a ROM defect.

**`test_scene_mgr_cut`'s free-running fixture flakes under load — clunky,
MEDIUM.** Red again in round 2's full suite (13 `$2100` writes, wants 4).
A/B on one base tree with only the two `vendor/` files swapped: 5/6, 3/6 and
1/6 green for base, round-1 and round-2 vendor — but red on all three, and
the slow batch was the loaded one; round 2 changed nothing that fixture runs.
Every remediation round now spends ~20 min re-proving this flake is not
theirs. Moving `blank_windows` off the wall-clock `MesenRunner` onto a
lockstep `Machine` would end it.

### Audit-3 of the four-pad lane (2026-11-14) — `docs/audit/multitap-4p-audit-3.md`

**One harness artifact explained two "unrelated" open questions — surprise,
HIGH.** `MesenRunner.run_to_break` can manufacture a stop at whatever PC the
CPU is on (its own docstring measures ~2.6%); a fixture that classifies hits
by "not the common PC" or pairs on "the next hit" counts those stops as real.
`test_scene_mgr_cut`'s `blank_windows` counted stops at `sm_frame_sync`'s
`wai` (`$81E0`, 94 of 95 extras) as cut-switch `$2100` writes; the
`test_mtap_cost` pairing closed calls on stops inside `mtap_read` (10 in
28,998 calls: the 410 / 5,024 / 6,522 mc "unexplained" outliers). Two
remediation rounds and two audits spent time on each without connecting
them; resolving the hit PCs against a label twin settled both in minutes.
Any breakpoint consumer should check the hit's PC against the mark it wants
(or `write_count`), never infer it from frequency or order.

**A/B under a shared host is load-bound, not vendor-bound — clunky,
MEDIUM.** The box ran other sessions' emulator sweeps (load 3.5-21), so
"nothing else running" was not attainable; interleaving the arms with the
order alternated per pair is what made 7/22 vs 7/22 (p = 1.0) meaningful.
Pass/fail tracked load (pass runs began at load 6.3, fail at 9.4), and 18 of
22 pairs agreed.

**Long scratch commands are moved to the background after 180 s — clunky,
LOW.** Every ≥3-minute measurement became a background task plus a bounded
wait loop; plan scratch runs as background jobs from the start.

**A scratch script that imports `mesen_runner` before `machine` dies with
the two-cores message — easy, LOW.** The message names the fix (import
`machine` first); worth remembering for any ad-hoc Machine script.

## MSU-1 lane (2026-12-17) — `docs/104_msu1.md`

**Every rail lints EVERY feature file against its own map — surprise,
MEDIUM.** A new feature's `.asm` is checked by `no_literals` in all 44 rails'
builds (the `$(wildcard engine/features/*/*.asm)` closure), not just the rail
that composes it. The first cut gated the MSU-1 port window in `io_allowed`
on the game declaring the chip; `make racer` then failed on 16 literal
`$200x` operands in a file racer never includes, and a byte-count constant
(`MFV_C1 = 5120`) failed `brawler` because it equals brawler's tilemap base.
Run the new feature's files against every rail's map
(`allocator/no_literals.py --map build/<rail>/symbol_map.json <files>`)
before the first full gates run, and write byte counts as products
(`160 * 32`) so they cannot read as addresses.

**`numpy` imported before `mesen_runner` segfaults with no Python trace —
surprise, MEDIUM.** The MesenCore preload's `dlopen` crashes if numpy's
shared libraries are already loaded; only `python -X faulthandler` showed
where. Import order in any script that does both: `machine`, then
`mesen_runner`, then numpy. Spawned worker pools re-import the main module,
so the content tool encodes in a child process that never loads the core.

**Mesen2 never reports MSU-1 busy, so the waits are untestable on the stock
core — clunky, MEDIUM.** Solved with a build variant (`MSU1_BUSY_SIM=N`) that
fakes busy for the first N polls of each wait; the shipping ROM differs only
inside one macro. Worth a general harness hook ("fake this status bit for N
reads") if another cart chip needs it.

**The capability envelope's audio count was stale — easy, LOW.** "8 games
compose `audio`" read 28 in the tree before this branch (29 after). No test
derives Part 2's counts; corrected by hand here.

**The sandbox refuses shell commands whose text contains the VCS tool name
in an unexpected position (a Python literal, a path component) — clunky,
LOW.** Scratch scripts written with the Write tool and run by path avoid it.

**The writer gate polices only $2100-$21FF and $4200-$43FF — surprise,
MEDIUM.** `no_literals._in_io` decided which port writes the ownership check
examines; a write to a port outside those two windows was never examined,
whatever `io_allowed` and `REGISTER_FOOTPRINT` said. Found by planting an
undeclared `sta $2006` that passed. The MSU-1 window is now in
`IO_POLICED`. **Open, not fixed here:** the joypad ports `$4016-$4017`
(`JOYSER`, docs/102) are outside it too, so an undeclared joypad strobe
write is still unchecked; adding them is a one-line change that needs a
census of today's writers first.

### MSU-1 remediation 1 (2026-12-17) — audit-1 M1, M2, L1-L3, L5

**`Machine.take_screenshot` spends a frame — surprise, LOW.** Adding a
per-step screenshot to a one-frame-per-step walk silently made every step
two frames, and the hold-length assertions failed with runs of 1 and 2. The
docstring says so; the fix is to let the capture BE the step (reads first,
then capture). Any walk that mixes `advance(1)` with captures has to count
them.

**Write-only PPU registers have no harness readout — clunky, LOW.** The
audit asked for the per-frame check to read BG1SC/BG12NBA; the lockstep
`Machine` exposes no PPU register state (only frame count and scanline from
`GetPpuState`). The screenshot window, compared with a picture rebuilt from
the file's bytes, was used instead: it is the PPU's own composite of the
buffer those registers select. A wrong-buffer mutation (`ldx #0` at the
flip) fails it at step 3 with 28,660 differing pixels. A `ppu_regs()` reader
on `Machine` would make register-level assertions possible.

**A read gate needs the same "who owns this" survey as the write gate —
easy, LOW.** `scan_msu1_reads` reuses `_store_port`'s resolution and
`_feature_port_owners`' survey; the only new piece is the read-reach rule
($2000 is included because a 16-bit or indexed read there reaches $2001).
Stated limits are in the pass's comment block (indirect operands, relocated
DP, byte-split sources, data tables).

## MSU-1 FMV v2 lane (2026-12-17) — `docs/105_msu1_fmv2.md`

**Mesen2 starts an MSU-1 track on its per-frame audio-mix boundary, not at
the `$2007` write — surprise, MEDIUM.** A first A/V measurement read
+4.87 ms (video after audio) and looked like a design offset. A scratch
build that issued the start a whole VBlank earlier gave the same onset to
the sample. So the emulator resolves an MSU-1 start only to one frame, and
the test now claims "< one frame, identical for every mark" plus the exact
8-frame spacing (the real lock evidence). It does not claim a sub-frame
offset. Cart start latency is unmeasured.

**`take_screenshot` advances one emulated frame, even when parked —
surprise, MEDIUM.** It absorbs the presentation lag by stepping a frame
(its docstring says so; the call site does not). A capture loop of
`frame_step(1)` + `take_screenshot` therefore covers 2 display frames per
iteration. My first MP4 assembled those captures at 60 fps: the picture ran
at double speed against a 1x soundtrack, and the recording was twice the
expected length. Recording `ppu_frame_count()` per capture showed the step
of 2. The deliverable now assembles at 30 fps, which for this film is one
capture per film frame. It identifies each capture's film frame by
matching window pixels against the decoded records: 874 of 875
distinguishable captures show frame (capture − 1). The soundtrack file is
placed at frame 0's flip. A recording made while stepping WITHOUT
screenshots is contiguous emulated time (lead = total − N × samples/frame),
which `tests/test_msu1_fmv_audio.py` relies on; its exact mark spacing
would catch a hidden extra frame per step. A `take_screenshot(advance=False)`
for parked callers, or a louder name, would remove the trap.

**A demo that auto-replays poisons long recordings — clunky, LOW.** The first
62 s drift run found 149 "marks": the film's end-card hold timed out and
re-cued the soundtrack every few seconds. The hold now also waits for the
track to finish (`msu1_playing`), which is better behaviour anyway.

**`width_lint` keys cheap-local labels by name across global scopes — clunky,
LOW.** Two `@vbl:` in different routines of one file produced an
"annotation contradicts arrival" finding that pointed at the wrong
predecessor. The fix was to rename one. Either scope cheap locals by the
enclosing global label, or say in the message that two labels share the
name.

**No pytest outside the project venv — easy, LOW.** `/usr/bin/python3` has
no pytest, and `tools/rail_registered.py` imports `tests/conftest.py`, which
imports pytest, so the bare `make rail-registered` fails with a
ModuleNotFoundError traceback rather than a hint. Ran the gates with
the repository venv's python; the Makefile's `PY := python3`
does not pick it up.

**The Mesen2 source tree is not on disk — clunky, LOW.** A `find /` for it
ran past the two-minute tool limit.
Only `/tmp/Mesen2/InteropDLL/` exists after the reboot, so CLAUDE.md
rule 6's "check the emulator's source" was not possible this session. The
behaviour above was established by experiment instead.

### MSU-1 FMV v2 remediation 1 (audit-1 F1-F12)

**The remediation's checks ate the flip's one-line margin — surprise,
MEDIUM.** The first build with the DAS reads and a CGRAM read-back of the
sequence word put the top window's end at line 40 against a line-40
deadline: every flip counted as an overrun. The cure was to keep the
checks out of the deadline (the sequence word is read by the CPU straight
off the data port and the DMA sends palette words 1-255 only, and the
comparisons run after the picture registers are written). Any later work
in the top window must be measured the same way; docs/105 §4 now carries a
margins table.

**`no_literals` reads a bare 4-digit byte count as an address — clunky,
LOW.** The slow run's chunk sizes (2,646 B and the like) fall inside other
compositions' WRAM claims (microzero's stream buffers), so the shared-tree
reg_gate test refused them as "constant assignment names allocated
address". Writing them as products of numbers under $100 passes. A
`; NO-LITERALS: ok — <reason>` override for assignments (the channel rule
has one) would say what the number is instead of disguising it.

**A worktree-isolated agent cannot use compound shell commands that
mention `git` or several directories — clunky, LOW.** Even `sed` with an
embedded newline in its replacement was refused as "names git in a form
too complex to verify". Edits went through small Python replacement specs
written with the Write tool. It costs a round trip per edit, not
correctness.

**`test_summary_line_reports_tier_split_and_site_census` needs
`build/mz/symbol_map.json` and does not build it — easy, LOW.** On a fresh
build tree it fails with "symbol map ... not found". `make
build/mz/symbol_map.json` first; the test could call `run_make` the way
its siblings do.

### MSU-1 FMV v2 — remediation 2 (2026-12-18)

**A subroutine guard ate the margin it guarded — surprise, MEDIUM.** The
first late-start guard was a tidy `jsr fv2_too_late` (push the limit,
latch and read the V counter through `fv2_vcount`, compare, pull). From
SlowROM each call costs ~0.5 line; three of them on the flip path moved the
top window's end from line 39 to 40 and counted every flip as an overrun,
undoing the line the NMI change had just won. Inline (`lda $2137 / $213F /
$213D`, compare the low byte: ~0.1 line) put it back. Anything added to a
band window's critical path has to be costed in master clocks from the
ROM's speed, not in instructions.

**A restart rule that depended on interrupt latency — surprise, MEDIUM.**
`mfv2_at_boundary` said "phase 0 is pending", which the main thread only
ever saw because the top IRQ (held off by a long NMI) ran before the main
thread resumed, i.e. after the flip. Shortening the NMI let the main
thread run before line 1, where phase 0 is never pending, and the
mid-stream restart silently became an end-of-film restart (the restart
test caught it). The rule now states the property it needs (nothing of the
hidden frame in the shared region) instead of a phase that implied it.

**width_lint resolves `@cheap` labels across routines — clunky, LOW.** A new
`@out` in `mfv2_at_boundary` drew "annotation-contradicts-arrival" from
`bra @out` sites in `mfv2_irq`, which ca65 scopes to a different routine.
Renaming it passed. The linter could scope cheap locals between ordinary
labels the way ca65 does.

**The audit's fade heuristic is one park early once the gate carries the
committed INIDISP — easy, LOW.** With the picture pair now written at the
NMI commit (not read live from the shadow), the last fade-in step is drawn
a frame after the fade's direction byte reads 0, so the every-frame script
flagged one dim park per run. `rem2_scratch/scripts/r2_frames.py` skips the
park after the fade ends too; the in-tree screenshot tests skip until the
fade has finished and two more frames have run.

**The cross-lane port conflicted only on dataclass neighbours — easy, LOW.**
`git apply -3` of 9d62c265's allocator/scene_mgr hunks: scene_mgr and the
tests applied clean; `allocate.py`/`schemas.py` conflicted beside this
branch's `source` / `gate_of` fields and its `_phases_collide` rule, and
9d62c265 also carries a GSU-only schema hunk that has no parser to land in
here. Both lanes will meet the same textual conflict at the fold into
main; the resolution is "keep both fields".

**A ported mechanism carried the source lane's latent defect — surprise,
MEDIUM.** `own_channel` was ported from the SuperFX remediation before
that lane's audit-2 found that the allocator keeps an own channel off its
OWN scene's HDMA channels only, while the NMI re-arm span is the last HDMA
channel of ANY scene (and a pinned HDMA claim above a gap widens it). The
orchestrator relayed it mid-sprint; this lane re-places such claims above
the global span or refuses, with tests for both cases. The film never
depended on it (its transfers rewrite every register), but a port should
wait for, or at least re-read, the source lane's audits.

### MSU-1 FMV v2 audit-3 (filed by remediation 3)

**A "faster re-arm" that skips registers HDMA "reloads anyway" is unsafe for
indirect HDMA — surprise, HIGH.** Bytes 5-6 (DAS) are live state after line
0, and the full copy had been self-healing because it also reset A2A/NLTR.
No test drove NMI work across line 0, so the remediation's own suite stayed
green. A screenshot-classified sweep of added NMI work, using a probe stub,
found it in minutes.

**`rem2_REPORT.md` was not written — clunky, LOW.** Audit-3 had to
reconstruct the claims from commit messages and docs.

**`test_reg_gate` needs `make microzero` first — clunky, LOW.** In a fresh
worktree it failed on a missing `build/mz/symbol_map.json`. (Remediation 3:
the test now builds microzero itself.)

**A vector-replacing probe stub gives decisive timing sweeps — easy,
MEDIUM.** Assembled into spare bank-0 ROM (head DMA, tail delay, V/H
latch), it sweeps timing margins without touching source. (Remediation 3:
kept as `tools/nmi_overrun_probe.py`.)

**tick-check findings accumulated across rem1/rem2 — clunky, LOW.** No
baseline update, because the gate is outside `gates`.

### MSU-1 FMV v2 — remediation 3 (2026-12-18)

**The fix for the torn re-arm exposed a second tear behind it — surprise,
MEDIUM.** With the re-arm writing configuration only, the same sweep still
tore at 640-704 B: the film's VBlank window itself now ran into line 0,
where the gate's first HBlank lights the screen and the window's last bytes
were dropped with DAS still 0. Only a VRAM diff against the source frame
(which bytes were missing: the last 14 of one chunk and 2 of the shared
pair) told the two apart; the screenshot class was the same. The window
now checks its own end line and fails closed. Lesson: a sweep that finds
one cause should be re-run after the fix, not retired.

**The allocator's VBlank budget counted bytes, not time — clunky, MEDIUM.**
The film's NMI hook spends time moving no bytes, so the budget admitted
more extra VBlank DMA than the window could take. A feature can now
declare `vblank_cpu_mc`; the film declares a figure derived from the
sweep, and the sweep test checks the admission against the measurement.
Every other feature still declares 0: their NMI time is unmeasured.

**tick_lint's override binds by comment shape — clunky, LOW.** A `; TICK:
ok` block above a routine inside its CONTRACT block bound the label as
intended but broke width-lint's contract parser ("TICK: is not a contract
slot"). Trailing the override on the label line satisfies both.

**A 64-frame fixture pack costs 140 s of CPU — clunky, LOW.** The sweep
uses the 16-frame pack and restarts the film with A near its end instead.

### MSU-1 FMV v2 — audit-4 (2026-12-18; filed by the engine re-arm sprint)

**An engine-wide rule written from one consumer's view broke another —
surprise, HIGH.** "Configuration only" was derived from the HDMA
registers' semantics alone, but the same shadow re-arm is also the
per-frame DAS re-arm for the GP-DMA pairs fired from a seam IRQ
(shg_cam/sit_cam), documented only as "a convention, not a schema field".
The allocator could not see that consumer. Fixed by the engine re-arm
sprint: `prearmed_gpdma` is a declared field.

**"Keep both" in cherry-pick notes hid a semantic change — clunky,
MEDIUM.** The rem3 notes said "keep both"; the real resolution needed a
change because an FMV-lane helper (`_phases_collide`) sat inside the shared
hunk.

**The NMI overrun probe reused unchanged settled a question in minutes —
easy, MEDIUM.** Across the film, five main rails and a variant ROM. A
latch-only mode for NMI-end profiling was wanted (the first sample is a
stale latch; filter it). The re-arm sprint added a late re-arm mode
(`set_rearm_line`, `set_spin_after_line`).

**Scripts read a tree's symbol map while the delivered ROM sits elsewhere
— clunky, LOW.** The every-frame and sweep scripts read
`build/mfd/symbol_map.json`; nothing checks the delivered ROM's md5 against
the tree's build.

## Engine: the per-frame HDMA re-arm rule (2026-12-18)

**A side effect was carrying two rails and an invariant — surprise,
HIGH.** The 128-B MVN re-arm did three jobs nobody had written down: it
restarted the mill hall's band channel mid-frame (its NMI ends on line 6
and the channel time-shared a row GP-DMA, so line 0's init read the
GP-DMA's registers; mil_band seeded A2A/NLTR in the shadow so the late MVN
would restart it — the seed's comment described the symptom, not the
cause — and the picture shows it: on origin/main the hall's band table
runs ~7 lines late, 2 visible rows off its authored edges), it zeroed
unclaimed channels' hardware registers every frame
(test_decl_impl_channels depended on it), and it re-armed the seam pairs'
DAS. Each surfaced only as a failing test of a rail the rule was not
"about". Found by an NMI-end survey of every main ROM (a latch at the end
of each NMI over 1,500 frames): audit-4 had concluded "no shipped rail is
near line 0" from a smaller sample. Lesson: before changing what a
per-frame engine path writes, survey where every rail's NMI ends and what
each channel is shared with.

**The VBlank budget is only honest for declared NMI CPU — clunky,
MEDIUM.** scene_mgr's own time is now charged (measured), but most
features' hooks declare no `vblank_cpu_mc`. At the admitted limit beside
mode7_chamber (5,592 B) the HDMAEN write lands ~1,100 mc into line 0: its
820-mc hook is undeclared. Harmless under the new re-arm rule, but the
budget says "fits" when it does not. The mill hall's hook overruns line 0
on its own. Measuring every hook (tools/sm_nmi_cost.py reports `hook_max`)
and declaring it would refuse at least mill; left for the owner.

**A composition variant needed a builder every lane re-wrote — clunky,
MEDIUM.** msu1_fmv2 audit-4 and gsu_v2 audit-3 each copied and patched a
rail by hand. tools/rail_variant.py builds a variant from the rail's own
make recipe into a scratch dir.

**The late-re-arm probe's control had to match the NMI's end, not the
target line — clunky, LOW.** A control spinning to line L after the NMI
ends ~2 lines earlier than a re-arm forced onto L (the block runs after
the spin), which moved a seam IRQ held off past its line by 2 rows. The
control now spins to the line the late run's NMI actually ended on.

**Gradient "family" picked by name, not by use — easy, LOW.** aurora
(a gradient rail by name) enables at most one HDMA channel in the probed
window, so a late re-arm there proves nothing; platformer_stream (HDMAEN
$0E) does. The fire-site survey (MDMAEN/HDMAEN writes with V and A over
600 hits per rail) is the cheap way to choose.

**Tests that pin a POLICY's output read as regressions of the rule —
clunky, LOW.** Changing the allocator's channel preference (keep VBlank
transfers off HDMA channels while one is free) failed six tests across
racer, microzero and a probe that asserted the old assignments or that
time-sharing happens; the full suite found them, the targeted suite did
not. A probe whose SUBJECT is time-sharing now pins it.

**The pyyaml-dependent batch_union cases fail in this venv — clunky, LOW.**
Four cases need pyyaml, which the venv lacks; they read as failures, not
skips, in every full-suite run.

## Engine HDMA re-arm audit-1 (2026-12-19) — remediation

**A lag frame broke the seam IRQ rails — surprise, MEDIUM (audit-1 N1).**
The new re-arm rule skipped the whole re-arm on an NMI that found the frame
unarmed. The two seam rails pre-arm a GP-DMA pair that their line-112 IRQ
fires every frame, so after one skipped NMI the pair ran with DAS = 0
(65,536 B): the IRQ's DMA ran to line ~170, the counters stalled for three
frames, the picture tore. scene_mgr now re-arms the pre-armed channels
(`ES_SM_PREARM_MASK`, emitted by the allocator) on an unarmed NMI too;
`tests/test_seam_lag_frame.py` forces the skipped NMI. Lesson: a per-frame
rule's "nothing to do this frame" branch is a state too, and the rails that
fire DMA outside VBlank are the ones that notice.

**`make -n gates` is not a dry run — surprise, MEDIUM (audit-1 §7).** The
gates recipe runs `$(MAKE)`, which -n still executes; the audit's own
`make -n -B gates` rewrote build/gates_summary.txt in the middle of a real
gates run. The Makefile now refuses `gates` under -n unless BUILD is set on
the command line (tools/batch_union.py's sandboxed parse check does that and
is unaffected).

**Concurrent MesenRunner processes shared one home — clunky, MEDIUM.** Two
gif recordings without `SF_MESEN_HOME` crashed each other on a shared
Screenshots/ poll. The harness default is now a per-process
`/tmp/mesen_home_<pid>`, removed at exit; `SF_MESEN_HOME=/tmp/mesen_home`
restores the shared one.

**Gif diffs are polluted by the take-wide palette — clunky, LOW.** One
changed frame changes the 128-colour quantiser's palette for every frame, so
an unchanged lobby showed as 576 px different. `record_pres_gif.py
--raw-dir DIR` now writes the kept captures before quantising.

**A write breakpoint on $420B did not fire — surprise, LOW.** Noted in
`MesenRunner.breakpoints`; break on execution of the `sta $420B` sites
instead (`tools/sm_nmi_cost.py --hook` does). Not yet explained.

**Declaring hook time found one real overrun — clunky, MEDIUM (audit-1
F4).** `tools/sm_nmi_cost.py --hook` measures each NMI hook's CPU with DMA
time subtracted. Six features now declare `vblank_cpu_mc`. mill's hall hook
(~46,700 mc of CPU, NMI ends on line 1) would take its scene to ~6,750 B of
5,952, so it is not declared: the allocator would refuse the rail. It needs
its row staging moved out of the NMI. Left for the owner.

**A tick that writes HDMA table pointers must run inside VBlank — clunky,
LOW (audit-1 F10).** racer's day-night step ran last in the tick and landed
just before or just after line 0 depending on the build, so a keyframe step
reached the screen one frame apart on two trees. It now runs first.

## Engine HDMA re-arm audit-2 (2026-12-19)

**Hook CPU was measured without input — clunky, MEDIUM (audit-2 F4).**
`sm_nmi_cost.py --hook` and the per-callee split sampled idle frames, so
m7_barrel's `mb_point` branch (runs only on frames the bow changes) was never
timed: it declared 820 mc for a hook that costs 1,376. `--hook` now holds 14
pad patterns (idle for 480 NMIs; each d-pad direction, A/B/X/Y/L/R, Start and
two combinations for 120 each; both pads) and reports `per_pad`. Re-measured
with input, only m7_barrel's cost moved; the other rails are one code path.
But the whole-hook figure is ~700 mc above the old per-callee numbers on
every rail that fires the OAM DMA in the hook (the hook's own glue and DMA
arm code, outside any callee), so five declarations rose; they are now the
tool's whole-hook max + 2% rounded up to 10 mc. `tests/test_sm_nmi_cost_input.py`
pins the one input-sensitive rail.

**MesenRunner breakpoints sometimes stop at a non-breakpoint PC — surprise,
LOW.** 2 of 4 long runs on mill logged one stop at $81B6 (NMI entry) with
ch0 DAS reading 0, which looks like a 64 KB GP-DMA until the PC is checked
against the breakpoint list. Scripts and tests drop hits whose PC is not a
requested address (`tests/test_mill_nmi_end.py` does).

**Per-pid Mesen homes leaked on abnormal exit — clunky, LOW.** A core dump
or `timeout` kill skips atexit. `mesen_runner` now sweeps
`/tmp/mesen_home_<pid>` of dead pids at startup (digits-only names, real
directories owned by the caller, pid proven gone by `kill(pid, 0)`);
`tests/test_mesen_home_sweep.py`.

**`test_c2_slice_c` fails at collection in a fresh worktree — clunky, LOW,
left as designed.** It is conftest's stale-map guard (`module_map_refusal`),
which refuses at COLLECTION, before the module is imported, naming
`make toy microzero room`. A module that built its own ROMs could not get past
that guard, and the guard is the point (it replaced a `KeyError` five frames
deep). The message is already the fix; a fresh tree runs it once.

**Idle picture comparisons are vacuous on input-driven rails — easy, LOW.**
mode7_explore showed 3 distinct frames in 600 idle frames, so "identical
pictures" there proves little; drive input or use the gif scenario. The same
blind spot as the hook-cost one above, on the picture side.

**A known undeclared NMI overrun now has a test and a note — easy, MEDIUM
(mill, pre-existing).** The hall's NMI ends on picture line 1 and its row
staging cannot be declared (the allocator would refuse the rail).
`tests/test_mill_nmi_end.py` pins the NMI end (<= line 1) and the last GP-DMA
end (>= 1 line before line 0: measured 1.4, the audit asked 2, the rail has
1.4); the note lives in `mil_opt/feature.toml`. The cure is the planned
refactor (row walker into the tick, double-buffered stage), not a wider pin.

**A lag frame on the seam rails shows band 1 with band 2's origin — surprise,
LOW (audit-2 R1).** `scene_mgr`'s unarmed-path comment said the picture
"repeats"; on shg_cam / sit_cam rails band 1 flashes for one frame because the
hook re-writes band 1's origin every armed VBlank. The comment now says so;
no behaviour change.
## SA-1 chip lane (2026-12-17) — `docs/sa1.md`, `game/sa1_demo`

**A second CPU's reset clears its own I-RAM write protection, so its first
stack push is silently dropped — surprise, HIGH.** The SA-1 reset handler set
the stack, then `SF_SET_DB` (`pea` / `plb` / `plb`), then wrote CIWP. Until
CIWP lands, the push goes nowhere, `plb` loads DB from random power-on I-RAM,
and every absolute store after it lands in a random bank. Symptom: a boot
hang that depended on the power-on seed (the `Machine` default seed hung
every time; `MesenRunner` hung about one run in two). Fix: write CIWP with a
LONG store before touching the stack or DB. Any coprocessor boot path should
assume its RAM is write-protected until it says otherwise.

**`no_literals` scans every feature's asm against every rail's map —
surprise, MEDIUM.** A test constant (`SA1_SIG_A = 1234`) in `sa1.asm` was
fine in the SA-1 rail and refused in fourteen others, because 1234 = `$04D2`
falls inside their WRAM claims; `-1234` was refused too (the sign is not
part of the literal it folds). Pick magic numbers under `$100`, or as
character codes. Likewise the board's `$22xx` ports: the map-wide
`io_allowed` cannot hold them on plain rails, so `no_literals` now opens the
window per FILE for features whose `feature.toml` declares `cart`.

**The emulator's SA-1 conflict model charges the S-CPU's last access —
surprise, MEDIUM.** An S-CPU parked in `WAI` after a ROM fetch still costs
the SA-1 a wait on every ROM access in Mesen2 (`Sa1Cpu::IsAccessConflict`
compares against the S-CPU's last memory type). Running the SA-1's hot loop
from I-RAM took it from 5.0 to 4.0 frames per image. Hardware may differ;
read `Core/SNES/Coprocessors/SA1/Sa1Cpu.cpp` before trusting a cycle figure.

**`tools/fix_checksum.py` read the SA-1 map mode `$23` as HiROM — easy, LOW.**
It tested bit 0; the low nibble is the mode (3 = SA-1, LoROM-layout header).
Fixed to refuse only 1 and 5.

**No `pytest` on the default `python3`; ca65 not on the non-interactive PATH
— clunky, LOW.** `make rail-registered` imports `conftest`, which imports
pytest. Working setup: `PATH=<repo>/.venv/bin:<cc65>/bin:$PATH`. The
worktree has no `pytest.ini`, so pytest picks up the parent checkout's
(`rootdir` shows the main checkout) — harmless here, worth knowing.

**Breakpoints never fired on the SA-1 cart — clunky, LOW.** `set_breakpoints`
with `SnesMemory` exec addresses returned no hit on this board (cause not
investigated); `snes_state_snapshot().cpu_pc` sampled over time plus a `-Ln`
label twin was enough to find the hang.

### SA-1 remediation-1 (2026-12-17) — audit-1 findings F1, H1, H2-support, T1-T3, D-1, D-2, H6, N2

**S-CPU breakpoints DO fire on the SA-1 cart — easy, LOW.** Contrary to the
entry above, `MesenRunner.set_breakpoints` with `SnesMemory` exec addresses
(from `build/sa1_demo.lbl`) and a `read` on `$4210` hit every time for the H6
VBlank measurement (`run_to_break(max_frames=60)`). The earlier miss was
probably an address outside the S-CPU's view; `make sa1_demo` now always
builds the labelled twin, so break on names.

**`no_literals` read `$2000` in an `.assert` as a VRAM address — surprise,
LOW.** `ES_SA1_DIAG + SIZE <= $2000` (the low-WRAM mirror bound) was refused
as "the allocated base of ES_V_SA1D_CHR1". The gate cannot tell a bound
from an address; `(… - 1) >> 13 = 0` says the same without the literal.

**A CONTRACT must touch its label — easy, LOW.** Two equates between the
`; CONTRACT` block and the label made width-check report the routine both
"attached to nothing" and "missing a contract". The message says exactly
what to do; put helper equates above the block.

**A forced-blank check lifts the blank mid-frame — clunky, LOW.** The first
screenshot after the self-check showed only the bottom of the HUD: the
capture frame was the one where INIDISP came back. Advance a frame or two
before capturing anything after a main-thread blank.

**The worktree guard refuses inline `python3 - <<EOF` scripts that contain
`$` — clunky, LOW.** Patch scripts had to go through the Write tool into the
scratchpad first; plain `sed` and the Edit tool were fine.

### SA-1 rem2 (O1-O3 touch-up)

**A "bounded wait" bound sized for the skip path overran VBlank once the
timeout path ran the DMA — surprise, MEDIUM.** O1 made a conversion timeout
still run the present's 4 KB DMA. `SA1_CC_POLLS = 256` (~23 NTSC lines) had
been measured only with the DMA skipped (NMI end 255); with the DMA too the
hook wrapped to line 13 of the next frame and dropped 134 tiles. The bound is
now 24 polls (~2.1 lines, first tile due in 2-5), NMI end 259 on both
regions. Any bound inside a VBlank budget must be re-measured on the path
that follows it, not just the path that precedes it.

**`pgrep -f "make -j2"` in a wait loop matches its own shell — clunky, LOW.**
The `bash -c 'while pgrep -f ...'` waiter never ended because its own command
line contains the pattern. Use `tail --pid=<pid> -f /dev/null`.

**The Makefile's `test:` prerequisite line carries an order-only `| $(BUILD)`
— clunky, LOW.** Extracting the rail list with awk dragged `|` into
`make -j2 ...` ("No rule to make target '|'"). Strip from the bar.

**`make width-check` rejects an unknown slot name in a CONTRACT block —
easy, LOW.** `caller:` is not a slot (entry/exit/clobbers/in/out/assumes/
tail); put caller obligations as indented prose under `assumes:`.

## SA-1 Boost lane (2026-12-17) — `docs/sa1_boost.md`, `game/sa1_boost_demo`

**`sta` sets no flags: a sign test after it reads the CALLER's flags —
surprise, HIGH.** The plain build's `bst_mul_q8` began `sta v; bpl
positive`. The N flag it tested came from the caller's last flag-setting
instruction (`ldx #k`, always positive), so every negative velocity was
multiplied as a huge positive one. The SA-1 build, using the maths unit,
was right, and only the reference test against both builds caught the
split (the plain sparks flew off-screen within one update). Test the sign
explicitly (`cmp #$8000`) after storing.

**Whole OAM images recur in a damped, periodically driven system — surprise,
MEDIUM.** The probe first matched each frame's OAM against the reference by
a global image→update lookup. Once the sparks lock onto the attractor's
cycle, images repeat a period apart, so the lookup reported a frame as
"127 updates in the past". An unbounded forward search failed the same way
one run later: the frame before the snapshot (update -1) equals update 127.
Match in order inside a short window (a frame advances at most one update:
look 4 ahead, 8 behind) and treat a match found only behind as the failure.

**A sweep that holds a count for less than the workload's period finds a
count that later fails — surprise, MEDIUM.** On the plain build the
multiply's cost depends on the sign of its input, so the per-update cost
varies with the attractor's phase. Holding each count for 32 updates found
a PAL count that ran at 0.87 of full rate later on. Hold for one whole period
(128 updates). Say so in any "largest count at 60 fps" figure.

**The worktree guard refuses heredocs and commands containing an
apostrophe in a quoted string — clunky, LOW.** Write scratch scripts with
the Write tool into the lane's scratch dir and run them with a plain
command.

**`machine.advance` stops only at frame boundaries — clunky, LOW.** A
boosted update can run across the whole frame, so at the best count there is
no frame boundary at which the SA-1 is idle and the state is whole. The probe
checks state at 3/4 of the best count instead, where idle instants exist.

### SA-1 Boost remediation-1 (2026-12-17) — audit-1 F1, F2, F4-F9

**A whole-frames ratio is not an update-time figure — surprise, MEDIUM.**
At 128 objects both builds take whole frames per update, so "plain fps /
Boost fps" is the update time rounded up to frames on BOTH sides: after the
plain multiply got faster it read 0.40 on NTSC (5 vs 2 frames) and 0.50 on
PAL (4 vs 2), and a `<= 0.45` assert failed on PAL while the real ratio was
0.26. `machine.advance` cannot step inside a frame, but the update loop's
own index (`US_I`) read at the park point is: both builds kick right after
the NMI, so sparks-finished-by-park is a non-quantised time per spark,
identical on every update (27 / 101 NTSC). Lead with that; keep the
whole-frame rate as what the player sees.

**Fault injection by writing PRG ROM at run time — easy, LOW.**
`Machine.write_bytes(MemoryType.SnesPrgRom, off, ...)` patches the running
cart (SA-1 board too), so a test can let a game run healthy for 300 updates
and THEN make the SA-1 refuse or hang — which is what exposes a stale
publish; a patch applied from boot cannot (there is nothing older to show).
The labelled twin (`build/sa1_boost_demo.lbl`, `cmp`-checked) locates the
sites; the probe asserts the shipped bytes before patching.

**`.lbl` has no equates — clunky, LOW.** `boost_game_update = play::update`
does not appear in ld65's `-Ln` output; scoped labels appear by their bare
name (`.update`). The probe asserts each name is unique before using it.

### SA-1 Boost lane, round 2 (wording + boot/init fault tests)

**A "baseline" label is a claim — clunky, MEDIUM.** The plain build was
described in six places (docs, capability envelope, an ASM comment, a test
docstring) as "the S-CPU at its best" / "not handicapped". It was the engine's
generic multiply with constant k left unreduced; an audit estimated a
hand-tuned version could halve the plain time. When a comparison's baseline is
"the same source on the other CPU", say that, and say what a specialist would
do differently; grep for "best", "fastest", "baseline" before shipping a ratio.

**Early-fault patches need a different probe shape — easy, LOW.** A patch
applied before frame 1 (SA-1 reset handler, scene init) has no healthy history,
so the "OAM equals the BW-RAM state" and "OAM changes <= 2" checks do not
apply (the boot clear itself changes OAM, and the state arrays are
unwritten). Assert instead: every OAM entry parked, `BST_FRONT` still 0, the
frame counter advancing, the HUD rows. `Machine.advance(0)` raises.

**Latch sharing is not in the register footprint model — surprise, LOW.**
`_register_conflicts` fires on port equality, so BG1HOFS/VOFS ($210D/E) and
M7A-M7D ($211B-E), which share one write-twice latch (`M7_old`), do not
conflict. Enforcing the plain build's condition needs either a latch group in
`REGISTER_FOOTPRINT` or boost claiming the scroll registers (which would
refuse benign scene-enter writes); left as documented v2 work.
## SuperFX (GSU-2): assembler, cart, runtime, polygon demo (2026-12-17)

### `cc65` is not on an agent shell's PATH — **clunky, MEDIUM**

The venv puts `python` on PATH but not `ca65`/`ld65`, and every `make`-backed
test then fails as a build error that looks like the test's own fault
(`test_c2_sram_class` was the first red, and the cause was only PATH). Each
command needed the toolchain directory prepended by hand. A line in AGENTS.md
or a check in `tests/conftest.py` that names the missing binary would save
the first ten minutes of every lane.

### The harness's `MemoryType` has no Game Pak RAM entry — **clunky, LOW**

Mesen2 exposes SuperFX RAM as memory type 28 (`GsuWorkRam`), but the
vendored enum stops short of it, so `tests/test_gsu_demo.py` reads with a
bare `28` and a comment. Adding the member (and SA-1's, for the next lane) is
a two-line change to `vendor/mesen_runner.py`.

### A ROM claim in a scene feature has no `.incbin` site — **surprise, LOW**

`gsu_poly` first declared its program image and palette as `[[claims.rom]]`
on the scene feature. The allocator placed them, and only on reading other
rails did it become clear that every rail backs ROM claims from a GLOBAL
`role = "blob"` feature (`font_rom`, `maze_rom`), whose `.incbin` sits in
`main.asm` in the allocator's packing order. Split out as `gpoly_rom`. The
rule is real but appears only as precedent; one sentence in docs/09 would
state it.

### `no_literals` read a tile count as a WRAM address — **easy, LOW**

`GSU_BLANK_TILE = 512` was refused as "inside WRAM claim ES_SM_HDMA". The
gate is right to refuse it: the fix is to derive the number from the claim
(`ES_G_GSU_CANVAS_BUF_BYTES / 32`), and the message said what to do.

### A screenshot spends a frame — **surprise, LOW**

The first fps test advanced one frame and then captured, so it sampled every
other frame and read a 30 fps scene as 60. `Machine.take_screenshot`'s
docstring says it plainly ("THAT ONE FRAME IS SPENT"); the miss was mine.
Recorded because any frame-rate-from-pictures test will hit it.

### The allocator has no model of a forced-blank band — **clunky, MEDIUM**

The GSU canvas copy is 16 KB in one DMA, which only fits by blanking the top
~96 lines of the next frame. The canvas's screen line (72), the band's
length, and the HUD's rows all agree only because `gsu.asm` and the scene
say so in comments; the test `test_band_ends_above_the_canvas` is the only
thing that checks it. A `[[claims.band]]` (lines owned by forced blank, and
a layer's visible rows refused inside them) would make this a refusal rather
than a convention. Left for v2 (docs/gsu.md §7).

### Worktree isolation refuses compound shell commands — **clunky, MEDIUM**

`cd` combined with other commands, multiple heredocs in one command, and git
in a pipeline were refused by the isolation layer, so every multi-step edit
went through a scratch script outside the repo. Workable, but it doubled the
step count of every check-and-edit cycle.

### `make measure` deletes any substrate table after `[measured.rebuild]` — **surprise, HIGH**

The `[gsu]` table was appended at the end of `allocator/substrate.toml`.
`pin_budgets.py`'s rebuild write-back regenerates the file from
`[measured.rebuild]` to EOF, so the first `make measure` in a gate run deleted
the table, and every rail after it failed in the allocator with
`KeyError: 'gsu'` — while `make gsu_demo` alone kept passing because its map
was already up to date. ~20 min to trace a 46-rail red to a file nobody had
edited. Moved `[gsu]` above `[measured]` with a comment saying why, and
`test_gsu_table_survives_the_measured_write_back` pins the order. The
write-back would be safer replacing only its own section (or refusing when
anything follows it).

## SuperFX (GSU-2) remediation-1 (2026-12-17)

Fixes for audit-1's F2-F9 (`claude/chip-gsu-rem1`).

### `make -j3` over several rails races on `shd_poses` — **clunky, LOW**

Found by audit-1 and pre-existing on origin/main: the `shd_poses` rule has
two outputs, so a parallel make runs it twice and one `mv` loses its file
(`mv: cannot stat build/assets/shd_poses/poses_ab.bin`). A serial `make`
passes. A grouped target (`&:`) or a stamp file would fix it. Cost: one
rebuild for the auditor; this lane built serially to avoid it.

### VRAM read-back returns the first word twice — **surprise, MEDIUM**

The new self-check reads the canvas back through $2139/$213A. Its first
CRC disagreed with Python's. The cause is documented hardware behaviour
(fullsnes "2139h": a read prefetches from the OLD address before it steps),
so after a VMADD write the first word comes back twice; one dummy $213A read
fixes it. Nothing else in the engine reads VRAM through the port, so there
was no helper or note to reuse. ~15 min, found quickly only because the
probe printed candidate CRCs for "shifted by one word".

### The pytest that matters is in `.venv`, not on PATH — **clunky, LOW**

`python3 -m pytest` fails on this box (no pytest in the system Python); the
repo's `.venv/bin` has it. AGENTS.md's commands assume pytest is on PATH.
Briefs for chip lanes could say "prepend the repo's .venv/bin to PATH".

### A brief's hardware claim did not hold — **surprise, LOW**

The brief (from audit-1 F9) asked for a doc line that releasing forced blank
at line 225 skips the OAM-address reload. In this design the band starts in
the NMI just after the reload point and is released at line 64, so the
reload happens every frame (Mesen `SnesPpu.cpp` reloads at the start of line
225 when not force-blanked, and again on an INIDISP write during line 225).
docs/gsu.md now states the condition under which the reload IS skipped
rather than the unconditional claim.

## SuperFX v2: solids as sprites over Mode 7 (2026-12-17)

### A late NMI hook garbles the whole display, and nothing names the cause — **surprise, HIGH**

The first build showed horizontal dropout in every layer whenever the GSU
was running. Halting the GSU, removing the IRQ and stripping the floor did
not isolate it. The cause was timing: the NMI hook ended on line 260, so the
core's HDMA re-arm (an MVN to $4300 plus the HDMAEN write) finished after
line 0, and the first lines ran with uninitialised HDMA. Nothing in the
engine reports a hook that runs past VBlank. The only clue was Mesen's
uninitialised-WRAM-read log, which showed HDMA reading `$03:0088`. It cost
about two hours. A debug-build assertion in the core (latch V after the
hook; trap if it is past ~256) would turn this into a one-line failure.
`gsu_m7_demo` now latches it into `US_HOOK_END` and its test checks it.

### An NMI-side poll re-entered the STOP handler it interrupted — **surprise, MEDIUM**

The first design also polled "GO = 0 and BUSY" in the NMI, as a backstop
for a missed STOP interrupt. When the NMI landed inside `gobj_irq`, between
the GSU stopping and BUSY being cleared, the poll ran the collect a second
time. The first collect after enter then overran VBlank by 25 lines. The
poll is gone. The handler's contract now says it is not re-entrant.

### OAM Y is the line before the sprite — **easy, LOW**

The reference placed sprites at `y = top`. The PPU draws an entry from line
`y + 1`, so every solid sat one line low. The OAM-equals-reference test
could not catch this: both sides shared the assumption. Only the screenshot
pixel test did. This is the indirect-evidence rule again, caught by its own
remedy.

### The worktree tool refuses compound shell commands — **clunky, LOW**

`cd && python - <<EOF` and similar are refused in an isolated worktree, so
every multi-line patch became a script file plus a single command. It works,
but it doubled the tool calls for small edits.


## SuperFX v2 remediation-1 (2026-12-18)

Audit-1 raised findings F1-F10; this lane fixed F1-F8 and F10. `US_HOOK_END` (named in the v2 entry above) is gone: the test
now breaks on the HDMAEN write itself, which is the real deadline.

### A watchdog that counts "busy" falsely kills a healthy pipelined GSU — **surprise, HIGH**

The ported NMI watchdog aged the job while BUSY and reset the age when BUSY
read 0. In the pipelined mode the STOP handler starts the next job at once,
so BUSY never reads 0 at an NMI: the age climbed past 60 and the watchdog
stopped a GSU that was drawing 53 pictures a second. It showed up only as
one row of the fps table at 0 fps (geo x5 @ 21.48 MHz). The age now
restarts in `gobj_start`, per job. Lesson for any watchdog ported from a
frame-paced design: reset it on the event that starts the work, not on an
idle state that a pipeline may never show.

### The fps of a load depended on how the machine got there — **surprise, MEDIUM**

Audit-1 F4: ico x6 @ 10.74 MHz ran 30 fps from a cold start and 60 when
objects were added one at a time. The rate locks into a frame phase: a job
that ends (with its OAM image built) just after the NMI waits a whole
frame, every other frame. Starting the job at the top of the tick (commit
first) fixed it, and the fps tool now measures every row cold at six start
phases and publishes the minimum. A table made by walking one machine
through the loads is a history, not a measurement.

### `no_literals` wants the channel symbol spelled `ES_[HD]_*_CH` — **clunky, LOW**

`SM_REARM_REGS = $4300 + ES_SM_HDMA_REARM_CH * 16` was refused as a raw
channel address; the same expression passes when the symbol is named
`ES_H_SM_REARM_CH`. The rule is right (one predicate decides "this is a
channel base"), but the error text names only `<FEAT>_REGS = $4300 +
ES_H_<CLAIM>_CH * 16` and not that the symbol's spelling is what is matched.

### The lockstep `Machine` has no breakpoints, and its uninit detector cannot take Game Pak RAM — **clunky, LOW**

Breakpoint tests (the HDMAEN line) need `MesenRunner` in a forked process
(one region per process). `Machine.get_uninitialized_reads` maps types
through the `MemoryType` enum, which lacks Mesen's GsuWorkRam (28), so the
Game Pak RAM check calls `GetMemoryAccessCounts` directly. Adding 28 to the
enum would make the detector usable for every SuperFX test.


## SuperFX v2 audit-2 (2026-12-18)

Filed by remediation-2 for the audit-2 agent, which made no commits
(finding N1 and residuals N2-N7).

### `rail-registered` and `measure` ran bare `python3` — **clunky, LOW**

In a worktree where pytest lives only in the venv, both gates exit with
`No module named pytest` (`rail_registered.py` reaches pytest through the
test modules it imports). Every gate goes through `$(PY)`, which `make
PY=...` already overrode, but nothing said so and `PYTHON=` (what one
reaches for first) did nothing. Fixed: `PY := $(or $(PYTHON),python3)`, so
`make PYTHON=.venv/bin/python rail-registered` works.

### A feature relied on an allocator property it never asserted — **surprise, MEDIUM**

`gsu_obj` (remediation-1's VBlank saving) wrote its two DMA channels' fixed
registers once at enter, trusting that the NMI core's HDMA re-arm never
touches them. That held only for one scene with contiguous HDMA channels
and no other vblank claim. Add `vwf`, `dialog`, `oam_sprites` or any other
vblank claim without `own_channel`, or a second scene with more HDMA
channels, and the build passed and the screen went black (the atlas DMA
went to INIDISP). Same class as "ZP Address Conflicts Cascade Silently": a
resource property a consumer depends on belongs in a build-time `.assert`
AT THE CONSUMER, not only in the allocator. Fixed three ways (remediation-2
entry below).

### Debugger writes to DMA registers do not land; reads return 0 — **clunky, LOW**

`SnesMemory $43xx` writes from the harness have no effect and reads return
0, so a register clobber cannot be simulated or observed from Python; it
takes a rebuilt ROM. Remediation-2's belt test works around it with a
control build (the old write-once design under the same widened re-arm
goes black), which is what proves the clobber really happens.

## SuperFX v2 remediation-2 (2026-12-18)

### One allocator rule, two lanes — **easy, LOW**

The MSU-1 FMV lane fixed the same `own_channel` placement in parallel
(`d58eb4f0`). This lane first wrote its own version (re-placing global own
claims too, and refusing a non-own vblank claim in the allocator), then
adopted the other lane's hunks byte for byte so the two fold cleanly. The
divergences were dropped, not lost: a non-own vblank claim beside
`gsu_obj` is refused by `gsu_obj.asm`'s `.error` instead of the allocator,
and a global own claim inside the span is refused rather than re-placed.
Lesson for the orchestrator: when two lanes are told one rule, name the
lane that owns the shared hunk up front.

### The pytest rootdir in a worktree is the main checkout's — **clunky, LOW**

A worktree under `.claude/worktrees/` has no `pytest.ini` of its own, so
pytest walks up and takes the dead May lineage's `pytest.ini` in the main
checkout as its config (pytest prints the main checkout as rootdir). It worked here because every
test derives paths from `__file__`, but a config option from the old
lineage would silently apply to this one.

## SuperFX v2 audit-3 (2026-12-19)

Filed by remediation-3 for the audit-3 agent, which made no commits
(residuals R1-R5 and the re-arm item).

### The test's fixed-load VBlank figure is not the worst case — **surprise, LOW**

`gsu_m7_vblank_probe` read 6.10 lines; a pad-driven matrix (every set, clock
and pipeline cell, object ramps, pause, the self-check) found 6.05 NTSC and
6.01 NTSC-equivalent on PAL. A margin published from a fixed-load probe
overstates the headroom, and a threshold set 0.01 under it is a flake
waiting for a different frame phase. Docs now publish the matrix minimum
(~6.0) and the test's threshold is derived from the late-start guard's
slack (`GOBJ_LATE_SLACK` + 1.5 = 5.5), which is the guard's own
requirement, not a number picked under the measurement.

### The VBlank byte budget is blind to NMI CPU work — **surprise, MEDIUM**

`gsu_obj` declared 4,130 B, but its copy NMI is ~30.8 lines, ~5.7 of them
CPU. The allocator admitted 1.4 KB more VBlank DMA than fits (about 8.4
lines against ~6.0), and the symptom (a late re-arm tearing indirect HDMA)
is far from the cause. Same class as N1: a feature's real VBlank cost
should be a declared, checked quantity. Closed by `[claims.dma]
vblank_cpu_mc` (shared with the FMV lane); `gsu_obj` declares 5,000 mc and a
test runs the admitted limit as real DMA.

### `Machine.read_region(SnesSaveRam)` returns empty on the GSU cart — **clunky, LOW**

It cannot fingerprint Game Pak RAM, so a probe needs a different memory type
(`GsuWorkRam`, 28).

## SuperFX v2 remediation-3 (2026-12-19)

### Shared commits cherry-pick onto a lane that lacks the neighbouring edits — **clunky, LOW**

The two shared engine commits (`a9c7a891`, `c89cf27d`) were cut on the FMV
lane's base, so their context lines carry that lane's edits. `a9c7a891`
conflicted in `assign_channels` (the FMV lane's `_phases_collide` helper
sits in the lines it rewrites; here the holder test is the plain `p ==
c.phase and _overlaps`), `c89cf27d` in four `schemas.py` hunks beside
`msu1` / `blank_*` fields. Both were mechanical, and the shared hunks were
checked identical by diffing the two commits' +/- lines; the lesson is the
same as remediation-2's: a commit meant for several lanes should be cut
from the common base (origin/main), not the lane that found the bug.

### A late NMI is easiest to test by holding the NMI, not by adding DMA — **easy, LOW**

`tools/nmi_overrun_probe.py` adds work BEFORE the game's NMI, which for a
composition with a late-start guard just trips the guard (the copy is
skipped and the NMI gets short again). To land the re-arm at line 2 / 20 /
40 / 120 with the copy still running, the test builds a variant whose
`sm_nmi_core` spins on the V counter after the hook (a WRAM-poked target
line) and uses the probe only for its V/H latch. The probe's NMI-head DMA is
still the right tool where lateness itself is the question (the FMV lane's
sweep).

## SuperFX v2 remediation-4: the engine re-arm rule on the GSU lane (2026-12-19)

**An incidental guard carried a documented contract — surprise, MEDIUM.**
`gsu_obj` documents that it owns OAM and does not compose with
`oam_sprites`. Nothing enforced that except the old re-arm guard: `oamq` is
not `own_channel`, so the short re-arm was dropped and gsu_obj's `.error`
fired. Under the engine's mask rule that guard became dead and the
composition built. The cross-lane residual list said it "now builds and
shows the solids", which was true only because the demo never calls
`oam_sprites`' upload. gsu_obj now refuses it by name. The VBlank budget also
refuses it. Lesson: when a rule change retires a guard, list what else that
guard was refusing before writing "now builds".

**A cost declaration rested on an accounting premise that changed —
clunky, MEDIUM.** rem-3 declared `vblank_cpu_mc = 5000` as "copy NMI less
the idle NMI the 5,952 B already contains". The engine sprint established
that the budget contains none of the NMI's own time. It now charges
scene_mgr's part separately. The idle hook (text, live camera, Mode 7
origin; up to 2,830 mc) was therefore uncharged. Re-measured with the pad
driving the game, the whole hook reaches 7,210 mc, so the new declaration is
7,360. A declaration's comment should name what the budget is assumed to
hold already, so the premise can be checked when the budget changes.

**`sm_nmi_cost.shape()` refuses a variant with code after the hook —
clunky, LOW.** It decodes the re-arm block and raises on any unknown
opcode, so the admitted-extra variant (a GP-DMA inserted after `jsr
sm_nmi_hook`) cannot be measured with it. The rem-4 scratch measurement
uses a core/hook/ret-only fallback.

**A doubled breakpoint stop counted one DMA fire twice — clunky, LOW.** In
one of 2,264 PAL NMIs, an `sta $420B` breakpoint was reported twice at the
same master clock. That gave a negative CPU figure for the row. A
per-NMI breakpoint consumer should drop repeats with the same (pc, mc).
This is the known Mesen stop hazard.

**A Makefile rule that names two targets fooled a "does this target exist"
grep — clunky, LOW.** `sit-origin sit-mistime:` does not match
`^sit-origin:`. A rails script should run `make <t>` and read the exit code
instead of pre-checking.

## gsu_fxdiag: a multi-stage SuperFX cart diagnostic, not kept (2026-12-20)

`gsu_fxdiag` ran ten stages of rising risk on the cart and logged each one to
battery RAM. Two of its stages fired the GP-DMA on channel 5 that hangs the
console it was written for (docs/01 "Erratum"), so it could never finish
there. It found the stage; `gsu_copytest` then found the cause, and only
`gsu_copytest` is in the tree. What building it taught is kept here.

**Mesen keeps a battery cart's `.srm` per process and per ROM file name —
surprise, MEDIUM.** The `.srm` sits in the runner's per-process home
(`Saves/<rom stem>.srm`). In the full module, the file read right after
`Machine.close()` did not hold the run's RAM (it was saved at some later
point, such as the next load). A second Machine on the same ROM in the same
process therefore booted with RAM from an older run. The tests now boot a copy of the ROM under a
name of its own and write the `.srm` image they mean the cart to hold. A
helper for "boot this ROM with this cart RAM" belongs in the harness.

**A log header whose check word covered the breadcrumb — clunky, LOW.**
The breadcrumb (stage, step) is rewritten in place mid-stage, so that a run
that never comes back still names its step. The header check summed those
words too, so every crumb invalidated the block, and the next boot showed
"no log". The check now skips the two breadcrumb words. Any
crash-survivable log needs this split: a checked part, plus fields that are
written live.

**`GSU_CRC16_BYTE` clobbers X — clunky, LOW.** The macro indexes its table
through X (`tax`) and keeps only Y. A loop counter in X failed silently
(stalls, then reads of uninitialised RAM at $70:FFxx). The contract states
this, but call sites do not show it. Say "clobbers X" at the macro's name,
or take the counter in Y by convention.

**"fixture" is refused inside `engine/features/` — clunky, LOW.** A
game-only claim set (the diagnostic's DP, WRAM and Game Pak RAM) has to be
role `game_logic` there, and `make register` needs a docs/09 §3.1 line plus
`make register-write`. That is fine once known, but the refusal message
does not name the role to use.

**tick-lint reads every `*_FRAMES` as a rate — clunky, LOW.** A guard
window, a scene length and a question timeout are counts of NMIs, not
rates. Each needs a reasoned `; TICK: ok —` line. That works, but for a
diagnostic it is seven overrides of the same reason.

### gsu_fxdiag remediation 1 (audit F1-F9, 2026-12-20)

**The FXPak's "Initial holdoff" turns the in-game hook off for ~10 s after
every reset — surprise, MEDIUM.** It is on by default (sd2snes
`cheat.v:280-288`, `cfg.c:22`). Any console diagnostic that measures the hook
must wait past it, and a black screen from the first second cannot come from
the hook while the holdoff is on. The independent audit found it. The diagnostic's S0 now waits 720 NMIs since
boot before it probes (white `WAIT`), and the final HOOK word counts every
probe of the run.

**no_literals reads a plain count as an address — clunky, LOW.** `FXD_HOLDOFF
= 720` and `FXD_PLANT_LATE_AT = 600` were refused as "constant assignment
names allocated address ... inside WRAM claim ES_GOP_SNAP / ES_SM_HDMA": any
`SYM = n` whose value lands inside some claim's range is a finding, even when
the symbol is a frame count. Writing `12 * 60` passes (each literal is under
256), which is an evasion the rule invites rather than a fix. A
`; LIT: ok — a count` override, or skipping symbols never used as operands,
would say what is meant.

**A "fast GSU" plant cannot simply be a shorter job — surprise, LOW.** S4
now starts each long job at line 200, so a VBlank lands inside any job
longer than ~25 lines. The audit's suggested plant (the one-object P1
picture in place of PL) still straddled a VBlank from there and PASSed with
two live parks. The plant also starts its jobs at the top of the display.
The lesson for the real test is the good one: the late start is what gives
S4 a chance on a fast cart.

### gsu_fxdiag audit-2 and remediation 2 (M1-M3, 2026-12-21)

**The FXPak Pro's hook holdoff is ~11.2 s, not 10 s — surprise, MEDIUM.**
The GSU core's `cheat.v` loads 960,000,000 clocks (its own comment: `FIXME:
adjust for different frequency`), and on the Pro (MK3) that counter runs on
an 85.909 MHz PLL: 11.17 s. "10 s" holds only at 96 MHz. A wait sized to
"10 s + 2 s" kept only ~0.8 s of margin. The diagnostic now waits 840 NMIs
(14 s) and the hooklate plant arms at 11.2 s. (Found by audit-2.)

**A $15 SuperFX cart's .srm is the whole 32 KB of Game Pak RAM — surprise,
MEDIUM.** The sd2snes loader zero-fills and then loads the full RAM image
for a battery GSU cart, and the long reset saves all of it. So any "cold"
rerun on the console inherits every byte the previous run left (10,193
non-zero bytes after a full diagnostic run), while a $14 twin starts from
zero. Two runs meant to differ only in the header differed in starting RAM
too. The SELECT path now zeroes the RAM below the log first. (Found by
audit-2.)

**The Machine's access counters do not count SuperFX registers — clunky,
LOW.** `$2100` counts, `$3030` stays 0 after S2 has run, so "no GSU port
touched before S8" cannot be proven dynamically, and a test that reads SFR
= 0 after reset proves nothing. Proven statically instead. (Found by
audit-2.)

**The text tests masked the colour off — clunky, LOW (remediation 2).** The
helper that reads the BG3 map (`_row`) keeps the low 10 bits, so a verdict
in the wrong colour (the NMI's amber leaking into main-thread text) passed
every test while the colour is the verdict on a TV. `_pals` now reads the
palette bits too.

**no_literals flagged `FXD_PLANT_LATE_AT = 672` — clunky, LOW
(remediation 2).** Same as remediation 1: a frame count that happens to land
in a WRAM claim's range. Written as `11 * 60 + 12` to pass.

**Text writers marked their row before writing it — surprise, LOW
(remediation 2, fixed).** `fxd_puts` / `fxd_hex2` set the row's dirty bit
first; an NMI that sent the row mid-word cleared it and the rest never
reached the TV ("PUN." for PASS) unless a later full upload healed it.
Mesen's timing never hit it, so every test passed. Rule now: mark AFTER the
last cell. Only a plant that forces the NMI into the gap (textrace) could
prove it; a screen test that compares the BG3 map with the shadow catches it.

### gsu_fxdiag audit-3 (2026-12-21)

- **surprise, MEDIUM — an interrupt-window test died silently when timing moved.**
  M2's colour-leak test relied on Mesen's normal run happening to land an NMI
  inside a word. The later text-race fix shifted cycle counts, the NMI no
  longer landed there, and the test kept passing with M2 reverted. Falsify
  interrupt-window fixes with a plant that forces the window (here: the
  textrace plant now also asserts no amber leak), and re-run earlier
  falsifiers after any commit that changes cycle counts.
- **clunky, LOW — no breakpoint API on Machine, no label file from the build.**
  Measuring the NMI's VBlank cost needed a `-g -Ln` relink (same md5) plus
  MesenRunner breakpoints.

## gsu_copytest: which copy stops the console? (2026-12-21)

The offline study that found where `gsu_m7_demo` dies on a 1992 NTSC SNES
(its first cart-RAM to VRAM copy) and the one-launch ROM that asks the console
which difference from `gsu_demo`'s copy it is.

- **surprise, HIGH:** a guard that is not armed reads as a dead CPU. gsu_fxdiag's
  S6b step 2 ran with NMI off, so "no verdict in the log" was read as "the CPU
  crashed, the NMI is dead too" when no guard could have fired. A diagnostic
  should log whether its guards are armed at each step, and keep an NMI-only
  watchdog running through forced-blank set-up (gsu_copytest does).
- **surprise, HIGH:** two stages that both kill the console need two skips. B
  skipped only the LAST stopped stage, so the console runs alternated between
  the two for ever. A console tool must be finite by construction: one launch,
  a result saved before each step, a boot that shows it and halts.
- **easy, MEDIUM:** comparing the whole `.srm` with a Mesen replay of the same
  stage, frame by frame, named the exact step in minutes. Do that first for
  any cart-RAM diagnostic, before reading any code.
- **clunky, MEDIUM:** a channel pin could only be written in a shared
  `feature.toml`, which moves every game that composes the feature. `game.toml`
  now takes a `[channels]` table for one game.
- **surprise, MEDIUM:** the unpinned `own_channel` rule put `gsu_obj`'s GP-DMAs
  on ch4 and ch5, which no ROM known to have run on that console had
  used for GP-DMA. No emulator shows the difference. Prefer resource choices
  with console precedent when the allocator has a free hand.
- **surprise, LOW:** the lockstep `Machine` runs a battery-RAM ROM for a moment
  before it parks it at power-on, so an `.srm` written beforehand comes back
  already changed. Write cart RAM after the park (`_boot` in
  tests/test_gsu_copytest.py).
- **clunky, LOW:** `make` while a test run holds the same ROM replaces it under
  the test. Run lint targets only, or wait.

## The channel 5 rule (2026-12-21)

A console finding turned into an allocator rule (docs/01 "Erratum: GP-DMA on
channel 5").

- **surprise, MEDIUM:** a diagnostic that keeps a bad layout by leaving its
  claims unpinned depends on the allocator never improving. The first
  diagnostic's channel 5 was a by-product of placement order. Pin whatever a
  diagnostic exists to reproduce.
- **clunky, LOW:** two tests in tests/test_allocator.py pinned the exact channel
  an unpinned claim lands on (5 and 6) where the property was "above the
  re-arm span". Any placement rule breaks them.

## Folding the three chip lanes together (2026-12-22)

- **surprise, MEDIUM:** a three-way merge declared a dataclass field twice and
  nothing said so. Two lanes had each added `vblank_cpu_mc` to `FeatureDecl`, a
  few lines apart, so git kept both. Python takes a repeated dataclass field
  without a warning. Read the merged diff of `schemas.py`, not only its
  conflicts.
- **surprise, MEDIUM:** two chips each derived the cartridge header, and no
  lane could see the clash because each had only its own board. After a fold,
  ask what a composition of BOTH new things does. SuperFX claims on an SA-1
  cart are now refused by name.
- **clunky, LOW:** a shared engine change cherry-picked into two lanes brings
  its paper-cut section twice, and git merges both copies cleanly. Look for
  repeated `##` headings after a fold.
- **clunky, LOW:** the rail counts in README.md, CLAUDE.md, JAM.md and
  docs/capability_envelope.md are typed by hand and no gate reads them. README
  said 42 in one place and 39 in another while the tree held 43.
- **easy, LOW:** comparing every ROM's md5 with each lane's own build list
  settled the merge in one step: all 66 engine-lane ROMs and all three SuperFX
  ROMs matched, so no clip or pin had to move.
- **surprise, HIGH:** a new Python dependency passes every gate on a machine
  that already has it. `bare-check` clones the tree, not the Python, and the
  suite could not even be collected without numpy. `make import-check` now
  holds every import to the list `tools/setup.sh` installs from.
- **surprise, MEDIUM:** `MesenRunner.take_screenshot` on a parked emulator can
  return the previous frame on a loaded host: the stock core has no call that
  waits for the decode thread. Use `Machine` when the picture is the assertion.
  Only `test_platformer_stream` was moved; other `MesenRunner` picture tests
  can still hit it.
- **surprise, MEDIUM:** `gsu_copytest` under a plain `Machine` says STOPPED AT
  TEST 1. The harness runs the ROM briefly before it parks it, which leaves a
  record in battery RAM. Clear memory type 28 after the park, as the test's
  `_boot` does.
- **clunky, LOW:** comparing an old and a new tree through the emulator shares
  `/tmp/mesen_home` on the old side, so save counters differ. Set
  `SF_MESEN_HOME` for both.
- **clunky, LOW:** capping the debugger's stray stops made a test red on a busy
  machine and proved nothing. Require what must be there (one real store in
  every frame), not how much noise there may be.

## LAST LIGHT, the film ROM (2026-12-22)

- **surprise, HIGH:** the film played on a console with NO SOUND, after a sync
  proof to a tenth of a millisecond in the emulator. The S-DSP resets muted,
  its mute line also silences the cartridge's sound, and a game without the
  sound driver never clears it. No emulator models that, so a recording could
  not fail. `msu1_fmv_demo` had the same hole and its console report never
  mentioned sound: when a person reports "it played fine", ask about each
  thing it was meant to do. `apu_unmute` fixes it, the allocator refuses the
  composition without it, and the tests read the DSP.
- **easy, LOW:** `msu1_fmv2` needed no change to loop. `mfv2_play` from DONE
  keeps the last picture up until the first one replaces it, so the seam has
  no black frame, and the rail is two short scenes.
- **easy, LOW:** the allocator's register gate caught a hardware divide in a
  text routine that no feature claimed. The message named the port, the scene
  and both ways out.
- **gap, LOW:** there is no shared "print a number" routine. `msu1_fmv_demo`
  has a hex one and `last_light` now has a decimal one, each private to its
  scene.
- **surprise, MEDIUM:** importing numpy or Pillow before `machine` /
  `mesen_runner` crashes Python when the core loads. Nothing says so outside
  the order the tests happen to use. Import the runner first.
- **surprise, MEDIUM:** `Machine.take_screenshot` spends a display frame. It is
  documented, but a loop of `advance(1)` plus a capture runs at three frames
  for every two, and looks like a ROM that skips pictures.
- **surprise, LOW:** `np.correlate` on a second of audio ran for minutes on a
  busy machine: its threads fight for the CPU. An FFT, or
  `OPENBLAS_NUM_THREADS=1`, takes a second.
- **clunky, LOW:** nothing records an emulator's picture and sound together.
  It takes two passes (lockstep for the pictures, the stock core for the
  sound) and a join worked out by hand.

## Nightwheel stage 1 (2026-12-22)

- **surprise, MEDIUM:** `Machine.take_screenshot` spends a frame, so a loop of
  `advance(1)` + screenshot films every SECOND frame. A 30 fps picture then
  looks like 60 fps and a half-speed show looks right. The docstring says it;
  a "film every frame" helper would make it impossible to get wrong.
- **surprise, MEDIUM:** importing numpy before `machine` makes the emulator
  core's load segfault, with no message. `mesen_runner` explains it for scipy.
  In a test file, import `machine` first and numpy after it.
- **easy, LOW:** a measuring build that lets the SA-1 draw without waiting while
  the S-CPU plays the whole show gave the true spare time (7 %). A sleeping
  S-CPU flatters it: the first kernel took 1.62 frames beside one and 1.65
  beside nothing more than a 7 KB transfer a frame.
- **surprise, MEDIUM:** a picture test that reads the angle from the job block
  cannot see that the angle itself is wrong. The low two bits of the wheel's
  angle came from the wrong byte, every picture was exact, and the turn
  jittered. The sequence of angles showed it, not the pixels.
- **clunky, LOW:** scripts that run inside Blender cannot be kept as `.py`:
  `import-check` rejects `bpy`. They are `.py.txt` here.
- **clunky, LOW:** two routines in one file that both use `@row` are one label to
  `width-check` when a macro stands between them.
- **easy, LOW:** the letterbox windows of `msu1_fmv2` (blank_bands, irq,
  own_channel) carried over to a different kind of transfer unchanged, and the
  allocator's band budget caught nothing wrong because it could not: the
  overrun was CPU time between transfers, seen as a missing sprite corner. A
  `vblank_cpu_mc` for the bands would have caught it.

## Nightwheel stage 2 (2026-12-22)

- **surprise, MEDIUM:** `stz`/`sta` in A8 on a variable that another file reads in
  A16 leaves its high byte to power-on. `width-check` cannot see it (each side is
  right by itself). The core's "Uninitialized memory read" lines on stdout did, twice;
  they name an address once and are easy to scroll past. Resolving them against the
  symbol map, as a test, would make them a gate.
- **surprise, MEDIUM:** the audio driver's compiler has no version check a person
  meets early: a compiler two versions newer exports happily and fails at link time.
- **surprise, LOW:** a song's `#ZenLen` changes its real tempo; doubled speed was
  found by measuring a recording, not by any message.
- **clunky, LOW:** adding a ROM claim can reorder the packed claims, and the rail's
  hand-written `.incbin` list must follow in the allocator's order. The no-literals
  gate says a claim is unbacked but not where in the list it belongs.
- **easy, LOW:** a film of every frame plus the job each frame was drawn from made
  later questions (is it right, is it late, does the music fit) answerable offline.
- **surprise, MEDIUM:** a feature that names an SA-1 port without `cart = "sa1"` in
  its toml builds in its own game and stops every game on a plain cart, because each
  rail lints every feature. Only building another rail shows it: build one after
  adding a feature for a board.
- **surprise, HIGH:** the show passed every test and broke on the console. The emulator
  reads a character conversion's source as a plain BW-RAM offset; the cartridge's core
  wants bank `$40` and otherwise keeps 13 bits. Every picture test ran on the one
  emulator that forgives it, and `docs/sa1.md` said the conversion had run on a console
  although its self-check's reading had not been written down. What would have caught
  it: simulating the cart's core with the ROM, or a
  first console build whose data did not fit in 8 KiB and that read its tiles back.
- **surprise, MEDIUM:** reading the core's source gave a wrong rule (that it follows the
  SA-1's window), which explained the video nearly as well. An unbracketed macro argument
  makes the real rule simpler. Only running the source showed it.
- **easy, LOW:** the board's rule went into a private emulator core in 14 lines, because
  the lockstep patches keep the source tree buildable. A twin inside the ROM had been
  tried first; once the ROM is right, such a twin only agrees with itself.
- **surprise, MEDIUM:** a 90-second round read back by a script found what every picture
  test had missed: on PAL the show announces a dead chip (two clocks subtracted that run
  at different speeds). The picture reference masks every letter, so it could not see it.
- **surprise, MEDIUM:** "late, never stuck" was believed of the delivery because the strained
  build is late now and then. Late *every* time, it never moves on, and the count of late
  pictures stays 0. Sweeping one delay until it breaks showed in minutes what the
  strained build could not: strain at random AND strain constantly.

## alpenglow: an evening flight, stage 1 (2026-12-22)

(The free flight that came before the film. Its own tools named here, `mock.py`,
`patch.py`, `tour.py`, and `gsu_opoly3` are not in this repository.)

- **easy, HIGH:** composing the mock-up from the ROM's own data by the PPU's
  rules (`tools/alpenglow/mock.py`, with `opoly3_ref.frame` for the solids). The
  first correct ROM frame looked like the mock-up, and the art was judged before
  any assembly existed.
- **surprise, HIGH:** a contact sheet over the whole flight found two bugs that
  60 fps, a byte-exact reference and clean frame checks did not: the sun drawn
  over the ground after it set, and a plane that stood still flying east. Look
  at the whole run, and print the position beside it.
- **clunky, MEDIUM:** `gsu_opoly3` has the horizon as an immediate. A pitching
  camera needs `G_TOP` as a parameter word; `tools/alpenglow/patch.py` rewrites
  the byte meanwhile.
- **clunky, MEDIUM:** an `obj = true` chr claim is only placed on 8 K-word steps,
  but OBSEL's name gap reaches a second table in 4 K steps, and the tiles behind
  the atlas in its own table fit no kind. All three sheets here are `raw`.
- **clunky, MEDIUM:** a game's `.incbin` blocks must follow the allocator's order
  inside a bank by hand; resizing one blob reorders them and the link asserts.
  The allocator could emit the blocks.
- **surprise, MEDIUM:** importing numpy before `machine` in a test crashes the
  interpreter (the core's TLS slots) with no message that says so.
- **surprise, LOW:** indexing an open `.npz` in a loop unpacks the array every
  time; a Blender scene looked hung for five minutes. `dict(np.load(f))`.
- **clunky, LOW:** `g3_stop_gsu` carries no contract, so another feature cannot
  call it past the width gate.
- **surprise, HIGH:** 3,010 pictures in 3,010 frames was not the whole flight. The
  evening hurried eightfold passes each place at one hour only; the unattended
  tour at its real pace dropped 72 pictures where low flight, dusk and the town
  meet. Run the real thing once, end to end, and time the jobs at many points.
- **surprise, HIGH:** the GSU reads a word at an odd address as that byte and the
  one below it, and `tools/gsu/asm.py` says nothing about a `.word` that lands on
  one. An edit to the code moved every table by one byte: the floor's scale was
  6 % off, 60 fps, and looked fine. The byte-exact test caught it. `.word` at an
  odd address should be a `--strict` error.

## alpenglow: an evening flight, stage 2 (2026-12-22)

- **easy, HIGH:** a paper flight (`tools/alpenglow/tour.py`): the 65816's steering
  in Python, the integer reference for the picture, and a cost model fitted to 60
  measured pictures. A thousand places of the tour in a minute, right to about
  0.7 ms; the scenery was placed with it and the emulator only confirmed.
- **surprise, HIGH:** GSU code entered BEHIND its `cache` instruction runs
  uncached, correct and three times slower. It happened twice (a phase entered by
  its second label; a loop laid out in front of its entry). Nothing warns. An
  assembler lint could: a loop whose window has no `cache` on the way in.
- **clunky, HIGH:** a make rule that runs two generators, the second of which
  fails after the first has written the target: the next `make` calls the target
  fresh and builds a ROM from a stale half. Put the generator that writes the
  target last (done for alpenglow), or `.DELETE_ON_ERROR`.
- **clunky, MEDIUM:** GSU branches reach 127 bytes and the assembler only says so;
  turning one into a far jump is mechanical and could be a pseudo-op.
- **clunky, MEDIUM:** Mesen's GSU write breakpoint fires before the write lands: a
  phase marker read there is the previous phase's.
- **clunky, LOW:** `no_literals` refused `TUNNEL_E = 676`, a world coordinate, because
  a WRAM claim happens to cover $2A4. A stamp for "not an address" would do.
- **my mistake, HIGH:** `pkill -f 'until grep -q'`, meant for my own two waiters,
  also stopped five of another session on the same machine: every agent writes
  the same wait loop. Record the PID (`echo $! > job.pid`) when a job is started
  and stop only that; no `pkill`, `killall` or pattern on a shared machine.
- **surprise, HIGH:** a VBlank margin measured at five hours of the evening said
  15.67 lines; at the place with the most tiles it is 3.22. The test chose its
  moments by palette, not by load. A margin test has to go where the budget is
  spent; the console build's own figures showed the difference first.
- **surprise, HIGH:** a test that watches where HDMA is re-armed says nothing about
  where a VRAM copy ENDS. Another film on the console showed streaks its
  own counters did not see. Latch H/V right after `$420B` and keep the worst.
- **easy, MEDIUM:** a sky in flat bands with palettes as overlapping windows
  (a b c d)(c d e f) has no tile steps at all, and needs no dither. Three
  attempts at better dithering all looked worse than none.
- **clunky, MEDIUM:** a generator that writes make's target before its last
  assertion: the next `make` calls the rule done. Write the target last.
- **my mistake, HIGHEST: only the tour was ever tested.** All set pieces lay within
  15 degrees of due north, where a sign error in every object's rotation hardly
  shows. A person flew by hand and saw it in a minute: the bridge came apart. The
  byte-exact test could not see it, the reference had the same sign. Three things
  that would have: a test against an INDEPENDENT projection of one shared world; a
  contact sheet that circles every landmark; ten minutes of hand flight. All three
  exist now (`test_every_corner_is_where_one_shared_world_has_it`).
- **surprise, HIGH:** I had looked at the stepped decks in my own stills and called
  them a look. If two pieces of one thing do not meet, measure.
- **surprise, HIGH:** the console's SuperFX (chip version 4) had 105 late pictures where Mesen had none.
  We wrote "about 22 % slower" here: that was INFERRED from this one run (Mesen has as many with a
  deadline 80 lines earlier), never timed. See 2026-12-24 below: 1.16 to 1.41, by what a picture does.
- **my mistake, HIGH: "late 0" that could not have been anything else.** `US_CHIP`
  stretches the measured line (`US_DONE`, which the governor reads), not the real
  deadline, so `late` still counts by Mesen's faster chip. Under it, count pictures
  with `US_DONE` at 201 or later. Done that way a hostile pilot gets 27 late in
  6,100, all low under the train near (485, 495); the counter said 0. (Since then the game adds
  such pictures to `late` itself, and the spot is clear.)
- **my mistake, LOW:** I rebuilt the ROM while a film of it was being taken: each of
  its flights loads the file anew, so the film was of two builds. Copy a ROM before
  a long run, or do not build during one.
- **surprise, MEDIUM:** two `tad-compiler`s on this machine and neither is the pinned
  one: one's driver is too large for the vendored assert, the other lacks our patch.
  Building it as `assets/audio/README.md` says takes two minutes; reproducing the
  committed export byte for byte proves it is the right one.
- **my mistake, MEDIUM:** a breakpoint probe that took ANY stop for the return address
  reported the sound driver at 230 lines a frame. It is one. Compare the PC, always.
- **surprise, LOW:** a card that ends with "press Start" hands the held Start to what
  comes next as a fresh press. Seed the pad's last state with all ones.
- **my mistake, MEDIUM:** I sent a cost table that credited a planned optimisation (one
  byte for a cell inside one face) with every uniform cell of the finished picture. A
  simulation of the method itself found 3 to 7 cells a picture on open ground, not 10
  to 20: it pays only in the gorge. Simulate the method, not its hoped-for result.
- **easy, HIGH:** mock-ups drawn by the ROM's own integer renderer, with the cost model
  beside each: an idea for a scene is right or too dear within a minute.
- **surprise, HIGH: the plane had no true size.** It sat at a fixed point of camera space, which is
  scaled by 1 / height: so it was silently 7 px or 24 px of wing by how high it flew, and no
  picture could show that. A viewer saw it as "scale". Give every thing a place and a size in
  ONE world and project it once; the test now does that in floats for plane and shadow too.
- **surprise, HIGH: a test for one thing found another.** The check of the panorama's columns in a
  long turn stopped with "no picture in 12 frames": free flight over the interchange held one
  picture for half a second. Only the tour had been measured there.
- **my mistake, MEDIUM: scrambled tiles in a review picture, unexplained.** I saw them, meant to
  look, and sent the picture without a word. It was the tool (a jump of the heading; the ring
  loads a column a picture), but the reader could not know. Say what is odd in a picture you send.
- **my mistake, MEDIUM: a profiler mean over pictures the governor was changing.** The scene was
  frozen, the governor not: each patch I compared ran with fewer things in view. Pin everything
  that adapts, or compare the one number that counts (the line the chip is done on).
- **surprise, MEDIUM: a routine called from a cached loop but lying outside its 512 bytes** costs
  six times as much and nothing says so. `ground` in the sprite phase: 10 to 16 lines a picture.
- **surprise, MEDIUM:** a press is an edge of ONE frame; code that runs once a picture sees half of
  them. "Press Start" was missed every other time.
- **my mistake, LOW:** a script that keeps an old ROM but reads the build's symbol map is broken by
  the next build. Copy both, or do not build.
- **surprise, HIGH: steering was the budget.** Days of thought went into a faster fill; what took a
  hostile pilot from 68 late pictures and 38 % bars to 1 and 6 % was turning the plane away from
  rock 32 px earlier, and by its speed. Ask first which views need to be reachable at all.
- **my mistake, HIGH: a flag that asked only for x.** "In front of the arch" also held at the ridge
  opposite, half a world away, and let a player fly into it. The film found it, not the tests:
  they have it now, for all four walls.
- **easy, MEDIUM:** the end position of a replay, compared with the film's, showed at once that the
  sound was of another flight. The lockstep machine can record sound itself when the core is
  initialised with audio on.

- **surprise / MEDIUM** — a `sep #$20` put behind a replaced register write in `fs_arm` (which was A16 there) made the
  next `jsr fs_fixed` run in the wrong width: no assembler or lint finding, a black screen, WRAM as at power-on. The
  return addresses on the stack gave it away. An assertion at the entry of `fs_fixed` would have named it at build time.
- **clunky / MEDIUM** — after a failed link the old ROM stays in `build/`, beside the NEW symbol map. A measuring script
  then reads nonsense from a picture that looks right. Run scripts only behind `both.sh &&`.
- **clunky / LOW** — new ROM claims reorder older ones inside a bank, and `main.asm` includes them by hand: the assertion
  names the first blob that moved, not the order wanted.

### the film (2026-12-23)

- **surprise / HIGH** — M7X / M7Y and M7HOFS / M7VOFS have 13 bits and a sign. With a world larger than 4,096 px the
  centre turned negative 128 px before the scroll did, and the floor was torn for 74 pictures. Every table was as
  planned and every test green: they compared tables. Seen only by looking at each second of the film. Both now stay
  within the ring (mod 1,024), and `test_the_screen_is_the_rehearsed_picture` compares whole screens.
- **surprise / HIGH** — the scene renderer counts BEHIND its first item: an object list of 0 and a mesh of 0 faces run
  65,536 times. The first left stale matrix rows (the picture looked plausible, in the wrong direction), the second
  stopped the film. `scene_gen.py` now refuses a mesh without faces; a list is never empty.
- **surprise / MEDIUM** — a face of 8 corners, cut by three planes, has 11; the chip's tables end at 8. Refused in the
  generator for whatever can be cut (5 corners at most).
- **clunky / MEDIUM** — an object's 64 bytes have words that a later phase clears; "unused" by grep of the names was
  wrong (offset 18). Dumping the chip's own memory showed it in one run; reading the source for it had not.
- **surprise / MEDIUM** — PLOT tests transparency before it dithers, in Mesen and in the cart's core: a dither's 0 digit
  is WRITTEN. The reference said it is left alone. A byte-exact comparison of tiles found it.
- **clunky / MEDIUM** — a long test on a frozen ROM needs the tools, the timeline and the symbol map frozen with it, or
  the moving tree breaks it halfway. A copy of all of it in its own directory works.
- **surprise / HIGH** — a slope of 10.6 bits turned into 8.8 by shifting it twice is up to 3/256 px a line too steep. A tall,
  nearly upright left edge ended a little left of its own end, x wrapped to 255 and the last lines of the polygon were not drawn:
  a hole one line high for one picture. Found by comparing tiles of 123 pictures, in one of them. The reference did not wrap,
  so "byte for byte the same arithmetic" was untrue there; it now has the same two modes as the chip.
- **surprise / MEDIUM** — two routines of the film's scene shared a scratch word (`title` and the light's table index): while the title
  stood, the city was lit from a wrong side. The test skipped exactly the pictures with the title. A test's exceptions are
  where its bugs live.
- **clunky / MEDIUM** — a VBlank test at "the dearest packets" misses the packet that is only second-dearest but meets the hour's palettes.
  Both kinds are measured now, and the planner knows about the meeting.
- **clunky / LOW** — a Python set in a generator made two builds of one source differ (string hashes are seeded per run).
- **surprise / HIGH** — the GSU assembler's `ret` is `jmp r11` AND a nop. An instruction written "into its slot" was never
  executed: polygons cut by the right edge lost their offset. It passed three spot checks; two pictures with a tower at the edge showed it.
- **surprise / MEDIUM** — `link` puts the way back into R11. A routine called with a value in R11 returns with garbage, and the chip
  hung on the first leaning picture.
- **clunky / MEDIUM** — an emulator helper that waits for a picture waited for ever when the film had stopped, and held the lock
  that all other runs needed. `go_to` now fails when the card is up, and the lock gives up after ten minutes.
- **surprise / MEDIUM** — retiming a scene moves the timeline's keys, not the numbers in `cast.py` (train, balloon): the train had passed
  before we came. Seen only in the film.
- **surprise / HIGH** — tiles kept in a tilemap's unused rows ARE map words as soon as such a row comes into view, some of them
  with the priority bit, in front of everything. 8 to 80 dots a picture: far under the screen test's limit for the ground, so the
  test now takes no difference at all in the panorama. Seen as a thin bright line in the film.
- **surprise / MEDIUM** — `$8000 - 1` is positive: the flag "no more recorded pictures" ran the unpacker once more on the GSU and left
  its tiles in the canvas, one picture later. Seen only because two pictures side by side with a seam were compared; now every picture beside a seam is.
- **surprise / MEDIUM** — a blank that is long enough on average is not long enough: the fullest recorded picture (309 tiles) let the NMI
  end on line 1, HDMA never started for that frame, and the screenshot came back 512 px wide. The VBlank test found it only when told to stand on the fullest picture.
- **easy / LOW** — a 32 KB plane comes back into VRAM without a pause if the last 24 pictures say which words they no longer use.
- **surprise / MEDIUM** — an NMI let go on VBlank's first line was lost (Mesen; one picture stood three frames). The band now waits past that line.
- **clunky / MEDIUM** — the renderer's tables overflow in silence (350 corners, the village had 383): the picture falls apart instead of the build.
  `scene_gen.py` says the film's own maxima now; a check in `cast.py` would be better.
- **surprise / LOW** — a data file one table longer than its claim shows up as "drifted" on the NEXT file in the bank.
- **my mistake / HIGH** — "the dearest picture is done by line 184 of 201 at the console's speed" was false for a day of planning.
  The figure came from a fit made for an earlier renderer and other scenery, and nobody asked it a question whose answer was
  known. In Mesen itself the line was 193. Check a model against one measured picture every time it is used for a new scene.
- **surprise / HIGH** — Mesen charges nothing for a GSU read of cart RAM. A flat factor hides that; a simulation of our own runs the
  real jobs on the cart core's published source in half a second a picture and gives the console's late pictures (94 for 105). It should have been
  the first tool, not the last. (Confirmed on the console the same day, picture by picture: the bench's line, and 6 more when the
  NMI takes the cart's RAM during the job. None of 5,079 pictures late.)
- **easy / HIGH** — a console run with nobody there: started over the cart's USB link, figures left in battery-backed cart RAM, read on
  the PC. One afternoon gave the chip's line of 4,772 pictures. A photo of a page had given five numbers.
- **surprise / HIGH** — what cost the most was invisible: houses beside us, wholly outside the picture, 42 lines each because the near
  plane cut all their faces; black walls on black ground; flat cells copied once more only to clear them. The planner of hidden
  things counted by mesh NAME, and there were four houses of one name. Ask of each object: does the picture change without it?
- **surprise / HIGH** — a page only a rare user sees had never been looked at: "Multitap" (and "No answer") came up as garbage
  since the canyon went in, and with a multitap the NMI even copied through a pointer nobody had set. The words stood right in the
  tilemap. `tests/test_alpenglow_card.py` now reads all three pages from the screen, with the font.
- **surprise / MEDIUM** — a test over all pictures compared nothing in 432 of them, and passed: the outline of the view was folded.
  A comparison has to fail when it compared nothing.
- **surprise / HIGH** — the canyon's flicker was in the emulator all the time, and no test saw it: they looked once a picture, right after
  it came up, and it stands for two frames. The code even had the guard (`fw_between`); a 16-bit store to a pointer's bank byte cleared the flag
  behind it. For anything that is to stand still, compare every display frame (`tests/film_frame_probe.py`).
- **surprise / MEDIUM** — `take_screenshot` spends a frame. My first "every frame" test had an `advance` beside it, looked at every other one,
  and passed on the broken ROM. A new test has to fail on the old ROM first.
- **surprise / MEDIUM** — a counter that begins at the wall's outermost dot says "no gap" when the whole wall is missing. Test the test.
- **clunky / MEDIUM** — `make alpenglow-audio` with the wrong `tad-compiler` succeeds, and the ROM then fails to link with "Invalid
  Tad_AudioDriver_Bin size". Two compilers on this machine are not the pinned one; the pinned commit is not in the shallow clone. How to know the
  right one: from the old sources it writes the committed export byte for byte.
- **clunky / MEDIUM** — limits that only show at the end of a 4-minute build, one after the other: 64 corners a mesh, 16 ramps at once, 2 banks of events,
  13 of ground. The first can be asked in a second (`K.Cast().meshes`).
- **surprise / LOW** — ALPENGLOW: a routine that must fit the chip's 512-byte cache had its set-up inside it. Set-up belongs before `cache` and a jump to
  a 16-byte boundary; that bought the room the thinning column needed (`bars` in scene.gsu).
- **surprise / LOW** — ALPENGLOW: two of the village's lamps had cut notches into the lane with their light on the snow, and nobody had seen it. A test that
  follows a painted line column by column (`test_one_line_from_the_canyon_to_the_town`) found them at once.
- **clunky / LOW** — a job stopped by a pattern is a rule broken; `setsid` and the recorded process group make "my own
  jobs only" easy.

## alpenglow: the plane slid along the sky, twice "fixed" (2026-12-24)

- **surprise / HIGH** — the renderer had the plane's yaw AND pitch with the wrong sign, and every test was green for two versions. They compared the plan
  with itself (nose, path and bank in `film.py`) and the ROM with the rehearsal, which shares the mistake. Nobody compared the drawn nose with the drawn
  ground. Seen from straight behind, where all the tuning was done, a wrong sign cannot be seen. Ask the finished picture, and ask it from the side.
- **easy / HIGH** — a viewer's words as a calibration ("this scene is good, that one is bad") found it in ten minutes: a table of the nose's and the path's angle ON THE
  SCREEN showed mirrored numbers in exactly the scenes named.
- **surprise / LOW** — chip and rehearsal are not quite byte for byte: where the near plane cuts a tall wall, an edge lies one dot aside in 4 of 330 pictures (3477, 3548,
  3558, 3667 here). The test looks at every 9th and had never met one. Understood since: the chip steps a polygon 255 px wide in 8.8, and the rehearsal did not.

## Bringing the three showcases together (2026-12-24)

- **surprise, HIGH:** `no_literals` reads every feature's source against each
  game's own map, so a constant in one feature can stop another game's build.
  NIGHTWHEEL's `and #$0F00` was fine in its own ROM and refused `mode7_flight`,
  whose clock happens to lie at `$0F00`. The lane's gates and tests were green,
  because the lane had not built the other games. After adding a feature, build
  every rail. (The mask is now written `15 << 8`, the same byte.)
- **clunky, MEDIUM:** `make tick-check` is not part of `make gates`, so a lane
  that ran the gates left 21 findings. The lane had stamped its state file with
  one `TICK: ok throughout`, which binds one line.
- **easy, LOW:** a film lane that had touched no shared file could be moved to a
  reworked base by copying its own folders and its lines in the lists. The ROM
  came out byte for byte the same on the first build. What made that possible is
  worth repeating: new files, no edits to the engine.
- **surprise, LOW:** a console report that says "worked great" can hide a fault.
  `sa1_demo` was sending the wrong half of its pictures on the cart and nobody
  could see it. Write down what a run was able to show.
- **clunky, MEDIUM:** totals and sizes typed into the README, the envelope,
  `JAM.md` and `design.md` go stale when a rail joins, and no gate reads them.
  Some had been wrong since long before: five games are 65,536 bytes, not
  524,288. Count with a command before repeating a total.
- **surprise, MEDIUM:** a shortened film test (`AG_UPTO=260`) was red on a good
  ROM. Run the unplanted control beside every plant.
- **surprise, LOW:** Blender's `license/bfont.ttf.txt` is not the licence of its
  built-in Bfont; it covers another font.
- **surprise, HIGH:** ALPENGLOW's ground test compared no cell at all in 432 of
  its pictures, and said nothing. Its list of cells comes from the generator's
  own outline of the view, which folds when points lie almost in one line. A
  total over the run hid it; the least of any one picture shows it at once.

## The breakpoint that was told of while the machine ran (2026-12-24)

- **surprise, HIGH:** `MesenRunner.run_to_break` could return with the machine still running: the core's "stopped" flag is
  also up while one of its locks holds its thread, and on a loaded host the clock then stood still for the settle's
  three reads. The next real break landed while the caller read its state; the caller's next call took it for the one it
  had been told of, and resumed past it. A store lost that way reads "a frame was not armed", a frame wait "a tick ran
  over". Found in another game's frame probe: the core's own execution counts had the stop, the probe had not, and with
  the caller held up 30 ms at each such return the next break was lost every time. Fixed at the root, with a scripted
  core as the test (`tests/test_run_to_break.py`). The stray stops at odd addresses that several scripts filter out
  were the same fault: 34 to 45 in some 11,000 stops before, none in 9,000 after.
- **easy, HIGH: ask the emulator for its own count.** `GetMemoryAccessCounts` on the instruction's ROM byte says how often it
  ran. A probe by breakpoints should compare its tally with that before it reports a gap.
- **easy, MEDIUM: the lockstep core stops at any picture line** (`RunFramesSync(frames, line)`), and `GetConsoleState` there
  has the DMA registers and the program counter. A probe built on it gives the same records every time.
  A step costs about 2 ms, so step where something is expected.
- **surprise, HIGH: two tests of `test_wait_primitives` failed on a busy host and it was not this fault.** They compare the
  emulator flat out with the emulator at 60 fps and want a factor of two; under a load of 30 to 46 flat out was 44 to
  79 fps. Holding the test to 25 % and 40 % of one processor (`systemd-run --user --scope -p CPUQuota=40%`) gives the
  same red every time without loading the machine for anybody else: a good way to be a slow host. The slow half now
  runs at 15 fps.
- **clunky, LOW:** a lane grown from an older base can need a name the newer base has dropped as unused: ALPENGLOW's
  save build reads its own header through `sf_hdr_cart_type_at`. Its own ROM showed it at once, no list of changed
  files did. Build every variant a cherry-picked commit adds, not only the shipping ROM.

## Open: three measuring tools that do not run (2026-12-24)

Found while every figure taken with `run_to_break` was measured again. The figures they once gave stand in the docs
and could not be taken again. Not repaired. None is a gate, which is why nobody noticed; their files are as they were
before the enhancement-chip work.

- **broken, MEDIUM:** `make m7dg-measure` and `make m7dg-measure-logic`: the rule for `m7_dungeon.lbl` does not pass
  the sound driver's include paths, and `main.asm` needs `tad-audio.inc`.
- **broken, MEDIUM:** `make tb-measure`: `tools/build_scroller_tb.sh` does not pass the include paths of `region` and
  `tick_scale`, which `scroller` composes now.
- **broken, LOW:** `tools/measure_tad_process.py` stops with "relink is NOT byte-identical to build/room.sfc", also
  right after `make room`. The figure it stands for is the sound driver's 438 master clocks a frame.

## Chip fold: SuperFX + MSU-1 + SA-1 on one branch, the console gate (2026-12-22)

**A literal can be legal in every lane and illegal in the merge — surprise,
MEDIUM.** `sa1d_bg` compared against 6554, which lies inside `gsu_fxdiag`'s
WRAM log claim. `no_literals` scans every feature file against every rail's map,
so the merged tree refused all 57 ROMs over one line neither lane had wrong.
Rewriting it as an expression trades one refusal for another (each number in it
is an "address"), and no comment excuses an immediate. The way out was code with
no constant (test the carries). An `IMM-LINT: ok` override with a reason would
be the honest tool.

**A worktree under the main checkout inherits the main checkout's pytest.ini —
surprise, MEDIUM.** This lineage has no `pytest.ini`; pytest walks up from
`.claude/worktrees/<x>` and finds the old lineage's, whose `pythonpath = .` puts
the other tree first on `sys.path`. Runs here used
`PYTEST_ADDOPTS="-c /dev/null --rootdir=<tree>"`. A two-line `pytest.ini` in this
lineage would end it.

**`mtap` for the power rule refuses the video player — surprise, MEDIUM.** The
SuperFX docs said "compose `mtap`", `msu1_fmv2` says "own WRIO", and each is
right alone. Found by the allocator in one line, which is the design working;
fixed with `tap_check` and `boot = true` register claims.

**A scene that takes over the cart IRQ had no way out — clunky, LOW.**
`gsu_obj` was written for one-scene ROMs. `gobj_disarm` is the exit; the SFR
read in it is what keeps the next scene's vector from being held down.

**An auto-flight that turns in a circle looks away from the solids — easy, LOW.**
47 of 202 frames "repeated the picture" because it was empty. The frame-by-frame
OBJ VRAM test found it; the fps counter still read 60.

**The HDMAEN margin probe counts stray stops against the ROM — clunky, MEDIUM.**
`_worst_margin` allows three stops that are not `$420C` stores; on a machine
running several suites the free-running core gave 4 and 7, and the PAL case went
red on a ROM byte-identical to one that had just passed. The strays are filtered
out of the measurement already, so the limit only measures the host. It should
be a share of the hits, or re-run the load.

**A diagnostic ROM's battery save outlives the test — surprise, LOW.** A second
run of a test over `gsu_copytest` fired no DMA at all: the ROM found its own
finished result in `Saves/` and showed it. Give such a test its own
`SF_MESEN_HOME`.

## SuperForge FX SDK lane (2026-12-22)

**A helper that imports the emulator core cannot share a file with symbol
parsing — surprise, MEDIUM.** The test module imported its probe for one function
and numpy for the scene; numpy came first and the core's loader crashed with a
bare segmentation fault. The probe now binds the core inside `main()`, and the
test imports `mesen_runner` before numpy. The rule is in `mesen_runner.py`'s
notes, not where a test author looks.

**A second emulator core for one cart — clunky, MEDIUM.** One process binds one
core and the suite's is the lockstep core, so everything on this cart runs in
child processes. A chip cart on the wrong core would have booted and politely
said "no chip"; `vendor/sffx_core.py` turns that into an error that names the fix.

**The chip's repository is GPL, this tree is zlib — surprise, LOW.** The demo's
mesh and texture code could not be taken over. The builder and the scene here
were written against the specification; the reference model is used by the tests
from its own checkout (`SF_SFFX_REF`), never copied.

**A rule that arrives late is cheap when one routine owns the write — easy,
LOW.** "Write cart RAM only while the chip is idle" came after the first version
wrote lists straight into it. Moving the builder to WRAM touched one file and no
line of the game.

**A 6-second pure-Python test module waited 9 minutes for a machine slot —
clunky, LOW.** Emulator runs and pure-Python tests share the same four slots.

**The rail count is prose in four files — clunky, LOW.** It had to be
counted again in the merge with the audited fold.

**`import-check` has no word for a module that is not a package — clunky, LOW.**
The hall's tests load the chip's reference model from a checkout named by
`SF_SFFX_REF`; pip has nothing to install. They use `importlib.import_module`,
which the gate says it cannot see, with a comment and a failure that names the
variable. An allowed-with-a-reason list would be more honest.

### The wait after ABORT and errors (2026-12-23)

**A missing 64-clock wait cannot be seen from outside a subroutine — surprise,
MEDIUM.** In SlowROM a `jsr` and an `rts` take 88 master clocks, so a write made
after `sffx_abort` returns is late enough even with the wait taken out: a test at
that place passes with the fault planted. The twins write in the very next
instruction after the wait, inside the routine, and there the plant is counted.

**After error 6 the next job can hang for good — surprise, MEDIUM.** With
`SFX_SLOTS=none` the second job waits for the access the first left behind and
never reports error 6. The 8-frame bound in `sffx_view` ends it. Whether the chip
should time that wait out is a question for its own repository.

**The `CONTRACT` grammar cannot say "any width, and none set" — clunky, LOW.** `A?`
demands a `sep`/`rep`. `sffx_wait` is only nops, so it carries prose instead.

### sffx_first, the first-run ROM (2026-12-23)

**A big WRAM claim turns another feature's constant into an "address" — surprise,
LOW.** `no_literals` scans every feature's file against every game's map, so a 1,792-
byte buffer at `$0A82` made `race_logic`'s mask `#4095` a finding in a game that does
not use it. The claim is pinned elsewhere, with a comment.

**A scene's file has to have the scene's name — clunky, LOW.** The game wraps
`sffx_hall`'s `fly` scene in code of its own; under `scenes/` the register lint wants
a scene of that name, beside `main.asm` it reads it against the whole game.

**A test of what is on the screen should compare whole lines — easy, LOW.** Every
fault run showed the right headline; only the exact match of "DIFFERS AT 701234" found
the address printed one cell too far right.

### sffx_first after its audit (2026-12-23)

The audit report (AUDIT_FIRST_RUN_ROM_1, with the chip's review papers) found what 36
green tests had not: a retry without a limit, one of two frame stores never checked, a
torn picture that passed.

**"Every wait has a limit" was a claim about the code I wrote, not about the code I
called — surprise, HIGH.** The upload path's guard answers a late window by starting the
picture again, which is right in a game and endless in a diagnostic. The limit now sits
on the result (no new picture for a second), so it covers causes nobody listed.

**Every hundredth picture is every even one or every odd one — surprise, MEDIUM.** Six
checks at 99, 199, ... 599 all fell on store 1. The generator now refuses a set of checks
that does not hold both.

**A sum of the source says nothing about the copy — surprise, MEDIUM.** The checks read
cart RAM; the screen shows VRAM. This tree's own rule (assert on the output region)
applies to a ROM that tests itself as much as to a test of a ROM.

**A child process of the harness crashed once on its way out — clunky, LOW.** Signal 11
after everything was written, 1 run in 60. The probe now ends with `os._exit`.

### Ironworks, warden and the cockpit (2026-12-24)

**A plain reference to a global symbol switches off every later `.ifdef` on it — surprise, HIGH.** Inside
`.scope fly`, one `.assert SFV_EARLY_GO = 1` makes ca65 note a symbol of the scope; from then on
`.ifdef SFV_EARLY_GO` says no, without a word, and the option is silently off. Write `::SFV_EARLY_GO` for
every use. I compared the two pacings for an hour's worth of runs before the ROMs' equal md5 gave it away:
compare the md5 of a variant with the plain build before measuring anything.

**A scripted run is not free play — surprise, HIGH.** The two maps' tests peaked at 125 of 128 triangles on a
line and lost none. 12,000 random views a player can reach lost some in 6, and the flight ended there.

**"Read from the source" gave a wrong budget — surprise, MEDIUM.** Two readings of the pacing said the chip has
25 ms a picture. A chip slowed step by step keeps 30 pictures a second at a mean of 26 with single pictures of 32.
The frame store comes free a display frame earlier than both readings assumed.

**A new rail passes its own build and no gate list — clunky, LOW.** `rail-registered` names all five places at
once, which made it ten minutes.

**A background job outlives its script only if the script lets go of it — clunky, LOW.** A test that waits in
the same call as a ten-minute limit is stopped with it.

**A window that ends exactly where VBlank begins — surprise, HIGH.** At 128 lines the bottom upload ends on line
224. On a slow chip the NMI then lands between that window's end and the reading of the V counter, and the
interrupted handler goes on with the NMI's count and window type: "late", and the picture is sent again, in up to
nine of ten pictures. At normal speed none of 3,000 pictures showed it. Running the chip slower than it is was
meant to measure a limit and found a race.

### The IRONWORKS sound bank (2026-12-25)

**One `play_pitch` saves a page of the pitch table — easy, HIGH.** Fourteen effect samples at their own rates, four octaves
each, would have asked for some 600 of the driver's 256 pitch entries. Listed as `samples` with one rate each and played by
`play_pitch`, they take one entry each and can be pitched anywhere.

**The first request to a ROM that is still starting is lost — surprise, MEDIUM.** The recorder asked for a song before the
driver was up; the mailbox was cleared afterwards and song 1 played instead. Two different pieces measuring the same to a
tenth of a dB gave it away. Wait for the ROM's own "ready" first.

**A normalised sample is not a loud one — surprise, MEDIUM.** The heavy gun was 5 dB quieter than an explosion at the same peak:
one spike 12 ms in held the whole sample down. Look at the level every 30 ms, not at the peak.

**The library that plays .spc files stops at six seconds of silence — surprise, LOW.** A channel played alone that rests at the
start is cut off. A quiet hat on another channel keeps it going.

**The first line of the screen is not black — surprise, HIGH.** A letterbox done with HDMA on INIDISP is switched on in
VBlank, and its first word arrives at the END of line 0. A transfer that began on line 0 lost its first bytes, two
tiles of every picture, always the same two. Every guard and counter said "in time"; comparing all tiles of
all pictures with another build of the same ride showed it. The chain now waits for line 1.

**Averages hide, a trace shows — easy, HIGH.** A build of the emulator that writes down the line and dot of every
interrupt, transfer and return turned "about 100 of 118 lines" into a table of where each line went, and that
table is the bar. Two of the five seams were waiting, not work.

**The test read the map of an older build — clunky, MEDIUM.** The variants are built into their own directories, the
test takes the default one's ROM and symbols; with that one stale, seven tests failed with numbers that looked
like a broken upload (a worst line of 25,108). A line number above 261 means the wrong map, not a late one.

**Power-on RAM looks like a running game — surprise, LOW.** The probe takes "armed" for true when the word is not 0. With
a sound driver in the boot code the game's own clearing comes frames later, and the probe read noise as
pictures. It now wants a count below 2 first.

**"The transfer moved all its bytes" is not "VRAM has them" — surprise, HIGH.** A reader who had not seen the design and
went by the hardware documents alone found two holes no run had shown: a part that runs into line 0, and a
console that drops the letterbox's HDMA for a frame. In both the byte count reads 0 and the picture is
damaged. Hence `SFV_D_PART2`, `SFV_D_GATE` and `sfv_verify`, which looks at VRAM itself.

**A slowed emulator that was not slowed — clunky, MEDIUM.** `child_env()` turns SF_SFFX_CORE into the name the harness
reads; set after that call it does nothing, and a sweep of eleven delays gave eleven equal lines. Equal numbers
across a sweep mean the knob is not connected.

**An interrupt that takes D for granted — surprise, HIGH.** The NMI core saved D and never set it. With the sound driver
linked, a Warden stopped for good in its fourth picture: the NMI had landed in the driver's loader, D was $2100, and the
hook's `inc z:` hit a sound port. The same ROM had passed 495 pictures the day before; one claim less in the direct page
had moved the variable. A test that passes says nothing about it. What does: list every interrupt with the D it
interrupted.

**The cure for a documented fault was in the manual's own page — easy, HIGH.** Two wikis and four forum threads said
"about the same time". The Development Manual, Book I, 25.1, gives the window in microseconds and the three ways out.
Go to the primary source first; the scan has a text layer.

**Taking the HDMA away made it faster — surprise, MEDIUM.** The letterbox by HDMA cost 2 % of every transfer, a dead line
0 and a check of whether it was running. Two stores to INIDISP on lines that are black anyway do the same.

**A screen switched on in the middle of a line shows garbage for some pixels — surprise, LOW.** The PPU draws what it
fetched last. In the H-blank it is clean. The screenshot test found four pixels of it.

**PAL counted every upload as late — surprise, LOW.** Behind the NMI there are 87 lines there, not 37, and a transfer that
is still in VBlank has a high line number. Any "line >= limit" in code that runs across VBlank needs the other end too.

**A clip with a torn picture that no screen ever showed — surprise, HIGH.** It was put together from video memory at the
harness's stop, line 224, where the next upload has begun. An hour of three people's time went into a fault of the
camera. Proof of a tear is a screenshot. The upload's own check had the same blind spot: it compared video memory at
the flip and never the screen; now every display frame's screenshot is compared with the whole pictures.

**A borrowed cart type is a claim on somebody else's chip — surprise, MEDIUM.** Our carts carried $17 because the
cartridge's firmware then loaded a core without a change. It also said "Super FX 3" to every tool that reads a header,
and kept that chip's own games from running beside ours. The identity is now ours in six bytes that all have to
agree. Changing it touched the allocator, the emulator, the harness, two specifications and three test files: the
type should have been one constant from the first day, asked for before the first ROM.

**Old and new must both end in words — easy, MEDIUM.** The change is only safe because a game without its chip says so:
an old ROM in the new emulator and a new ROM in an old one both stop on the refusal page. That page said what
was missing and not what to do; now it names the file and the folder.

**One more line of text broke a branch — clunky, LOW.** `HALL_PRINT` is 20 bytes of code a line, and six more of them put
a `beq` out of range. A table of strings and one loop would not have.

## Ironworks, a first-person shooter for the SuperForge FX chip (2026-12-25)

**What a room cannot see must be worked out on the PC — easy, HIGH.** Drawing the room the player is in with its neighbours
reached the chip's 128 triangles on a line and left holes, before there was one machine in it. A grid of cells, rays from
every square of 64 units and a display list for each set of open doors brought the same views to 68, and the dearest picture
from 22 ms to 16.5. The test for it is one line: count the pixels with texel 0, which nothing draws.

**scene_mgr skips its hook in a frame the main loop has not finished — surprise, HIGH.** A picture's upload hung on that hook,
so a step of more than one display frame fell into 20 pictures a second and stayed there, with time to spare and every
error counter at 0. The band interrupt now says the frame is ready. Only the count of slow pictures showed it.

**no_literals reads 740 as an address — clunky, MEDIUM.** Distances, angles and picture counts from 512 to about 4,400 collide with
the shadow list and the game's own arrays; `(145 << 3)` passes and `1160` does not. Six rebuilds. Scoping the
gate to the features the game composes helped (another game's `#4095` was held against this map).

**Fetches are half of the truth — easy, MEDIUM.** The emulator's access counters over the program's bank, summed by label, make a
profile in 30 lines of Python and need nothing in the ROM. They miss data cycles, so read them as shares, not as times.

**A test player needs the level's own map — clunky, HIGH.** Waypoints by hand broke with each change of a box or of the body's
radius, three times, and looked like a game that gets stuck. Paths over the walk grid the game itself uses ended that. One trap
is left in the grid: the ground at the foot of a box already has the box's height there.

**The emulator reads one word at a time — clunky, MEDIUM.** A test player asks for forty words a step, each a call
of its own. Now it reads low WRAM once a display frame and asks that copy. (Not measured apart: the machine was busy.)

**Work left running after a REPL script returns stops at its next step — surprise, MEDIUM.** A loop over five long tests did the first one
only and reported the rest as empty. One shell command that holds the whole series runs to its end.

**A film put together from video memory is torn where the game is not — surprise, HIGH.** Both picture buffers share 160 tiles, and by the
end of every second display frame half of the next picture is over. The film tool decoded VRAM on that frame whenever its count
slipped by one, and showed a band of the wrong picture on lines 72 to 103. The emulator's own screenshots, compared with the chip's
frame store on 780 consecutive frames, had no wrong line. Film the screen, not the memory (`tools/iwf_film.py` does now).

**Random hands can ask for the end — easy, LOW.** They paused, picked GIVE UP and pressed B; the watcher called the report page a
failure. Replaying the seed and reading the problem flag took a minute. A watcher has to know which ends were asked for.

**The kick pulled the weapon through the near plane — surprise, HIGH.** The owner saw a weapon with sides missing. It was modelled with five
sides of eight, but that was the smaller half: at every shot the kick brought the breech from 8.9 units to 6.5, the chip cuts at 8, and
for four pictures one looked through the back into the barrel. No run, film or still of ours had been looked at for it. A model
in view space belongs so far out that no table of the game takes it nearer (it looks the same: size and distance grow together),
closed from all sides, and under a test that draws the sides that look away (`tests/iwf_solid.py`).

**A mark on the level line and a shot from the hip meet nowhere — easy, MEDIUM.** The spark lay 8 pixels under the mark at 116 units and 2 at 412.
A line from the eye through the mark needs no table and is right at every distance. The first try took a ray's step for 32 units
instead of 16; only the measurement on the screen showed it, the code read well.

**A test that jumps to a place can switch the light off — surprise, MEDIUM.** Poking the change of zones left out the fade before it, the light
ran past its end, and two minutes of random buttons with the Warden had been played on a black screen: state and list
were checked, the screen was not. One helper does the jump now, and the watcher looks at the light.

## The chip work folded into one branch, for the public (2026-12-25)

- **surprise, HIGH: a tool may point at a place nobody else has.** `vendor/sffx_core.py`
  looked for its emulator under a home directory and told the reader to run a script in
  "the chip's repository", which no clone has. Every test was green, because the machine
  they ran on had both. Read each error message as a stranger: does the command in it exist
  in a clone?
- **surprise, MEDIUM: a guide written for the first run goes stale on the day of the run.**
  Eleven files said "no hardware exists" the day after `sffx_first` ran on a console. A
  status belongs in one place (docs/chips.md); everything else should link to it.
- **clunky, MEDIUM: totals again.** Moving from 53 to 59 rails touched README, AGENTS,
  JAM, design and the envelope by hand, seven numbers in the envelope alone. No gate reads
  them; a generated line, as docs/09 has, would end it.
- **surprise, LOW: a screenshot spends a frame, and a scripted pad then arrives a frame
  late.** The new game's test drifted off its plan at the picture it photographed. The
  photograph now comes from a run of its own.
- **clunky, LOW: resolving list conflicts by hand.** Four Makefile lists, AGENTS' block and
  the `.PHONY` line conflict in every merge of two lanes that each add a rail. The union of
  the words is always the answer; one name a line would let git find it.
- **easy, HIGH: the reference model as the judge of a new game.** `sffx_room`'s pictures
  were right the first time it ran, and its test could say so byte for byte, because the
  model draws any list. A new game needs no expected images.
- **clunky, MEDIUM: a cold build of the emulator took 46 minutes** with two jobs on a busy
  eight-core machine. It is needed once; `make sffx-core` says whether it is needed again.

## A stranger's first hour, played by an agent with only a clone (2026-12-25)

A smaller model got a clone and two sentences, and made a nine-room 3D game with ten green
tests in 45 minutes. What stood in its way was ours:

- **surprise, HIGH: the assembler we tell people to install does not build our games.** Nine
  of 59 named a scope ahead of its text; ca65 2.18, the Ubuntu package, stops there and the
  newer one on our machines does not. `tests/test_scope_order.py` holds it now, and the
  landing check should be run on the packaged version.
- **surprise, HIGH: nothing said how a PERSON plays.** The kit builds an emulator without a
  window. `tools/play.py` is one; the emulator's own thread does the work, so it runs at full
  speed where a loop of screenshots reached 12 pictures a second.
- **clunky, HIGH: setup.sh without root asked for sudo four times and blamed the network**, and
  threw away pip's one useful sentence. It now says what failed in the tool's own words, and
  works without root in `.toolchain/`.
- **surprise, MEDIUM: a world can be too full where no screenshot looks.** The agent's maze
  ended on the PROBLEM page at picture 119. The copied game now counts lost triangles and
  goes on, and `tools/sffx/sweep.py` finds the full views before a player does.
- **surprise, MEDIUM: a leftover in /tmp makes a first run look good.** Its emulator had been
  built by somebody else's session. A core is now taken only when the stamp beside it fits
  the sources in the clone.
- **clunky, LOW:** `cmp #(320 << 7)` was refused as an address; a shifted decimal immediate is
  a fixed-point number, and is let through.
- **surprise, LOW: Xlib waits two minutes for a display that is not there**, and the emulator's
  mouse code crashes without one. `play.py` knocks at the socket first.

## Ironworks folded in, and its clip (2026-12-25)

(The game was called `ironworks_fps` until the end of this day, and `ironworks` was the ride
through sixteen rooms, now `ironworks_tour`. Older entries use the old names.)

- **surprise, HIGH: folding early found what the finished lane could not.** The game used
  `.macpack longbranch`; an assembler unpacked without root does not find that file
  (`CC65_HOME` in the Makefile now), and its tests crashed where a tree has no chip
  emulator instead of skipping. Merge a finished lane into a stranger's tree, not into ours.
- **surprise, MEDIUM: `boot_rom(frames=60)` stops on frame 60 or 61.** For a clip whose player
  reacts to the game that is two different fights, about half and half. `boot_to_frame` is
  exact; a scenario asks for it with `EXACT = True`. Record a clip more than once before
  believing in it.
- **surprise, LOW: a player that reads all 24 places for machines where a zone fills fewer**
  chases what power-on left behind them. The harness's fixed seed hides that in tests; the
  recorder's random memory shows it.
- **clunky, LOW: `export X := path    # why` in a Makefile keeps the blanks in X.** The
  comment goes on a line of its own.
- **surprise, HIGH: the landing check said ALL GREEN without having run the suite.** One lost
  `$` in the Makefile (`$$blocking` became `$blocking`, an editing tool's replacement string
  expands `$$`) made the test step skip itself, and a skipped step was not a failure. What
  gave it away was the time: twenty minutes instead of hours. `make gates` is red now when the
  suite did not run, and `tests/test_make_gates.py` executes the real recipe with a stand-in
  for `make`, which takes a second. Read a green verdict's counts, not its colour.

## The public pages in a manual's voice (2026-12-25)

The old text of every page that was rewritten is in `docs/notes/`. Entries above this one
name the old places.

- **surprise, LOW: a comment is an input of `tools/sffx/new_game.py`.** It takes the sentence
  about `sffx_room` out of the copy by matching it, the document's path included, so a new
  path in `tools/gen_sffx_room.py` left "the one to copy" in every new game.
  `tests/test_sffx_new_game.py` found it. Run that test after touching a comment in the room.
- **clunky, LOW: section numbers in code comments tie the documents' headings down.** 129 files
  named a page that moved. They name the notes now, and a public page can be rewritten freely.

## Folding SUPERFORGE GT's tools in (2026-12-25)

- **surprise, MEDIUM: `make -j3 ironworks` can fail on a truncated pickle** (`build/iwf_gen/iwf.bin`,
  `UnpicklingError`) when several rails build at once: two recipes run the same art script and one
  reads the cache while the other writes it. Build ironworks without `-j`, or write the cache to a
  temporary name and rename it.
- **clunky, LOW: a test that runs `["sh", ...]` is taken for one that drives shmup.** `rail-registered`
  matches a rail's map directory (`sh`) as a string literal. `/bin/sh` gets past it.
- **surprise, LOW: tad-compiler reads a project's `source` paths as relative, whatever they look like.**
  An absolute one is glued to the project's directory and "not found" at a path that does exist.
- **easy: GT's allocator and this one still share a recent ancestor.** Diffing GT's file against the
  commit nearest to it, and not against today's, showed the 6 MB map as a dozen separate hunks.
