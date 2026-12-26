# The sample library: new songs start here

Fifty instruments and drums from SUPERFORGE GT's soundtrack, ready for a [Terrific Audio Driver](../README.md) project.
Take the entries you want from [`instruments.json`](instruments.json) into your `.terrificaudio` file (their `source` is
relative to this folder), and only those: a song pays for what its project lists, out of 65,536 bytes of sound memory.
For drums, IRONWORKS' gated kit (`tools/iwf_sound/kit.py`, samples in `assets/audio_iwf/samples`) is the big one.

Riffs drive an action song; keep the lead round and a notch under the band; save the guitar for entrances and impact.

A range is octaves in MML. A drum plays with `s0`, `s1`...: the same sample at another speed. Size is bytes of sound memory.

| name | good for | range | size |
|---|---|---|---|
| `synth_bass` | driving bass lines | o1 to o3 | 729 |
| `acid_muted` | off-beat synth bass, techno | o2 to o5 | 324 |
| `acid_bright` | the same synth, open: sharp, use it as a spice | o2 to o5 | 1,764 |
| `lib_slap` | funk, a rounder slap | o1 to o3 | 1,809 |
| `slap_bass` | funk, first version | o1 to o3 | 999 |
| `upright_bass` | walking bass, quiet songs | o1 to o3 | 900 |
| `gtr_muted` | riffs, palm-muted | o3 to o5 | 882 |
| `gtr_bright` | the bright notes of a riff | o3 to o5 | 882 |
| `gtr_ring` | high notes that ring | o3 to o5 | 882 |
| `electric_guitar` | clean picking | o2 to o5 | 2,052 |
| `gt_guitar_mute` | a plain muted guitar | o2 to o5 | 648 |
| `distortion_guitar` | power chords: entrances and impact | o1 to o4 | 2,709 |
| `lib_gtr` | the same, fuller | o2 to o4 | 1,629 |
| `lib_sax` | the tune: warm and round | o2 to o6 | 918 |
| `lib_clarinet` | a tune that sits back; arpeggios | o2 to o6 | 621 |
| `saxophone` | a lead that must cut through effects (bright up high) | o2 to o6 | 1,449 |
| `clarinet` | the same (bright up high) | o2 to o6 | 1,152 |
| `trumpet` | fanfares, short calls | o2 to o5 | 2,169 |
| `gt_lead_pulse` | a chip-style pulse, 36 bytes | o2 to o6 | 36 |
| `brass_section` | big hits, entrances | o2 to o5 | 6,777 |
| `french_horn` | slow tunes, sunsets | o2 to o6 | 972 |
| `violin` | held chords, strings | o2 to o5 | 1,170 |
| `gt_strings` | a soft pad | o2 to o5 | 1,152 |
| `lib_organ` | the same through a hot amplifier | o2 to o5 | 900 |
| `rock_organ` | vamps, a lift under a chorus | o2 to o5 | 1,269 |
| `gt_bell` | sparkle, a vibraphone | o2 to o6 | 612 |
| `tubular_bell` | one stroke at a new section | o2 to o6 | 3,105 |
| `gt_sine` | beeps | o3 to o7 | 18 |
| `chord_maj7` | a major seventh chord on one channel | o2 to o4 | 1,152 |
| `chord_m7` | a minor seventh chord | o2 to o4 | 1,440 |
| `chord_m7b5` | a half-diminished chord | o2 to o4 | 720 |
| `chord_quartal` | an open, floating chord | o2 to o4 | 1,296 |
| `acid_stab` | minor seventh stabs on one channel | o2 to o4 | 1,440 |
| `kick` | the beat | drum: s0 | 2,880 |
| `lib_kick` | the beat, smaller | drum: s0 | 1,080 |
| `acid_kick` | a harder, shorter kick | drum: s0 | 1,152 |
| `snare` | two and four | drum: s0, s1 | 3,600 |
| `lib_snare` | the same, tighter and smaller | drum: s0, s1 | 1,512 |
| `gt_clap` | a smaller clap | drum: s0 | 1,080 |
| `clap` | two and four, dance | drum: s0 | 1,800 |
| `tom` | fills | drum: s0, s1, s2, s3 | 3,600 |
| `gt_tom` | a smaller tom | drum: s0, s1, s2, s3 | 1,440 |
| `closed_hat` | eighths and sixteenths | drum: s0, s1 | 1,530 |
| `open_hat` | the off-beat | drum: s0, s1, s2 | 5,400 |
| `gt_hat_closed` | a tiny hat | drum: s0, s1 | 432 |
| `crash_cymbal` | bar one of a section | drum: s0, s1, s2 | 4,464 |
| `gt_cymbal` | hats and crashes from one loop (by envelope) | drum: s0, s1, s2 | 2,304 |
| `shaker` | sixteenths under a groove | drum: s0, s1 | 1,350 |
| `gt_rim` | rim clicks | drum: s0, s1 | 270 |
| `wood_block` | ticks, clocks | drum: s0, s1 | 1,260 |

**Pitch table.** The driver has one table of 256 pitches for a whole project. Instruments at 125, 250, 500 and 1000 Hz share
a run of it. `brass_section`, `rock_organ`, `slap_bass`, `trumpet`, `tubular_bell`, `violin` and `gt_strings` each need
their own, so use a few of them at a time.

**Where they come from.** Every one is computed from numbers. Nothing is sampled, recorded, downloaded or ripped.
[NOTES.md](NOTES.md) has the whole story, file by file. `tools/audio_library/` makes the `gt/` samples and derives the
`lib_`, `gtr_` and `acid_` voices from the library's own files; run again, it writes the same bytes.
