# What's been done

Every game here is also a box of parts. Find the one nearest your idea, copy it, and change
it until it's yours.

## Find your kind of game

| You want | Start with | What it already does |
|---|---|---|
| A small complete game | `microzero` | Title, one race, results, and round again |
| A platformer | `platformer` | Title, play, game over, and a continue that's still there tomorrow |
| Only the jump | `jumper` | Up, bump your head, down, land |
| To jump on things | `stomper` | Land on an enemy and bounce |
| A big side-on level | `platformer_stream` | Four screens wide and four tall |
| A shooter | `shmup` | Scrolls upward |
| Paddle and ball | `breaker` | A wall of 180 bricks |
| A room from above | `maze` | Walls you slide along |
| Rooms and a lantern | `room` | One song that follows you from room to room, and it remembers your visits |
| An RPG | `rpg` | A world map, a town, people to talk to, a save |
| A one-on-one fight | `brawler`, `split_v_fight` | Two knights. Or two players and a screen that splits |
| A racer | `racer` | Grass that slows you down, and a sun that sets |
| Free flight | `mode7_flight` | Climb, dive, day and night |
| A rail shooter | `railshooter` | Things come at you out of the distance |
| A spinning arena | `m7_oshoot`, `m7_dungeon` | The floor turns around you |
| A huge map on foot | `mode7_explore` | A map 512 tiles across, with a town in it |
| A boss that fills the screen | `boss`, `boss_saucer` | The boss is the background |
| A surprise halfway through | `meteor_event` | Everything stops, the sky falls, and you carry on |
| Four players | `four_pads` | One adapter, four pads |
| 3D, or a movie | A cartridge with a chip | [Which one?](chips.md) |

## Parts you can use

These live in `engine/features/`. To use one, name it in your `game.toml`. Some bring data
along, so look at how the game beside it does it.

| You want | Use | See it in |
|---|---|---|
| Scenes and fades | `scene_mgr`, `fade` | every game |
| One or two pads | `input`, `input2` | `split_v_fight` |
| Four pads | `mtap` | `four_pads` |
| Sprites | `oam_sprites` | `sprite_game` |
| Lots of short-lived things | `pool` | `railshooter` |
| Text and a score | `bg_text` | `hud_game` |
| Text in a nicer font | `vwf` | `microzero` |
| People who talk | `dialog` | `rpg` |
| Walls and floors | `col_map` | `maze` |
| Saves | `save` | `room` |
| Music and sound | `audio` | `room` |
| A turning floor | `m7_affine` | `m7_oshoot` |
| A floor that runs to the horizon | `mode7_persp`, `pose_rom` | `racer` |
| A floor too big for memory | `mode7_stream` | `racer` |
| Something that zooms and spins | `m7_track` | `boss` |
| A score bar over a Mode 7 floor | `split_band` | `microzero` |
| A split screen | `split_v_bg` | `split_v_fight` |
| Two views, one above the other | `sh2_cam` | `split_h_2p_demo` |
| See-through water | `water` | `lakeside` |
| Heat in the air | `haze` | `heathaze` |
| A floor that moves in strips | `smt_opt` | `smelter` |
| Skies and sunsets | `rgb_gradient` | `platformer` |
| A light in the dark | `window_iris` | `room` |
| A blocky wipe | `mosaic` | `rpg` |
| The same speed on a PAL console | `region`, `tick_scale` | 36 of the 43 plain games |

There's nothing ready-made for sprites bumping into each other. It takes a few lines, and
`sprite_game` shows you which.

## Not on the list?

- If it's two things from the list at once, it's probably close. You'll be writing scenes
  and rules, and the parts are done.
- If it's a new trick, somebody has to build a new part. Ask your agent what it would need.
- If the SNES can't do it, [this page](hardware_for_your_idea.md) has the next best thing.

[Under the hood](how-it-works.md#what-each-demo-does) explains how some of these work.
All 60 are described in [the notes](notes/capability_envelope.md), along with the traps to
know about before you mix parts. Agents should start there.
