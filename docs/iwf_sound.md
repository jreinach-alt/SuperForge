# The sounds of IRONWORKS

Four pieces of music and 39 noises, and nobody held a microphone. They're all made by the
scripts in `tools/iwf_sound/`. You're welcome to use them in a game of your own.

## The music

| Name | How long | When it plays |
|---|---|---|
| `zone1` | 96 seconds, then round again | THE FOUNDRY. Slow machines, then a horn |
| `warden` | 64 seconds, then round again, after a short start | The fight. It gets faster when the armor comes off |
| `title` | 9.6 seconds | The title screen |
| `victory` | 9.6 seconds | The result, if it went well |

## The noises

| For | Names |
|---|---|
| You | `hurt` `die` `land` `step_a` `step_b` `sizzle` |
| Your tools | `shot_t` `shot_b` `load_b` `dry` `ric` `ric_brick` |
| Things you pick up | `health_get` `ammo_get` `key_get` `gun_get` |
| The works | `door_open` `door_shut` `door_locked` `switch` `lift` `burst` `secret` |
| The STOKER | `stoker_sight` `stoker_attack` `stoker_pain` `stoker_die` |
| The RIVETER | `riveter_sight` `riveter_shot` `riveter_pain` `riveter_die` |
| THE WARDEN | `warden_sight` `warden_charge` `warden_shot` `warden_pain` `warden_phase` `warden_die` |
| Menus | `menu_move` `menu_ok` |

Two can play at once, on top of the music. If things get busy, the important ones win.
Footsteps are not important.

## Using them

1. Add `"audio"` and `"iwf_tad_rom"` to the `globals` in your `game.toml`.
2. Follow how `game/ironworks` starts the sound, or read "Putting it in the game" in
   [the notes](notes/iwf_sound.md).
3. Load your first song under the title screen. It takes about two seconds.
4. To play a noise, put its number in A and call `sf_sfx_queue_c`. For left and right, use
   `sf_sfx_queue` and put the direction in X: 0 to 128, with 64 in the middle.

## Changing them

Change the scripts. The song and sound files are written by them, so anything you type in
there will be gone the next time.

    sh tools/iwf_sound/build.sh TAD_COMPILER

`TAD_COMPILER` is the sound driver's compiler, with our changes in it. `vendor/tad/README.md`
says how to get one.

Every sound's number, length and loudness is in [the notes](notes/iwf_sound.md).
