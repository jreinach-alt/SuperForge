# Lesson 1: See it run

Say this to your agent:

> Set up this repo, build `mode7_flight` and show me screenshots of it running.

By the end you'll have a game, and eight pictures of it in the air.

```bash
bash tools/setup.sh                             # once
make mode7_flight                               # builds build/mode7_flight.sfc
python3 tools/shot_mode7_flight.py shots/       # takes the pictures
python3 tools/play.py build/mode7_flight.sfc    # your turn to fly
```

The first time, setup builds an emulator. That takes about ten minutes. Everything after
that takes seconds.

## What the pictures show

| Picture | What's going on |
|---|---|
| 1 | Where you start |
| 2 | As high as it goes. The ground drops away |
| 3 | As low as it goes |
| 4 | Back to the middle |
| 5 | Turning, with the throttle open |
| 6 | Turning and climbing at once |
| 7 and 8 | Night, then day. The clock runs by itself |

## What the build is telling you

It talks a lot. That's normal.

1. It makes the pictures and maps from scripts.
2. It finds every part of the game a place in the console's memory.
3. It checks that nobody wrote a memory address by hand. This is the long list of file
   names, and "N files clean" at the end means it went well.
4. It puts the ROM together and signs it.

## Good to know

- Give the picture tool a folder, like `shots/` above. Without one it writes over the
  pictures in `docs/img/`.
- The same ROM always gives the same pictures. If one changes, something in the game did.
- Lots of the games have a `tools/shot_NAME.py` of their own.

Next: [pitch your idea](02_your_idea_against_the_envelope.md).

*For agents: [the long version](../notes/lessons/01_see_it_run.md).*
