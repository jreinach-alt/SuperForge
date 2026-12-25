"""scenes.py AUDIO_DIR ROM OUT_DIR: two scripted scenes, music and effects together, as a game would ask for them.

works: 40 s of walking, doors and a fight. fight: 64 s of the Warden with its second phase at 32 s:
SET_MUSIC_CHANNELS $1F as the song starts, then warden_phase, SET_MUSIC_CHANNELS $FF and SET_SONG_TIMER 92.
"""
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import gen_project as G

ID = {n: i for i, n in enumerate(sum((x.split() for x in (G.HIGH, G.NORMAL, G.LOW)), []))}
CHANNELS, TIMER = 12, 14


def scene(song, cues, seconds, cmds=()):
    """cues: (second, effect, pan). One effect a frame; a taken frame moves the later cue on."""
    ev, used = [], set()
    for t, name, *pan in sorted(cues):
        f = max(2, round(t * 60.0988))
        while f in used:
            f += 1
        used.add(f)
        ev.append([f, "sfx", ID[name], pan[0] if pan else 64])
    ev += [[round(t * 60.0988), "cmd", c, v, 0] for t, c, v in cmds]
    return [[0, "song", song]] + sorted(ev, key=lambda e: e[0]) + [[round(seconds * 60.0988), "end"]]


def steps(t0, t1, every=.36):
    n = int((t1 - t0) / every)
    return [(t0 + i * every, "step_a" if i % 2 else "step_b") for i in range(n)]


def burst_fire(t0, n, back="ric", pan=64):
    out = []
    for i in range(n):
        out += [(t0 + i * .125, "shot_t"), (t0 + i * .125 + .017, back, pan)] if i % 2 == 0 else [(t0 + i * .125, "shot_t")]
    return out


works = steps(2, 9) + [(9.2, "door_open"), (10.6, "riveter_sight", 96), (11.6, "riveter_shot", 96)] + burst_fire(12, 9, "riveter_pain", 92) \
    + [(13.2, "riveter_die", 92), (14.4, "stoker_sight", 30), (15.2, "shot_b"), (15.24, "stoker_pain", 40), (15.75, "load_b"),
       (16.3, "stoker_attack", 60), (16.72, "hurt"), (17.0, "shot_b"), (17.05, "stoker_die", 64), (17.6, "load_b")] \
    + steps(18.5, 22) + [(19.3, "health_get"), (20.6, "ammo_get"), (22.2, "door_locked"), (23.2, "land")] + burst_fire(24, 16, "ric_brick", 50) \
    + [(26.4, "dry"), (26.7, "dry"), (27.2, "burst", 100), (28.5, "sizzle"), (29.0, "hurt"), (30, "switch"), (30.6, "lift"), (33, "secret"),
       (34.6, "key_get"), (36, "gun_get")] + steps(37, 39) + [(39.0, "door_shut", 80)]
fight = [(.1, "warden_sight")]
for k in range(7):
    t = 4 + 4 * k
    fight += [(t, "warden_charge", 40 + 8 * k), (t + 1.05, "warden_shot", 40 + 8 * k)] + burst_fire(t + 1.8, 10, "warden_pain", 64)
fight += [(32.0, "warden_phase")]
for k in range(8):
    t = 34 + 3 * k
    fight += [(t, "warden_charge", 90 - 8 * k), (t + 1.05, "warden_shot", 90 - 8 * k), (t + 1.6, "shot_b"), (t + 1.66, "warden_pain"), (t + 2.1, "load_b")]
fight += [(59, "warden_die")]

if __name__ == "__main__":
    out = Path(sys.argv[3]); out.mkdir(parents=True, exist_ok=True)
    for name, s in (("works", scene(1, works, 41)),
                    ("fight", scene(2, fight, 64, [(.05, CHANNELS, 0x1F), (32.05, CHANNELS, 0xFF), (32.15, TIMER, 92)]))):
        if len(sys.argv) > 4 and name not in sys.argv[4:]:
            continue
        (out / "s.json").write_text(json.dumps(s))
        subprocess.run([sys.executable, str(Path(__file__).parent / "record.py"), sys.argv[2], str(out / f"scene_{name}.wav"), str(out / "s.json")], check=True)
        (out / "s.json").unlink()
