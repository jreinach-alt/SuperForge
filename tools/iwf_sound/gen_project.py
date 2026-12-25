"""gen_project.py AUDIO_DIR: writes the TAD project file and the sound effects.

The effects are written here, in ticks of 8 ms, with pitches as semitones from a
sample's natural speed: play_pitch takes them as they are, so no effect spends
an entry of the driver's 256-entry pitch table (that is for the music).

The export order is the priority, lowest number first (ASSETS.md, section 2):
HIGH always sounds; NORMAL is refused only when both effect channels hold
effects that may not be interrupted; LOW sounds only when a channel is free.
"""
import json, sys, wave
from pathlib import Path

HIGH = "hurt die warden_die warden_phase warden_charge warden_shot warden_pain warden_sight key_get secret door_locked gun_get shot_b shot_t"
NORMAL = """stoker_attack riveter_shot stoker_die riveter_die stoker_pain riveter_pain stoker_sight riveter_sight burst
health_get ammo_get switch lift door_open door_shut sizzle dry load_b"""
LOW = "ric land step_a step_b menu_move menu_ok ric_brick"
SONGS = ("zone1", "warden", "title", "victory")
LOOPS = {"plate": 720, "motor": 0, "coil": 0, "chime": 1024, "hat": 0}
SFX_ONLY = ("tack breech clank brick step boom grunt bark roar zap plate motor coil chime".split())

FX, D = {}, Path(sys.argv[1])             # (effects.py, which imports this, has the same first argument)
RATE = {p.stem: wave.open(str(p)).getframerate() for p in (D / "samples").glob("*.wav")}


def pitch(sample, semi):
    return min(0x3fff, round(RATE[sample] * 4096 / 32000 * 2 ** (semi / 12)))


class Fx:
    """One effect. Every method adds an instruction; times are ticks of 8 ms."""
    def __init__(s, name, flags=""):
        s.flags, s.code, s.ticks = flags, [], 0
        FX[name] = s

    def on(s, sample, vol=None, adsr=None):
        s.sample = sample
        s.code.append(f"set_instrument_and_adsr {sample} " + adsr if adsr else f"set_instrument_and_gain {sample} F127")
        return s.vol(vol) if vol is not None else s

    def vol(s, v):
        s.code.append(f"set_volume {v}"); return s

    def op(s, text):
        s.code.append(text); return s

    def hit(s, semi, ticks, hold=False):
        s.ticks += ticks
        s.code.append(f"play_pitch {pitch(s.sample, semi)} {'no_keyoff' if hold else 'keyoff'} {ticks}"); return s

    def slide(s, semi, ticks, hold=False, over=None):
        s.ticks += ticks
        s.code.append(f"portamento_pitch_calc {pitch(s.sample, semi)} {'no_keyoff' if hold else 'keyoff'} {over or ticks} {ticks}")
        return s

    def hiss(s, clock, ticks, hold=False):
        s.ticks += ticks
        s.code.append(f"play_noise {clock} {'no_keyoff' if hold else 'keyoff'} {ticks}"); return s

    def rest(s, ticks):
        s.ticks += ticks
        s.code.append(f"rest {ticks}"); return s


