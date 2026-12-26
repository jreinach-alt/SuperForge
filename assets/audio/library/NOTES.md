# `assets/audio/library`: the library voices of the swapped songs

> **Working notes, brought over from SUPERFORGE GT** ([sf-gt](https://github.com/jreinach-alt/sf-gt)), where these
> samples were made. The short page is [README.md](README.md). Paths under `../songs/`, `../samples/`, `../banks.json`,
> `docs/fgt/` and the test and bank tools named here are in that repository.

These BRR samples are the instruments of the owner's instrument swap: every
GT song was re-voiced from this project's synthesised samples onto the
instrument library of the sibling dungeon-crawler project. Each one is a
per-song TAD project in `../songs/<song>/`. `garage` and `results` play the
swap's projects as they were; `title` plays the recomposed title (int24,
"The title's voices" below); the six race songs play the
composer's recomposition of the swap, each in a bank of its own with its own
`win` and `lose` (each folder's `CHANGES.md` says what changed and why: no
stored sample was edited). Sample banks: `../banks.json`,
`tools/fgt/audio_banks.py`.

## Provenance: synthesised, like everything else here

**No sampled, recorded, downloaded or ripped audio is used.**

- **The library.** The sibling project's script `tools/gen_library_audio.py`
  computes every sample in the library from numbers: a table of per-instrument
  sizes and envelope figures, plus published acoustic facts that the
  library's manifest cites for each instrument. Its engines never read audio.
- **The numbers.** The table of sizes and envelope figures was measured from
  retail titles' sample sets. Only the measurements were kept, never sample
  data.
- **The novelty gate.** Every library sample passed it: it is compared, by
  numbers only, with every sample of the survey those measurements came from,
  and must not resemble any of them. All 23 library instruments behind the
  files here pass (`pass` for each, at the library's thresholds). `clap`,
  the last added (libswap round 2), reads `pass` in the library's gate
  record (`novelty.json`): a head similarity of 0.212 against the 0.45
  threshold, and no cycle or long measure (a one-shot).
- **The swap.** `swap.py`, the swap's own script in the sibling project,
  turned library instruments into these files in one of three ways:
  - **copy**: byte for byte the library's file;
  - **rebuilt**: the library recipe's output, re-pitched by the swap so
    that every note the old voice played stays under the S-DSP's 4x pitch
    ceiling (band-limited, the loop kept whole cycles), and level-trimmed;
  - **chord**: a four-note voicing rebuilt from the library's
    `electric_piano` cycle (its partials, summed at the old chord sample's
    four ratios).

  A looped file starts with a 2-byte loop-point header (the loop block's byte
  offset).
- **Copied here.** The files are copies, kept here so this repository builds
  without the sibling one.

| file | bytes | md5 | from | how | library confidence |
|---|---|---|---|---|---|
| `brass_section.brr` | 6,779 | `8985f4cacef489d304ea9c4c7a40a9be` | brass_section | copy | low |
| `chord_m7.brr` | 1,442 | `5748d90bb3316bef50a68e404bbb71bf` | electric_piano | chord | low |
| `chord_m7b5.brr` | 722 | `b44304913df0db089d5a4fb9de223e79` | electric_piano | chord | low |
| `chord_maj7.brr` | 1,154 | `e6710e9d494d76e1ce54a323ad4ee5a3` | electric_piano | chord | low |
| `chord_quartal.brr` | 1,298 | `d9386f6cdd2cf194fc124f1c6a775917` | electric_piano | chord | low |
| `clap.brr` | 1,800 | `d8df73ea5c93a300239c6b5fa0986f4d` | clap | copy | medium |
| `clarinet.brr` | 1,154 | `d640bbf60fa1cd70e450e8dc6e4a5757` | clarinet | rebuilt | medium |
| `closed_hat.brr` | 1,530 | `a405d38173049a12ebd30baf5ae08ef8` | closed_hat | rebuilt | medium |
| `crash_cymbal.brr` | 4,466 | `4fa9bcc91b8de833908350aa36174c8d` | crash_cymbal | copy | medium |
| `distortion_guitar.brr` | 2,711 | `c36f7fe87f52f1081a24bb5e8b6b15b7` | distortion_guitar | rebuilt | medium |
| `electric_guitar.brr` | 2,054 | `1c55108bce335fd6b5788ba91cd10d03` | electric_guitar | rebuilt | low |
| `french_horn.brr` | 974 | `13af2f459cad7e19d33ddf2f48bfb289` | french_horn | rebuilt | medium |
| `kick.brr` | 2,880 | `e865e43fe5630541e7b492f6c558ce05` | kick | copy | medium |
| `open_hat.brr` | 5,400 | `2b07670e26ad9461501862f887b4a050` | open_hat | copy | medium |
| `rock_organ.brr` | 1,271 | `46fa6e414fc4538c4a5926a9bf84837e` | rock_organ | copy | high |
| `saxophone.brr` | 1,451 | `34139946bc6c682a712c64407d0ca24b` | saxophone | rebuilt | low |
| `shaker.brr` | 1,350 | `3e508cbce9c5cb25520ed39eefb6a2e9` | shaker | rebuilt | medium |
| `slap_bass.brr` | 1,001 | `6d3886dbf9ca0b29329585a467bae158` | slap_bass | rebuilt | low |
| `snare.brr` | 3,600 | `a7ca16fb67d9924d1a06387115884e65` | snare | copy | medium |
| `synth_bass.brr` | 731 | `e2213744fc0a3964237ae0ee717f9743` | synth_bass | rebuilt | high |
| `tom.brr` | 3,600 | `db6da5baff6435dedd954be0834a15ae` | tom | copy | medium |
| `trumpet.brr` | 2,171 | `888a629693b94512d598ba293c79b055` | trumpet | copy | medium |
| `tubular_bell.brr` | 3,107 | `11dff5d61a3aa56d1812b931e6451514` | tubular_bell | copy | medium |
| `upright_bass.brr` | 902 | `b5fc85d868bd12c4626aee980a17d8ab` | upright_bass | rebuilt | medium |
| `violin.brr` | 1,172 | `95b65dd94eb9a1af7651758558f8da23` | violin | rebuilt | medium |
| `wood_block.brr` | 1,260 | `668c2cdc0a25afa2efb7211b0b66e0de` | wood_block | copy | low |

"Library confidence" is the library's own grade of how well the recipe
pins down the instrument's defining character. `low` means that character is
itself estimated, or rests on few measurements. It is not a provenance grade.

## The title's voices (int24): `src/` and `lib_*.wav`

The title (`../songs/title/`, "Lights Out" recomposed: the hook on a
saxophone, a rock organ's lift and vamp) plays six voices derived from six
library samples, and six of the game's own older samples (`../samples/`:
`hat_closed`, `cymbal`, `tom`, `clap`, `guitar_mute`, `strings`). The owner
chose this version by ear; the derived voices ship exactly as they were made
(branch `claude/fgt-title-theme`, `228b06e4`).

- **`src/*.brr`** are byte copies of six library samples as the library
  stores them (the same provenance as above: computed from numbers, nothing
  sampled). Three are also the swap's copies above (`kick`, `rock_organ`,
  `snare`: the same bytes); the other three are the library's own files, which
  the swap rebuilt for its songs (`saxophone`, `slap_bass`,
  `distortion_guitar`).
- **`lib_*.wav`** are what the title's project plays. `tools/audio_library/library_voices.py`
  decodes `src/` and writes them (numpy and the standard library, no random
  source; re-running it reproduces them byte for byte):

  ```bash
  python3 tools/audio_library/library_voices.py assets/audio/library
  ```

  It re-pitches each pitched voice onto the game's 250 Hz grid with a
  one-cycle loop (the organ's: two), keeps the saxophone's formant where the
  library's sample has it, overdrives the organ (`tanh`), and stores the kick
  at 12 kHz and the snare at 24 kHz (closed at 112 ms). The script's header
  says why each step.

| file | bytes | md5 | from | what was done | library confidence |
|---|---|---|---|---|---|
| `src/distortion_guitar.brr` | 3,449 | `863e48f9d12c06edaf9e9836830267c1` | distortion_guitar | copy | medium |
| `src/kick.brr` | 2,880 | `e865e43fe5630541e7b492f6c558ce05` | kick | copy | medium |
| `src/rock_organ.brr` | 1,271 | `46fa6e414fc4538c4a5926a9bf84837e` | rock_organ | copy | high |
| `src/saxophone.brr` | 3,287 | `50894961af5fbaf5f6e0b14e6afebcfa` | saxophone | copy | low |
| `src/slap_bass.brr` | 3,179 | `f2e9af9c5a8bf5501266f7b681702160` | slap_bass | copy | low |
| `src/snare.brr` | 3,600 | `a7ca16fb67d9924d1a06387115884e65` | snare | copy | medium |
| `lib_gtr.wav` | 5,836 | `f7e75e5cf66d7059a8f732b92e65c1ff` | `src/distortion_guitar.brr` | re-pitched 196.319 to 250 Hz, one-cycle loop (1,629 B of BRR) | |
| `lib_kick.wav` | 3,884 | `15bf3fa2843877e233e5a6d9dad9a6fe` | `src/kick.brr` | stored at 12 kHz (1,080 B of BRR) | |
| `lib_organ.wav` | 3,244 | `8147b7c79ea966de2e7c5f6807a2c17c` | `src/rock_organ.brr` | re-pitched 262.295 to 250 Hz, two-cycle loop, overdriven (900 B of BRR) | |
| `lib_sax.wav` | 3,308 | `ccb177708172322c237c7a6a1b94bde1` | `src/saxophone.brr` | re-pitched 220.690 to 500 Hz, formant kept, one-cycle loop (918 B of BRR) | |
| `lib_slap.wav` | 6,476 | `9c8d09294f971c56ba17742e1c6db43d` | `src/slap_bass.brr` | re-pitched 82.192 to 125 Hz, one-cycle loop (1,809 B of BRR) | |
| `lib_snare.wav` | 5,420 | `3aa370b47e5ecf1e88a3bf5170280177` | `src/snare.brr` | stored at 24 kHz, closed at 112 ms (1,512 B of BRR) | |

## The acid-techno song's voices (`race_m`): `acid_*.wav`

`race_m` (`../songs/race_m/`, an early-1990s acid-techno race song, in the
preview heard on NEON HARBOR) is built from one synth tone that a note can
play "muted" or "bright": the sound of a single-oscillator bass synthesiser
with its low-pass filter nearly shut, or snapped open on an accent. The
S-DSP has no filter a voice can move, so the two filter settings are two
samples of the same tone. Its chord stab is a chord of that tone, and its
kick is the library's kick driven harder. All four are derived from two of
the swap's files above (`synth_bass.brr`, `kick.brr`: the same provenance,
computed from numbers, nothing sampled).

`tools/audio_library/acid_voices.py` decodes the two files (with
`library_voices.py`'s decoder) and writes the wavs (numpy and the standard
library, no random source; re-running it reproduces them byte for byte):

```bash
python3 tools/audio_library/acid_voices.py assets/audio/library
```

It takes one cycle of the synth bass, overdrives it hard (`tanh`, as the
title's organ is overdriven) so that it is nearly a pulse wave, and puts a
resonant low-pass over its harmonics, the cutoff counted in harmonics of the
note so the colour is the same on every key. The attack is synthesised with
the cutoff moving and ends on the loop's own cutoff and phase. Every loop is
whole 64-sample cycles (500 Hz, on the pitch table's 250 Hz grid). The
script's header says why each step.

| file | bytes | md5 | from | what was done | library confidence |
|---|---|---|---|---|---|
| `acid_muted.wav` | 1,196 | `43974c0b6111d2c2dd8b2ffb2e921144` | `synth_bass.brr` | one cycle, overdriven; the filter nearly shut (cutoff at harmonic 3.3), a 16 ms pluck; a one-cycle loop at 500 Hz (324 B of BRR) | |
| `acid_bright.wav` | 6,316 | `84dfacc0f616a484641f6a1db24f9968` | `synth_bass.brr` | the same cycle; the filter falling from harmonic 10.5 to 4.4 in 96 ms with a resonance, then held; a one-cycle loop at 500 Hz (1,764 B of BRR) | |
| `acid_stab.wav` | 5,164 | `811ca8623d7827a313e77d8be886393f` | `synth_bass.brr` | four notes of the same cycle at 10 : 12 : 15 : 18 (a minor seventh chord), the filter falling from harmonic 7 to 3.4 in 60 ms; a ten-cycle loop, root 500 Hz (1,440 B of BRR) | |
| `acid_kick.wav` | 4,140 | `629d8b72e9a310a1d909f17598e4b9c8` | `kick.brr` | read 1.25 times faster, overdriven, kept to 25 Hz - 6 kHz, stored at 16 kHz (1,152 B of BRR) | |

### The hook's voices (`race_m`, the accent's fix on another instrument): `gtr_*.wav`

The owner found the acid synth's bright accent too sharp. In this version
the hook is played on an electric guitar (the bass and the chord stab are
still the acid tone above; `acid_bright.wav` is no longer loaded by the
song and is kept for the comparison). The three voices are derived from one
of the swap's files above, `electric_guitar.brr` (the same provenance:
computed from numbers, nothing sampled), by `tools/audio_library/guitar_voices.py`
(numpy and the standard library, no random source; re-running it reproduces
them byte for byte):

```bash
python3 tools/audio_library/guitar_voices.py assets/audio/library
```

It decodes the file (`library_voices.py`'s decoder and resampler), moves it
onto the 500 Hz grid with its picked attack and a one-cycle loop, and puts
it through a soft saturation (`tanh`, 8x oversampled, band-limited): the
string picked hard. `gtr_bright` is that tone; `gtr_muted` is the same
samples through one low-pass pole (the string damped). There is no filter
sweep and no resonance in either. `gtr_ring` is `gtr_bright` with the top of
its picked attack brought down onto the loop's level: the library's attack
carries upper partials for its whole 47 ms and the loop has none, so a high
note that is held started bright and switched to round 30 ms in (the owner:
"starts a bit harsh"); the notes that ring on high take this sample. The
script's header says why each step.

| file | bytes | md5 | from | what was done | library confidence |
|---|---|---|---|---|---|
| `gtr_muted.wav` | 3,180 | `77b0453fe09ff1c7c71acc87d4f2f890` | `electric_guitar.brr` | re-pitched 250 to 500 Hz with its attack, one-cycle loop; soft saturation (`tanh`, drive 3); one low-pass pole at 1.5 kHz (882 B of BRR) | |
| `gtr_bright.wav` | 3,180 | `ff39a4be1bae31e8a39809a1844e14c1` | `electric_guitar.brr` | the same, without the low-pass; stored 4 dB under the ceiling so the two are level (882 B of BRR) | |
| `gtr_ring.wav` | 3,180 | `42c09f7368e338776c869f1c4bffc3ca` | `electric_guitar.brr` | `gtr_bright` with its attack softened above 3.2 to 4.2 kHz (at the stored pitch): what the attack has over the loop there is cut to 15 % at the first instant and to nothing by the loop point; the loop is the same (882 B of BRR) | |

`tests/test_fgt_audio_banks.py` holds every file in the four tables to its
checksum.

## The front end's softer leads (2026-12-23): `lib_sax.wav` and `lib_clarinet.wav` in `garage` and `results`

Before the game went public, the owner asked whether any music was too
shrill for a typical listener.
The measurements are in `docs/fgt/soft_leads.md`. The bright songs owed it
to two of the swap's voices, `saxophone.brr` and `clarinet.brr`. Each is
the library's instrument re-pitched straight up to 500 Hz (2.27x and
2.14x), so its formant went up with it: at G5 the swap's saxophone puts
47 % of its tone between 2 and 5 kHz, and its clarinet 32 %. The menus
play with no sound effects over them, and the owner wants them closer to
elevator music than to a lead that has to cut through engines. So `garage`
and `results` now play:

- the title's saxophone, `lib_sax.wav` (above: the formant kept; 13 % at
  G5), in place of `saxophone.brr` (`lead_saw_round`);
- a clarinet PLAYED SOFTLY, `lib_clarinet.wav`, in place of `clarinet.brr`
  (`lead_pulse_round`, `lead_pulse`). It is the same straight re-pitch as
  the swap's, then a gentle low-pass at the stored pitch
  (1 / sqrt(1 + (f / 1200 Hz)^4): the fundamental kept, the second partial
  at 0.82, the third at 0.54; 12 % at G5). Keeping its formant was tried
  first: the library's clarinet is strongest at 2-3 kHz, and the formant-kept
  voice was brighter (83 % at G5), not softer.

`tools/audio_library/library_voices.py` writes `lib_clarinet.wav` with the title's
voices (the six above re-run byte for byte). Its source is a byte copy of
the library's clarinet, `src/clarinet.brr` (the provenance above: computed
from numbers, nothing sampled). The race songs keep the swap's voices:
they play under the engines.

| file | bytes | md5 | from | what was done | library confidence |
|---|---|---|---|---|---|
| `src/clarinet.brr` | 2,477 | `7881eb5b8dd509382b92bfd6c2e63570` | clarinet | copy | medium |
| `lib_clarinet.wav` | 2,252 | `7acffb83ab7c01d8afe587c766264cea` | `src/clarinet.brr` | re-pitched 233.577 to 500 Hz, one-cycle loop, low-passed at 1.2 kHz stored (621 B of BRR) | |
