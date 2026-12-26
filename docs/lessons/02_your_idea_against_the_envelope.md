# Lesson 2: Pitch your idea

Say this to your agent:

> My game idea: *<what you play, how it looks, the one moment people will remember>*.
> Read this repo's docs and its games. Which parts of my idea are already here, which
> are close, and which fight the hardware? Be honest.

Nothing gets built in this lesson. You find out what you're in for.

## The four piles

Your agent sorts every part of your idea into one of these:

| Pile | What it means | What to ask for |
|---|---|---|
| **Done** | A game here already does it | The name of the game, and the test that checks it |
| **Close** | The parts exist. Nobody has put them together your way | Which parts, and what you'd have to write |
| **New** | Somebody has to build a new part | What it would need: memory, sprites, channels, time |
| **Doesn't fit** | The console can't do it | The nearest thing that works |

A "no" should always come with a "but you could". A level can't flip upside down by itself
on a SNES, for instance. Gravity can.

## Where the answers are

1. [What's been done](../capability_envelope.md): every game here and what's in it.
2. [Hardware for your idea](../hardware_for_your_idea.md): what a SNES is good and bad at.
3. The top of each game's `game.toml`. It says what the game does and what was left out.
   Read the two or three nearest your idea.

## Two things to watch for

- Parts that fit together can still be the wrong parts. The build checks that there's
  room for everything. It can't check that a part does what you hoped. Have your agent read
  the part's code before it promises you anything.
- Count your sprites across. A line of the screen holds 32 sprites, or 34 pieces eight
  pixels wide. The build doesn't check this one. Line up too many big enemies and some of
  them vanish.

Finish with two or three questions about your game, and a suggestion for each. Then pick a
favorite and move on.

Next: [change something small](03_change_something_small.md).

*For agents: [the long version](../notes/lessons/02_your_idea_against_the_envelope.md).*