def effects():
    # ---- the player
    Fx("hurt").on("grunt", 235).hit(0, 32)
    Fx("die", "uninterruptible").on("grunt", 245).hit(-2, 6, True).slide(-9, 38).on("kick", 230).hit(-4, 12) \
        .on("clank", 120).hit(-8, 10).on("step", 120).hit(-7, 18)
    # ---- the Warden
    Fx("warden_die", "uninterruptible").op("enable_echo").on("roar", 255).hit(0, 10, True).slide(-8, 70) \
        .on("boom", 230).hit(3, 30).on("plate", 190, "15 3 3 20").hit(-9, 14).on("boom", 235).hit(0, 34) \
        .on("motor", 190, "15 0 7 13").hit(5, 4, True).slide(-24, 84).on("boom", 255).hit(-5, 80).on("clank", 90).hit(-7, 12)
    Fx("warden_phase", "uninterruptible").op("enable_echo").on("boom", 240).hit(2, 26) \
        .on("plate", 200, "15 3 3 19").hit(-5, 12).on("roar", 255).hit(2, 60) \
        .on("coil", 40, "15 0 7 0").op("volume_slide +120 40").hit(-24, 2, True).slide(-5, 40)
    Fx("warden_charge", "uninterruptible").on("coil", 60, "12 0 7 0").op("volume_slide +150 118").op("set_vibrato 6 2") \
        .hit(-29, 2, True).slide(-19, 44, True).slide(-9, 42, True).slide(1, 36, True).slide(3, 4)
    Fx("warden_shot").on("breech", 250).hit(-2, 6, False).on("zap", 250).hit(-5, 33)
    Fx("warden_pain", "uninterruptible").on("plate", 200, "15 4 3 24").hit(-6, 5).on("roar", 235, "15 0 7 18").hit(5, 24)
    Fx("warden_sight", "uninterruptible").op("enable_echo").on("motor", 90, "11 0 7 0").op("volume_slide +110 40") \
        .hit(-20, 2, True).slide(4, 42).on("roar", 255).hit(-4, 88)
    # ---- what the player finds
    Fx("key_get", "uninterruptible").on("plate", 130, "15 4 2 25").hit(9, 6).hit(12, 6).hit(7, 8) \
        .on("chime", 170, "15 2 4 19").hit(-5, 12).hit(0, 12).hit(7, 44)
    Fx("secret", "uninterruptible").op("enable_echo").on("chime", 165, "15 2 4 18") \
        .hit(-7, 11).hit(0, 11).hit(5, 11).hit(9, 11).hit(4, 11).hit(9, 60)
    Fx("door_locked").on("clank", 200).hit(-7, 9).hit(-9, 13).on("motor", 190, "15 0 7 0").hit(-9, 9).rest(4).hit(-9, 15)
    Fx("gun_get", "uninterruptible").on("clank", 200).hit(-7, 12).hit(-3, 14).on("chime", 175, "15 2 4 19").hit(-12, 14).hit(-5, 14).hit(0, 48)
    # ---- weapons
    Fx("shot_b").on("breech", 255).hit(-1.5, 50).on("clank", 45).hit(-12, 12)
    Fx("shot_t").on("tack", 200).hit(0, 14)
    # ---- the two machines
    Fx("stoker_attack").on("motor", 130, "13 0 7 0").op("volume_slide +100 40").hit(-12, 2, True).slide(3, 42) \
        .on("kick", 235).hit(-2, 7).on("clank", 170).hit(-7, 12)
    Fx("riveter_shot").on("tack", 215).hit(-5, 5).on("zap", 195, "15 0 7 18").hit(5, 20)
    Fx("stoker_die").on("roar", 245).hit(3, 6, True).slide(-7, 48).on("boom", 215).hit(4, 38).on("clank", 130).hit(-6, 12)
    Fx("riveter_die").on("bark", 200).hit(2, 6, True).slide(-12, 38).on("clank", 190).hit(-5, 8).on("plate", 150, "15 3 3 22").hit(-7, 12) \
        .on("clank", 120).hit(-9, 12)
    Fx("stoker_pain").on("roar", 225, "15 0 7 19").hit(8, 22)
    Fx("riveter_pain").on("bark", 185, "15 0 7 18").hit(6, 20)
    Fx("stoker_sight").op("enable_echo").on("clank", 130).hit(-10, 9).on("roar", 225).hit(3, 60)
    Fx("riveter_sight").op("enable_echo").on("clank", 120).hit(2, 7).on("bark", 170).hit(0, 24).hit(4, 28)
    Fx("burst").on("boom", 250).hit(0, 58)
    # ---- the works
    Fx("health_get").on("chime", 165, "15 2 4 19").hit(-8, 11).hit(-1, 34)
    Fx("ammo_get").on("clank", 185).hit(2, 8).hit(6, 10)
    Fx("switch").on("clank", 205).hit(-5, 9).on("kick", 170).hit(3, 14)
    Fx("lift").on("motor", 60, "11 0 7 0").op("volume_slide +80 25").hit(-19, 2, True).slide(-8, 40, True).slide(-7, 100, True) \
        .slide(-19, 28).on("kick", 180).hit(-3, 14).on("clank", 120).hit(-9, 10)
    Fx("door_open").on("motor", 90, "15 3 3 22").hiss(27, 12).on("motor", 125, "13 0 7 0").hit(-14, 2, True).slide(-4, 52) \
        .on("kick", 180).hit(-1, 8).on("clank", 130).hit(-8, 11)
    Fx("door_shut").on("motor", 125, "13 0 7 0").hit(-4, 2, True).slide(-14, 40).on("kick", 235).hit(-4, 10).on("clank", 165).hit(-9, 12)
    Fx("sizzle").on("motor", 105, "14 2 4 21").hiss(28, 7, True).hiss(30, 5, True).hiss(27, 8, True).hiss(29, 26)
    Fx("dry").on("clank", 130).hit(5, 8)
    Fx("load_b").on("clank", 170).hit(-8, 16).on("step", 130).hit(5, 8).on("clank", 190).hit(-4, 13)
    # ---- small things
    Fx("ric").on("plate", 200, "15 5 3 24").hit(-1, 22)
    Fx("land").on("step", 170).hit(-7, 9).on("clank", 45).hit(-9, 9)
    Fx("step_a").on("step", 88).hit(0, 14)
    Fx("step_b").on("step", 80).hit(-2.2, 14)
    Fx("menu_move").on("clank", 95).hit(3, 8)
    Fx("menu_ok").on("clank", 130).hit(-3, 6).on("chime", 150, "15 2 4 19").hit(-5, 28)
    Fx("ric_brick").on("brick", 185).hit(0, 13)


