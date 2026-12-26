# Taking it to a game jam

The SNES DEV Game Jam 2026 runs from 2026-07-31 to 2026-10-31. Its rules are on
[its own page](https://itch.io/jam/snes-dev-game-jam-2026). Read them there before you send
anything in. This page tells you how games made with this kit measure up.

| The rule | Your game |
|---|---|
| LoROM | Yes. Every plain cartridge here is one |
| 512 KB or less | Yes. 38 of the 43 plain games are exactly 512 KB, and five are 64 KB |
| No special chips | Yes, if you leave [the chips](docs/chips.md) alone |
| No SRAM, so no saves | Yes, if you leave out the `save` part |
| Works on NTSC and PAL | Yes, in the emulator. For the same speed on both, use `region` and `tick_scale`. 36 of the 43 do |
| Works on a real console | Try it. Earlier versions of the demos, without today's music, ran on our NTSC console on 2026-09-19. No PAL console has been tried |
| All your own work, though free art is allowed | The kit's side is clean. Yours is up to you |
| Teams are fine. Say who did what | You do that when you send it in |

## Watch out for these

- `platformer`, `room` and `rpg` have saves in them. If you start from one, take `save` out
  of its `game.toml`.
- None of the 17 chip games can enter. That includes ALPENGLOW, NIGHTWHEEL and IRONWORKS.
- The rules don't say whether a game made with an AI agent counts as your own work. Ask the
  organizers.
- Used some of the free art in here? [NOTICE](NOTICE) says who made it. Copy the credits.
- Every ROM says it's North American in its header. It still plays on both kinds of
  console. To say something else, set `SF_HDR_DEST`.

## Before you send it in

```bash
make bare-check
```

It builds everything from a fresh copy and runs all the tests. It takes about two hours,
so don't leave it for the last evening.

The evidence for each rule is in [the notes](docs/notes/JAM.md).
