# `vendor/tad` — Terrific Audio Driver ca65 API (vendored, **MODIFIED**)

Two files from https://github.com/undisbeliever/terrific-audio-driver
(`audio-driver/ca65-api/`), © Marcus Rowe, **Zlib licence** — SPDX headers
intact.

> **THIS IS AN ALTERED VERSION OF TERRIFIC AUDIO DRIVER, NOT THE ORIGINAL.**
> Zlib licence clause 2 requires an altered source to be plainly marked as
> such, so it is marked here, in `docs/92_provenance_audit.md`, in the header
> of each patch under `patches/`, and inside the changed code itself. Do not
> report behaviour of this build to upstream as if it were theirs.

**Based on upstream commit `822164b` = `v0.3.0-48-g822164b`**, fetched fresh
from upstream on 2026-07-30 — a copy of a copy is not a provenance source, so
the bytes came from the project that publishes them.

| file | sha256 AS VENDORED (upstream, before our patches) | sha256 NOW |
|---|---|---|
| `tad-audio.inc` | `63782062d67c735ca2baa2c75c06413f222e6b8dd420b73a59ba6225befff088` | `fe5dd34e0bec16255778fb38d0a0ebf3e6776b4502c0d4d219767a84704fb794` |
| `tad-audio.s` | `3ee69484c61f831201031721982ac91dacbbca3d72b634b63cea1a1844a1c822` | `811b7ef924bd844f8bdda02b247bcb596971b3fcbc8d6f90cc7a041b88419f4a` |

Both columns are kept: the first is the provenance claim (these bytes came
from upstream), the second is what is on disk (and differs, deliberately).

## The fork, and why it exists

**`patches/0001-set-channel-detune.patch` adds ONE IO command to the driver:
`SET_CHANNEL_DETUNE` (command 22).** Upstream has no way to change a sound
attribute from the S-CPU while it is playing — every one of its eleven
commands is global (volumes, pause) or per-song (timer, channel mask). There
is no per-voice pitch control, so nothing driven by game state — an engine
note tracking speed, a doppler, a siren — can be expressed at all.

**What the patch does NOT add is the mechanism.** The driver already stores
`channelSoA_detune_l/h`, "an i16 VxPITCH offset added to every play_note or
portamento instruction", and already applies it. It was reachable only from
song bytecode (`set_detune`, MML `D`). The patch adds a doorway to a room
that was already built: the command packs a channel index and a 13-bit signed
detune into the two parameter bytes the IO protocol already carries, and
writes the two bytes the channel already has.

The protocol had room: the command field is 4 bits, so 16 slots, of which
upstream uses 11. This takes slot 22, patches 0002 and 0003 take 24 and 26; 28 and 30 remain free.

**Checked before forking, so the cost was known:** upstream at v0.4.2 — 96
commits past our pin — still has `TAD_IO_VERSION = 20`, `N_COMMANDS = 11` and
the same eleven commands. This is a design boundary upstream, not a version
lag, so bumping the pin would not have bought it.

**`TAD_IO_VERSION` is bumped 20 → 21 by the patch, and that is the safety
property that makes the fork carryable.** `tad-audio.s` exports the version
and the generated `tad_audio_data.asm` link-asserts against it, so a driver
and an API that disagree REFUSE TO LINK, by name. Rebuilding the export with
an unpatched compiler produces exactly that error rather than a subtly wrong
ROM. It was observed doing so during the port.

## Two switches, both off

SUPERFORGE GT needed more from the driver than the demos do. It is all here, and
none of it is in a ROM that does not ask: with neither switch `tad-audio.s`
assembles to the bytes it always did (`TAD_IO_VERSION` 21, patch 0001 only).

| assemble **both** audio objects with | you get | your export must come from |
|---|---|---|
| nothing | detune a music channel ([docs/101](../../docs/101_runtime_sound_attributes.md)) | a compiler with patch 0001 |
| `-D TAD_SUPERFORGE_FORK` | the pitch and volume of an effect while it plays; low-priority effects that give way; three more calls | a compiler with patches 0001, 0002 and 0003 (`TAD_IO_VERSION` 23) |
| and `-D TAD_SUPERFORGE_CHUNKS` | several sets of samples in one game, loaded with the song that needs them | the same, and an exporter of your own (below) |

"Both objects" are the wrapper (`engine/features/audio/tad_wrapper.asm`) and your
`main.asm`. An export and an API of different versions refuse to link.

