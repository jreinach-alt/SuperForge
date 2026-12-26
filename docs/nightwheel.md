# NIGHTWHEEL

**Somebody has to haul the moon up.**

![NIGHTWHEEL: a great wheel docks and turns](img/gif_nightwheel.gif)

Under the hill there's an engine, and one keeper who looks after it. Every night he cycles to
work, wakes the great wheel and pulls the moon into the sky. Then he cycles home.

It runs by itself. Touch the pad and it's your shift:

| Button | |
|---|---|
| Left / Right | Drive the wheel. Up on the roof, that moves the moon |
| Up | Bring the wheel forward, then climb to the roof |
| Down | Come back down, and put the wheel to bed |
| A | Open the valve. Mind the steam |

Let go for six seconds and the keeper takes over again.

    make nightwheel
    python3 tools/play.py build/nightwheel.sfc

The rest of this page is for people who want to know how the machine works.

## One night, in 87 seconds

| Seconds | What happens |
|---|---|
| 0 to 7 | Something turns, far down in the dark. The lamps come on |
| 7 to 14 | The wheel comes forward and docks |
| 14 to 23 | It takes up a smaller wheel and gets to work |
| 23 to 31 | Up the tower with the keeper, on his lift |
| 31 to 61 | The moon rises, and hangs there. He has a look at it |
| 61 to 75 | Back down. The wheel goes home |
| 75 to 82 | So does the keeper |
| 82 to 87 | THE MOON IS UP. GOOD NIGHT |

## How it works

A SNES can turn one big flat picture by itself. It can't turn a wheel that stands inside a
tower, behind a post, with a keeper walking about. So the [SA-1](sa1.md) chip draws the
wheel, the small wheel and the moon, 30 times a second, at whatever angle and size they
happen to be.

- To save time, the SA-1 works out one line of the picture, writes itself a little program
  for it, and runs that program once for every line.
- The finished picture is sent to the screen a piece at a time, partly while the console
  draws the black bands at the top and bottom. That's what the bands are for.
- If a picture isn't ready, the old one stays up. You never see half a wheel.
- The light stays where it is while the wheel turns under it.
- The tower, the keeper, the steam and the sparks are ordinary art.

## Behind the scenes

When the last words are up, hold SELECT. You'll see how the machine has been running:

| It says | It means |
|---|---|
| `LATE` | Pictures that came late this round |
| `USED` | The most time any picture took, and how much it was allowed |
| `AGAIN`, `WAIT` | Pieces sent twice, and the longest wait for one |
| `ENDS` | The last screen lines used for sending |

| File | What's in it |
|---|---|
| `game/nightwheel/scenes/show.asm` | The show |
| `engine/features/nw_kern` | The code that draws a turned part |
| `engine/features/nw_scr` | The code that gets it to the screen |
| `vendor/art/nightwheel/` | The art |

## On a real SNES

You need a flash cart with SA-1. We watched it on our console, and the picture is right. The
version before this one played a whole round there, 2,431 pictures, with none late. This one
differs only on a PAL console, and no PAL console has been tried.

On the very first SNES consoles (CPU version 1) it may crash.

The timing, the console tests and the fault that broke the first version are in
[the notes](notes/nightwheel.md).
