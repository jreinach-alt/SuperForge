# IRONWORKS: the sound bank

39 effects and four pieces for the console's own sound chip, all made from arithmetic by `tools/iwf_sound`. No sample is recorded.
The project is `assets/audio_iwf/iwf.terrificaudio`, its ca65 export `assets/audio_iwf/export`.

    sh tools/iwf_sound/build.sh TAD_COMPILER [OUT_DIR]      rebuilds samples, scores, project, export (and a player ROM in OUT_DIR)

The compiler must be the one with our driver patch (`vendor/tad/README.md`). Do not edit the .mml, sound-effects.txt or project
files: `gen_songs.py`, `gen_project.py` and `gen_samples.py` write them.

## Putting it in the game

1. `globals`: add `"audio"` and `"iwf_tad_rom"`. The export is 38,435 bytes and takes ROM windows 1 and 2 whole. The font and
   every other blob move to window 3 and up: their `.segment "BANK1"` must follow the allocator (its asserts name each one).
2. Link `engine/features/audio/tad_wrapper.asm` and `assets/audio_iwf/export/tad_audio_data.asm` as their own objects, as `room` does
   in the Makefile, with `assets/audio_iwf/export` where it says `assets/audio/export`. `vendor/rom/sffx.cfg` now has AUDIO_DATA1.
3. Boot, interrupts off, once: `jsl Tad_Init`, `jsr sf_sfx_reset`, `lda #TadAudioMode::STEREO / sta Tad_audioMode`, then
   `lda #Song::zone1 / jsr Tad_LoadSong`. Without the STEREO line every pan is centred.
4. Every display frame: `jsr sf_audio_tick`. The first load is 32 KB: at the default 256 bytes a call it takes about 2 s, so start it under
   the title. `ldx #800 / jsr Tad_SetTransferSize` shortens it. A later song is 2.4 KB, about 10 calls.

## Songs

| id | name | length | what |
|---|---|---|---|
| 1 | `zone1` | 96 s, loops | the foundry: 100 BPM, E minor with a flat second. Eight bars of machine, then the horn |
| 2 | `warden` | 3.2 s + 64 s, loops | the fight: 150 BPM, B minor |
| 3 | `title` | 9.6 s, ends | one stroke of the press and the horn's phrase. For the title: play it once, or play `zone1` |
| 4 | `victory` | 9.6 s, ends | the same phrase, turned to the major: the result screen |

Channels A-F carry each piece whole. G and H are where the driver plays effects; the music puts only width there.

**The Warden's second phase needs no load and has no gap.** The commands go through `Tad_QueueCommandOverride` (A = command, X = value),
one a frame:

- When `warden` starts (`Tad_IsSongPlaying` first returns carry): `TadCommand::SET_MUSIC_CHANNELS`, X = `$1F`. The song's own first 3.2 s are
  empty on the other three channels, so a late command is not heard. Loading a song clears the mask, so send it after each load.
- When the armour goes: queue `SFX::warden_phase`; `SET_MUSIC_CHANNELS`, X = `$FF` (sixteenths on top, second drums, fans);
  next frame `SET_SONG_TIMER`, X = 92 (150 to 163 BPM).

## Effects

Two play at once, on channels G and H. Use `sf_sfx_queue` (A = id, X = pan 0-128) or `sf_sfx_queue_c` (centre): four wait in line, one goes out a
frame, and one that has waited over three frames is dropped. So in a busy frame ask for the most important first.

Who wins when both channels are busy: a **high** effect always sounds; a **normal** one takes the channel that would finish first, and is
dropped only if both hold effects marked not to be interrupted (`die`, `warden_*` except the shot, `key_get`, `secret`, `gun_get`); a **low** one
sounds only if a channel is free. An effect asked for again while it plays starts over on its own channel.

Loudness is the loudest 100 ms, K-weighted, in the emulator, effect alone.

