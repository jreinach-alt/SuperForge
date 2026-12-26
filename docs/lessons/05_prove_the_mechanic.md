# Lesson 5: Make it fun

Say this to your agent:

> Build the first thing the player gets to do. Keep it at 60 frames a second, and
> measure it.

Pick one thing: a jump, a shot, a corner taken too fast. Build that and nothing else, then
play it.

```bash
make NAME
python3 tools/play.py build/NAME.sfc
```

If it isn't fun yet, change it now. It gets harder later.

## Does it keep up?

A SNES draws 60 pictures a second. If your game takes too long over one of them, the picture
stays up twice and the game stutters. So have your agent check:

1. Count something that goes up by one every frame.
2. Hold down the busiest thing the player can do. Top speed, turning, everything firing.
3. Watch for 240 frames. If the count ever stands still, a frame was missed.

Checking it while the player stands around tells you that standing around is fast.

## Does it work?

A good test looks at what came out on the screen.

| Look at | Leave alone |
|---|---|
| The sprites, the background, the colors, a screenshot | A variable that says the sprite ought to be there |

Test the whole move. A jump goes up, stops, comes down and lands. Then go left as well as
right, and see what happens if nobody presses anything.

## You're done when

- you can play it
- the busiest 240 frames go by without a miss
- the tests look at the picture, and they pass
- there's a screenshot you'd show a friend.

That's the last lesson. Now do it again with the second thing.

*For agents: [the long version](../notes/lessons/05_prove_the_mechanic.md) has the test
code and two ways to time a routine.*