**`patches/0002-set-sfx-pitch.patch`** (SUPERFORGE GT's engine voice):

* IO command 24, **`SET_SFX_PITCH`**: parameter 0 = VxPITCH bits 0..7,
  parameter 1 = `rcpppppp` (bits 8..13; `c` = sound-effect channel 8 / 9;
  `r` = release the effect). Ignored unless that channel is playing an
  effect. The pitch goes into the channel's voice shadow, marked dirty (the
  register follows at the next sfx tick, 8 ms at most), and is HELD: every
  later note of that effect takes it, until the channel starts another
  effect. The music channels' note path is untouched (the hold is tested in
  the sound-effect branch only).
* **The status ports**: the driver writes the one-channel effect id that sfx
  channel 8 / 9 is playing (`$ff` none) to its CPUIO2 / CPUIO3 — read by the
  S-CPU at `$2142` / `$2143`, ports upstream's driver leaves unused while it
  runs — after every IO command (before its acknowledgement) and after every
  sfx tick. So a game can tell which channel its effect is on, and whether an
  event has taken it.
* Five bytes of driver state in the last variable page (which grows by five:
  the first page is full). The driver binary with 0001 + 0002 is 3,327 B
  (upstream 3,218; 0001 alone 3,244).

**`patches/0003-set-sfx-volume.patch`** (SUPERFORGE GT's rivals):

* IO command 26, **`SET_SFX_VOLUME`**: parameter 0 = the volume (0..255, as
  the `set_volume` instruction), parameter 1 = `0c000000` (`c` = sound-effect
  channel 8 / 9). Ignored unless that channel is playing an effect. It writes
  the channel's volume and marks it dirty: the voice's VOL_L / VOL_R follow
  (with the pan and the global sfx volume) at the next sfx tick. It shares
  `SET_SFX_PITCH`'s channel decode (the carry tells the two apart).
* **A low-priority effect gives way**: when both effect channels are busy, a
  channel playing a low-priority effect is given to the new effect, whatever
  its class. Upstream drops a new low-priority effect there and picks between
  two interruptible ones by their remaining ticks — which, with GT's
  256-second engine note on one channel and the rivals' on the other, would
  have given an event the ENGINE's channel (it started first). A channel
  whose effect is not a one-channel effect reports `$ff` and does not give
  way.
* No state. The driver binary is **3,366 B**; the driver's code bank,
  `CODE_ADDR` ($274) .. `CODE_END_ADDR` ($fa3), holds 3,375, so **9 bytes**
  are left. `tad-audio.s`'s sanity assert (upstream `< $d00`) is raised, in
  the fork build only, to that real bound (`<= 3375`); the driver's own
  `.codebank` refuses a larger one at its assembly.

With `TAD_SUPERFORGE_FORK`, the S-CPU API gains three calls (in
`tad-audio.s`, so the APU ports stay this file's alone):

* `Tad_QueueCommandIfIdle` — queue a command only if THIS frame's
  `Tad_Process` will send it: the command queue and the effect queue empty, a
  song loaded, the previous command acknowledged. Such a command never waits
  into the next frame, so it can never hold up a command queued after it.
* `Tad_GetSfxIds` — X = channel 8's effect id (low byte) and channel 9's
  (high), read twice for a stable value; carry clear while a song is not
  loaded or the last command is not yet acknowledged.
* `Tad_QueueSoundEffectIfIdle` (0003) — queue a sound effect only if THIS
  frame's `Tad_Process` will send it: both queues empty, a song playing (an
  effect is not sent while paused), the previous command acknowledged.

### Sample banks (`TAD_SUPERFORGE_CHUNKS`, CPU side only)

The driver and the loader on the audio CPU are not touched. `tad-audio.s` changes in
four places, each marked `SUPERFORGE FORK (sample banks)`:

* **`Tad_LoadSong`** looks the song up in `Tad_SongMask` (the banks that
  hold it, from the game's export). When the loaded bank (`TadSF_bank`, four
  words of low RAM your game claims, below) does not hold
  the song, it sets `RELOAD_COMMON_AUDIO_DATA` and records the song's home
  bank (`Tad_SongBank`). The next load then re-sends the common data, as
  upstream's `Tad_ReloadCommonAudioData` would.
* **`TadPrivate_Loader_TransferData`** sends an item as a list of chunks.
  Your export's `LoadAudioData` returns the first chunk and leaves the rest in
  `TadSF_chunkNext` / `TadSF_chunkCount`. Where the transfer would have
  ended, the loader waits for the last word's acknowledgement and continues
  with the next chunk, in the same frame, within the frame's byte budget
  (`TadSF_budget`). The audio CPU sees one unbroken stream.
* **`Tad_IsLoadingCommonAudioData`** (new, exported): carry set while the
  state is `WAITING_FOR_LOADER_COMMON` or `LOADING_COMMON_AUDIO_DATA`. A bank
  reload takes many frames, and the driver plays no sound effect while it
  runs; the game uses this to finish a menu page's reload behind the blank
  screen while leaving a song-only load alone.
* **Upstream's early-out** on an unacknowledged spinlock became a forward
  branch round a `clc / rts`: the routine outgrew the short branch.

Your game brings two things. Eight bytes of low RAM, claimed by a feature of its own:

```toml
[[claims.wram]]
name = "tad_banks"
bytes = 8
at = 0x1EF0
```

and an export with `LoadAudioData`, `Tad_SongBank`, `Tad_SongMask`, `Tad_BankBit` and
`Tad_ChunkTable` (their formats are at the top of `tad-audio.s`). GT's exporter is not in
this repository, it is built around that game's songs and ROM windows: read
`tools/fgt/audio_banks_export.py` in [sf-gt](https://github.com/jreinach-alt/sf-gt). Its one
rule to remember: two consecutive words must never carry the same spinlock value across a
chunk seam, and every chunk but an item's last is even.

## Rebuilding the patched driver

The export under `assets/audio/export/` is checked in, so this is only needed
when the driver itself changes.

```bash
git clone https://github.com/undisbeliever/terrific-audio-driver.git /tmp/tad
git -C /tmp/tad checkout 822164b
git -C /tmp/tad apply /path/to/vendor/tad/patches/0001-set-channel-detune.patch
# only for a game built with TAD_SUPERFORGE_FORK:
#   git -C /tmp/tad apply /path/to/vendor/tad/patches/0002-set-sfx-pitch.patch
#   git -C /tmp/tad apply /path/to/vendor/tad/patches/0003-set-sfx-volume.patch
# the SPC700 assembler is a crate INSIDE that repo — no external toolchain
make -C /tmp/tad/audio-driver              # -> audio-driver.bin (3,244 B)
cargo build --release --manifest-path /tmp/tad/Cargo.toml -p tad-compiler
```

`tad-compiler` embeds `audio-driver.bin` via `include_bytes!`, so the export
carries the patched driver. The compiler has its own `assert!(TAD_IO_VERSION
== 21)` (patched from 20) — a third place the version mismatch is caught, and
it fails the Rust build rather than producing a bad blob.

## What these are, and what is deliberately NOT here

`tad-audio.s` is the S-CPU side of the driver: the loader handshake,
`Tad_Init` / `Tad_Process` / `Tad_LoadSong` and the queue API. It places its
CPU-side state itself — **16 bytes via `.bss` and 2 bytes via `.zeropage`**
— which in this repo land in allocator-pinned claims (the `audio` feature's
`tad_bss` / `tad_zp`; see `engine/features/audio/`). The lderror asserts in
the audio feature's wrapper refuse the build if the linker and the
allocator ever disagree.

The SPC700 loader + driver **binaries** are not here — `tad-compiler
ca65-export` embeds them in the audio-data blob under `assets/audio/`
(loader at offset 0, driver at offset 116, exported as `Tad_Loader_Bin` /
`Tad_AudioDriver_Bin` by the generated `.asm`). Regeneration instructions
live in `assets/audio/README.md`.

## Rules

- **Do not modify these files.** All SuperForge adaptation (memory-map defines,
  segment names, integration asserts) lives in the SuperForge-authored wrapper
  under `engine/features/audio/` — the file that `.include`s `tad-audio.s`.
- These files are outside the `no_literals` scan scope by placement
  (`vendor/` is not in any game's ASM list) — deliberate: they are
  upstream-pinned, not hand-authored engine ASM.
- To upgrade TAD: pick the new upstream commit, re-copy both files, update
  the pin + hashes here, and re-run the audio run-gate — API/driver
  compatibility is proven by the loader handshake + audible-playback test,
  never assumed (`TAD_IO_VERSION` is additionally link-asserted between the
  generated export and `tad-audio.s`).
