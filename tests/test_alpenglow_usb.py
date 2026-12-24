"""alpenglow for a console nobody looks at: its figures in the save RAM (game/alpenglow/save.asm) and what
tools/gsu/save_decode.py says of them. Not the whole film: a few seconds, then the last picture is said to be up."""
import re

import pytest

from conftest import run_make
from film_probe import BUILD, Machine, Probe, W
import mesen_runner as mr
from tools.gsu.save_decode import MARK, decode

ROM = BUILD / "alpenglow_usb.sfc"
CART = 28                                               # MemoryType::GsuWorkRam


@pytest.fixture(scope="module", autouse=True)
def built():
    r = run_make("alpenglow-usb")
    assert r.returncode == 0, r.stdout + r.stderr


def fly(late_at=None, before=bytes(65536), port2=None, stop=None):          # (the emulator keeps a battery, too)
    """-> the .srm: power-on, no button, some 130 pictures; `late_at`: that one stands a frame too long."""
    a = Probe(rom=ROM, **(dict(port2=port2) if port2 else {}))
    m = a.m
    try:
        m.write_bytes(CART, 0, before)
        for k in range(900):
            m.advance(1)
            p, hold = a.u16("US_SHOWN"), a.u16("US_HOLD")
            if k == stop:
                break
            if k > 60 and not hold and late_at and p == late_at - 1:
                m.write_bytes(W, a.sym["ES_FS_CTL"] + 1, b"\0")       # FS_AGE: the band finds it a frame too young
                late_at, planted = None, True
            if k > 60 and not hold and p == 130:
                m.write_bytes(W, a.sym["US_SHOWN"], (5080).to_bytes(2, "little"))
            if m.read_bytes(CART, MARK, 6) == b"AGLOWD":
                break
        return bytes(m.read_bytes(CART, 0, 65536))
    finally:
        Machine.close_current()


def test_the_header_and_the_map():
    a, b = (BUILD / "alpenglow.sfc").read_bytes(), ROM.read_bytes()
    assert (a[0x7FD6], b[0x7FD6], a[0x7FBD], b[0x7FBD]) == (0x14, 0x15, 6, 6)
    assert a[0x8000:] == b[0x8000:], "beyond bank 0 it is the shipping film"


def test_a_film_that_had_no_late_picture():
    save = fly()
    text, code = decode(save)
    said = "\n".join(text)
    assert "0 PICTURES CAME LATE, AND NOT ALL WERE SHOWN" in said and code == 1, text      # (it was cut short, and that is said)
    assert "run 1," in text[0] and "came late                 0," in said and "chip did not answer       0" in said
    n, lo, hi = map(int, re.search(r"simulated\), (\d+) pictures .*?all within (-?\d+) \.\. (-?\d+)", said, re.S).groups())
    assert n > 100 and -90 < lo <= hi < 0, "Mesen's chip is faster than the cart core, in every picture"
    again, _ = decode(fly(before=save))
    assert "run 2," in again[0]


def test_a_film_with_a_late_picture():
    text, code = decode(fly(late_at=80))
    said = "\n".join(text)
    assert code == 1 and "1 PICTURE CAME LATE" in said and "late: 80\n" in said and "city 1," in said, text


def test_a_film_that_was_cut_off_and_a_damaged_save():
    save = bytearray(fly())
    save[0x5C00 + 300] ^= 1
    text, code = decode(save)
    assert code == 1 and "copy 1" in text[-1] and "sum is wrong" in text[-1]
    save[0x8C00 + 30] ^= 1
    assert decode(save)[1] == 2
    text, code = decode(fly(before=bytes(save), stop=200))
    assert code == 2 and "began and did not finish" in text[0], text


def test_a_multitap_is_an_answer_too():
    text, code = decode(fly(port2=mr.PORT2_MULTITAP))
    assert code == 1 and any("MULTITAP" in t for t in text), text