| id | name | class | s | loudness | what |
|---|---|---|---|---|---|
| 0 | `hurt` | high | 0.24 | -13.1 | a blow and the breath out of you |
| 1 | `die` | high | 0.65 | -12.4 | breath, fall, tools on the floor |
| 2 | `warden_die` | high | 2.70 | -9.6 | roar down, two explosions, the motor running out, a last one |
| 3 | `warden_phase` | high | 1.12 | -10.1 | armour bursting, roar, coil waking |
| 4 | `warden_charge` | high | 1.02 | -12.1 | coil rising 1.02 s, then cut dead |
| 5 | `warden_shot` | high | 0.30 | -9.2 | breech and arc |
| 6 | `warden_pain` | high | 0.23 | -15.6 | plate struck, short roar; not restarted while it plays |
| 7 | `warden_sight` | high | 1.02 | -12.0 | motor spinning up, roar, in the hall |
| 8 | `key_get` | high | 0.70 | -17.0 | brass, three notes up |
| 9 | `secret` | high | 0.91 | -16.8 | six bells, in the hall |
| 10 | `door_locked` | high | 0.40 | -15.6 | latch twice, motor refusing twice |
| 11 | `gun_get` | high | 0.81 | -17.3 | latch, three notes |
| 12 | `shot_b` | high | 0.49 | -9.2 | the breaker |
| 13 | `shot_t` | high | 0.11 | -14.4 | the tacker; restarts itself, stays on one channel |
| 14 | `stoker_attack` | normal | 0.50 | -13.8 | wind-up 0.35 s, blow lands at 0.35 s |
| 15 | `riveter_shot` | normal | 0.18 | -12.0 | tack and arc |
| 16 | `stoker_die` | normal | 0.82 | -11.2 | roar down, explosion, scrap |
| 17 | `riveter_die` | normal | 0.60 | -12.2 | voice down, scrap |
| 18 | `stoker_pain` | normal | 0.17 | -16.2 | short roar |
| 19 | `riveter_pain` | normal | 0.15 | -14.4 | short bark |
| 20 | `stoker_sight` | normal | 0.52 | -12.9 | latch, roar, in the hall |
| 21 | `riveter_sight` | normal | 0.45 | -13.6 | relay, two barks, in the hall |
| 22 | `burst` | normal | 0.44 | -9.7 | barrel or any explosion |
| 23 | `health_get` | normal | 0.35 | -17.4 | two notes |
| 24 | `ammo_get` | normal | 0.11 | -17.2 | magazine |
| 25 | `switch` | normal | 0.18 | -16.3 | lever and thud |
| 26 | `lift` | normal | 1.54 | -16.4 | motor 1.35 s, stop |
| 27 | `door_open` | normal | 0.68 | -17.6 | air, motor, stop |
| 28 | `door_shut` | normal | 0.51 | -15.0 | motor, heavy stop |
| 29 | `sizzle` | normal | 0.36 | -16.0 | slime; ask again every 24 frames while in it |
| 30 | `dry` | normal | 0.05 | -23.5 | empty click |
| 31 | `load_b` | normal | 0.27 | -18.6 | breech open, charge, shut |
| 32 | `ric` | low | 0.17 | -23.4 | shot on metal |
| 33 | `land` | low | 0.14 | -18.0 | landing |
| 34 | `step_a` | low | 0.08 | -24.9 | left foot |
| 35 | `step_b` | low | 0.09 | -25.3 | right foot |
| 36 | `menu_move` | low | 0.05 | -26.0 | click |
| 37 | `menu_ok` | low | 0.27 | -18.1 | click and note |
| 38 | `ric_brick` | low | 0.09 | -19.7 | shot on brick or concrete (extra) |

**Left and right**, without a division: with the player's right-hand direction as sine and cosine, take the emitter's offset to the right in
world units, `side = dx * cos - dz * sin` (signs as the camera uses them), and send `pan = 64 + clamp(side / 4, -44, +44)`. 44 and not 64, so nothing
is ever in one loudspeaker only. The player's own sounds stay in the centre.

**Timing with the picture:** `stoker_attack`: queue it on the first picture of `wind`, the blow falls 0.35 s later. `warden_charge`: queue it with the pose, fire at 1.02 s;
`warden_shot` can be queued then without waiting. `load_b` after `shot_b`: 0.5 s later or it cuts the tail.

## Measured, in the emulator

| | sound RAM used of 65,536 | loudness | peak | full-scale samples |
|---|---|---|---|---|
| `zone1` | 54,765 (echo 18,432) | -20.7 to -22.2 | 0.52 | 0 |
| `warden` | 48,729 (echo 12,288) | -19.8 to -21.0 | 0.47 | 0 |
| `title`, `victory` | 52,787 and 52,887 | -21.8, -20.7 | 0.45 | 0 |
| music and effects, scripted 41 s in the works | | | 0.82 | 0 |
| music and effects, scripted 64 s with the Warden | | | 0.96 | 0 |

Driver 4,328 bytes, samples and effects 29,738 (the limit agreed is 32,000), songs 289 to 2,375.

Over `zone1`'s median 100 ms: `shot_t` +7.3 dB, `shot_b` +12.5, sights and attacks +8 to +10, pickups and doors +4 to +7, steps -3 (heard by
their band, 9 dB over the music near 130 Hz). Over `warden`: `shot_t` +6.1, `shot_b` +11.3, `warden_charge` +8.4, steps -4.5 and mostly masked.

`tests/test_iwf_sound.py`: every effect sounds and ends, pans lean, the second phase's channels, equal channel lengths.
