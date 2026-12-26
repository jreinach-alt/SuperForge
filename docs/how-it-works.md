# Under the hood

You don't need this page to play. It's for people who take the back off things.

## How it all fits

A SNES has 64 KB of memory for pictures, 64 KB for sound, 256 colors and 128 sprites.
Every part of a game wants a share.

So each part comes with a list of what it needs. When you build a game, the kit adds up
the lists and finds everything a place. If something doesn't fit, the build stops and
tells you what got in the way.

Try `make toy-bad` to see it say no.

| File | What's in it |
|---|---|
| `game.toml` | The parts your game uses |
| `state.toml` | Your game's own variables |
| `feature.toml` | What one part needs |
| `allocator/substrate.toml` | What a SNES has to give |

## American and European consoles

An American SNES shows 60 pictures a second. A European one shows 50, so a lot of games
used to run slow over there.

36 of the 43 games here check which console they're on and keep the same pace on both.
[More about that](98_region_fleet_landing.md).

## What each demo does

| Demo | Build it with | What to look for |
|---|---|---|
| **SKY RUNNER** | `mode7_flight` | The ground is one flat picture, tilted. It tilts more as you climb. |
| **RACER** | `racer` | The circuit doesn't fit in picture memory, so the road is loaded as you drive. |
| **SPLIT FIGHT** | `split_v_fight` | Walk apart and the screen splits. Walk back and it joins up again. |
| **SPIN ARENA** | `m7_oshoot` | The floor turns around you, and everybody else turns with it. |
| **SAUCER** | `boss_saucer` | The saucer is the background. It dives by getting bigger. |
| **RAIL SHOOTER** | `railshooter` | Everything is drawn in several sizes. Far away gets the small one. |
| **OVERWORLD** | `mode7_explore` | Walk into town and the whole view changes. |
| **METEOR** | `meteor_event` | When the sky turns, the platforms become sprites so they can stay put. |
| **TWO WINDOWS** | `split_h_2p_demo` | Two views of one world, each turning its own way. |
| **LAKESIDE** | `lakeside` | The water is a see-through layer over the lake bed. |
| **HEAT HAZE** | `heathaze` | Each line of the road wobbles up and down a little. |
| **SMELTER** | `smelter` | Every strip of the floor rises and falls by itself. |
| **MILL** | `mill` | Same trick, but some strips slide sideways. |
| **AURORA** | `aurora` | The sky doesn't use the palette, so the hills get all of it. |

These have pages of their own: [IRONWORKS](../game/ironworks/README.md),
[ALPENGLOW](alpenglow.md) and [NIGHTWHEEL](nightwheel.md).

New here? Start with `microzero`. It's a title, one race and a results screen, and it's
small enough to read in an evening.

## Testing

The tests play the games in an emulator and check the picture that comes out.

```bash
python3 -m pytest tests/ -q     # the tests
make bare-check                 # everything, from a fresh copy. Takes about two hours
```

Give them a computer that isn't busy with something else.

## Where things are

| Folder | What's in it |
|---|---|
| `game/` | The games |
| `engine/` | The parts they're made of |
| `allocator/` | The part that finds everything a place |
| `tools/` | Setup, art and sound makers, checks |
| `tests/` | The tests |
| `vendor/` | Things other people made, and the emulator |
| `docs/` | You are here |

Agents should read [CLAUDE.md](../CLAUDE.md) and [AGENTS.md](../AGENTS.md) first. The long
version of this page is [design.md](../design.md).
