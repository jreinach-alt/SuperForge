# ALPENGLOW

**The last mail of the day.**

![ALPENGLOW: the title screen, PRESS START, and the little red plane takes off](img/gif_alpenglow.gif)

It's sunset, and there's one sack of letters left. A little red mail plane takes it from the
busy city to a village in the mountains, two minutes and forty-nine seconds away.

Press START to take off. Press nothing at all and it leaves without you after half a minute.
There's nothing to steer, so enjoy the view. At the end, START flies it again.

    make alpenglow
    python3 tools/play.py build/alpenglow.sfc

The rest of this page is for people who want to know how it was made.

## Who does what

| On the screen | Who draws it |
|---|---|
| The plane, houses, cliffs, the lighthouse and the light on the sea | The SuperFX, corner by corner, as you watch |
| The ground | Painted ahead of time. The console turns it and tips it, and loads more as the plane flies on |
| The sky and the far peaks | Painted ahead of time, in the colors of three different hours |
| Cars, lamps, the sun and the moon | Sprites |
| The canyon | A recording. For about 12 seconds the walls and the ground are finished pictures, unpacked by the chip. The plane in front of them is still drawn live |

The canyon is recorded because the chip would have needed a third more time than there was.

## How the film is made

One file runs the show: `game/alpenglow/film.toml`. It says where the plane goes, how the
camera follows, what time of evening it is and what the music does, counted in bars of the
song. Change a number there and the film changes.

The scripts in `tools/alpenglow/` turn it into a cartridge:

| Script | What it makes |
|---|---|
| `film.py` | The flight, picture by picture |
| `ground.py` | The ground, all the way from the city to the runway |
| `film_pano.py` | The sky and the mountains |
| `cast.py` | Who's on stage, and when |
| `valley.py` | The canyon recording |
| `rehearse.py` | Any picture you like, without the console |
| `build.py` | All of it, packed for the ROM |

The film shows 30 pictures a second. If a picture comes late, the film skips one to stay
with its music. It fills a 2 MB cartridge, which is as big as a SuperFX game gets, so
there's no sequel in there.

## Some things to look for

- When the plane turns, the horizon leans with it.
- When the lighthouse finds the plane, a glint runs along the wing.
- Over the village, the plane rocks its wings and a church window answers.
- After it lands, one more window lights up.

## On a real SNES

You need a flash cart with SuperFX. The version just before this one was watched on our
console on 2026-12-25 and looked right. An earlier one played all 5,079 pictures there with
none late. This one has different lane lines on the raised road and a new lane into the
village, and hasn't been there yet.

It hasn't been tried on a PAL console. On the very first SNES consoles (CPU version 1) it
may crash.

How every scene was built, and how it was timed, is in [the notes](notes/alpenglow.md).
