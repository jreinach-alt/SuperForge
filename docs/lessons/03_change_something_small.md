# Lesson 3: Change something small

Say this to your agent:

> Take the game nearest my idea and change a color or a line of text. Show me before
> and after.

It's a small job, and a good way to learn where things live.

```bash
python3 tools/shot_platformer.py before/    # pictures before
# make your change here
make platformer
python3 tools/shot_platformer.py after/     # pictures after
python3 -m pytest tests/test_platformer*.py -q
```

## Find every copy first

The same color can be written down in more than one file. Search for the number itself, in
every way it could be spelled: `$1C8D`, `0x1C8D`, or `(24, 8, 2)`.

The evening sky in `platformer` lives in three places:

| File | What it holds |
|---|---|
| `tools/gen_platformer_assets.py` | The top and bottom colors of the sky |
| `game/platformer/platformer.inc` | The color in the middle, used behind the menus |
| `tests/plf_drive.py` | The same middle color, for the tests |

Change one and forget the others, and your menus get a different evening from your game.

## When a test goes red

You changed the look, so some tests may complain. Read which kind it is:

| The test says | What to do |
|---|---|
| Two places don't agree any more | Change the one you missed |
| The picture isn't the one on file | You meant to do that. Decide whether to keep it, then update the picture on file along with your change |
| Nothing, it's green | The new look is on the screen the way you wrote it |

Don't loosen a test to make it quiet.

## Before you move on

- Look at both sets of pictures, side by side.
- Decide: keep it, or put it back? For a practice change, put it back.
- If you're after the art itself, [this page](../assets_story.md) says which script makes
  what.

Next: [start your own](04_scaffold_your_game.md).

*For agents: [the long version](../notes/lessons/03_change_something_small.md).*