def entry(name):
    e = dict(name=name, source=f"samples/{name}.wav", loop="none", evaluator="default", ignore_gaussian_overflow=False)
    if name in LOOPS:
        e.update(loop="loop_reset_filter", loop_setting=LOOPS[name])
    return e


if __name__ == "__main__":
    effects()
    order = [x.split() for x in (HIGH, NORMAL, LOW)]
    assert sorted(sum(order, [])) == sorted(FX), set(sum(order, [])) ^ set(FX)
    text = ["; GENERATED by tools/iwf_sound/gen_project.py: edit it there.",
            "; A tick is 8 ms. play_pitch 4096 plays a sample at 32,000 Hz."]
    for name in sum(order, []):
        f = FX[name]
        text += ["", f"=== {name} === {f.flags}".rstrip(), f"; {f.ticks * 8 / 1000:.2f} s"] + ["    " + c for c in f.code]
    (D / "sound-effects.txt").write_text("\n".join(text) + "\n")
    from gen_tones import INSTRUMENTS
    p = {"_about": {"file_type": "Terrific Audio Driver project file", "version": "0.3.0"},
         "instruments": [dict(entry(n), **{k: v for k, v in i.items()}) for n, i in INSTRUMENTS.items()],
         "samples": [dict(entry(n), sample_rates=[RATE[n]], envelope="gain F127") for n in SFX_ONLY],
         "default_sfx_flags": {"one_channel": True, "interruptible": True},
         "high_priority_sound_effects": order[0], "sound_effects": order[1], "low_priority_sound_effects": order[2],
         "sound_effect_file": "sound-effects.txt",
         "songs": [{"name": s, "source": f"mml/{s}.mml"} for s in SONGS if (D / "mml" / f"{s}.mml").exists()]}
    (D / "iwf.terrificaudio").write_text(json.dumps(p, indent=2) + "\n")
    (D / "lengths.json").write_text(json.dumps({n: f.ticks * 8 for n, f in FX.items()}) + "\n") if "--lengths" in sys.argv else None
