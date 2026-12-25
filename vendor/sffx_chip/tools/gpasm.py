#!/usr/bin/env python3
# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
"""gpasm: assembler for the geometry processor (docs/SPEC_GP.md).

    gpasm.py IN.gp [-o OUT.bin] [-l OUT.lst]

One instruction a line; ';' starts a comment. Directives:
    .reg NAME [N]       reserve N data words (default 1), first at NAME
    .equ NAME, EXPR     a constant
    label:
Operands: a data word by NAME or NAME+n; '#expr' a 9-bit immediate where the spec allows
one; LI and LIH take a bare expression. '[p]' and '[p]+' for the memory instructions.
Ports: ACT.w VTX.w TRI LNK CMAP ACTX CTL-names; an index may be written idx/1 or idx/2
(shifted right by 10 or 20). 'MOV d, a' assembles as ADD d, a, word 0.
OUT.bin is the PLOAD image: three 16-bit words an instruction, padded to 1,024 (HALT).
"""
from __future__ import annotations

import re
import struct
import sys

PROG_WORDS = 1024
OPS = dict(HALT=0x00, LI=0x01, LIH=0x02, ADD=0x03, SUB=0x04, AND=0x05, OR=0x06, XOR=0x07,
           MIN=0x08, MAX=0x09, SHL=0x0A, SHR=0x0B, SAR=0x0C, ASH=0x0D, EXT=0x0E, EXTS=0x0F,
           CLZ=0x10, MUL=0x11, DIV=0x12, LDX=0x13, STX=0x14, BEQ=0x15, BNE=0x16, BLT=0x17,
           BGE=0x18, JMP=0x19, CALL=0x1A, RET=0x1B, JMPX=0x1C, ROMW=0x1D, ROMS=0x1E,
           ROMD=0x1F, RAMR=0x20, RAMW=0x21, IN=0x22, OUT=0x23, SPAN=0x24)
ALU = ("ADD", "SUB", "AND", "OR", "XOR", "MIN", "MAX", "SHL", "SHR", "SAR", "ASH")
BRANCH = ("BEQ", "BNE", "BLT", "BGE")
MULK = {0: 0, 4: 1, 8: 2, 14: 3, 16: 4, 24: 5}
DIVK = {0: 0, 16: 1, 24: 2, 30: 3}
PORTS = {f"ACT.{i}": i for i in range(16)}
PORTS.update({f"VTX.{i}": 16 + i for i in range(3)})
PORTS.update(TRI=32, LNK=48, CMAP=64, ACTX=96)
PORTS.update(ERR=80, LIST=81, LBEG=82, LEND=83, PIC=84, FBASE=85, SYNC=86, DONE=87,
             NSUB=88, NKEPT=89, NDROP=90, NPEAK=91, PLOAD=92)


class AsmError(Exception):
    pass


def enc(op: str, d=0, a=0, b=0, m=0) -> int:
    return OPS[op] << 30 | (d & 511) << 21 | (a & 511) << 12 | (b & 511) << 3 | (m & 7)


class Program:
    def __init__(self):
        self.words: list[int] = []
        self.src: list[str] = []
        self.labels: dict[str, int] = {}
        self.regs: dict[str, int] = {}
        self.next_reg = 1


def assemble(text: str) -> Program:
    p = Program()
    equs: dict[str, int] = {}
    lines = []
    for no, raw in enumerate(text.splitlines(), 1):
        s = raw.split(";", 1)[0].strip()
        while True:
            m = re.match(r"([A-Za-z_]\w*):\s*", s)
            if not m:
                break
            if m[1] in p.labels:
                raise AsmError(f"line {no}: label {m[1]} twice")
            p.labels[m[1]] = len(lines)
            s = s[m.end():]
        if not s:
            continue
        if s.startswith(".reg"):
            f = s.split()
            if f[1] in p.regs:
                raise AsmError(f"line {no}: register {f[1]} twice")
            p.regs[f[1]] = p.next_reg
            p.next_reg += int(f[2]) if len(f) > 2 else 1
            if p.next_reg > 511:
                raise AsmError(f"line {no}: data RAM full")
        elif s.startswith(".equ"):
            n, e = s[4:].split(",", 1)
            equs[n.strip()] = int(eval(e, {}, equs))
        else:
            lines.append((no, s))

    def num(e):
        return int(eval(e, {"__builtins__": {}}, equs))

    def reg(t):
        m = re.fullmatch(r"(\w+)(?:\+(\w+))?", t)
        if m and m[1] in p.regs:
            return p.regs[m[1]] + (num(m[2]) if m[2] else 0)
        if t == "ZERO":
            return 0
        raise AsmError(f"unknown data word '{t}'")

    def imm(e, lo, hi):
        v = num(e)
        if not lo <= v <= hi:
            raise AsmError(f"immediate {v} outside {lo}..{hi}")
        return v

    def regimm(t):
        if t.startswith("#"):
            return imm(t[1:], -256, 255), 1
        return reg(t), 0

    def target(t):
        if t not in p.labels:
            raise AsmError(f"unknown label '{t}'")
        return p.labels[t]

    def index(t):
        r, _, s = t.partition("/")
        k = int(s) if s else 0
        if k not in (0, 1, 2):
            raise AsmError("index shift must be /0 /1 /2")
        return reg(r), k

    def port(t):
        if t not in PORTS:
            raise AsmError(f"unknown port '{t}'")
        return PORTS[t]

    def mem(t):
        m = re.fullmatch(r"\[(.+?)\](\+?)", t)
        if not m:
            raise AsmError(f"expected [word], got '{t}'")
        return reg(m[1]), 1 if m[2] else 0

    def one(s):
        mn, _, rest = s.partition(" ")
        mn = mn.upper()
        o = [x.strip() for x in rest.split(",")] if rest.strip() else []
        if mn == "MOV":
            return enc("ADD", reg(o[0]), reg(o[1]))
        if mn in ALU:
            b, m = regimm(o[2])
            return enc(mn, reg(o[0]), reg(o[1]), b, m)
        if mn in ("LI", "LIH"):
            v = imm(o[1], -131072, 131071) if mn == "LI" else imm(o[1], -131072, 262143)
            return enc(mn, reg(o[0]), v >> 9, v)
        if mn in ("EXT", "EXTS"):
            pos, ln = imm(o[2], 0, 31), imm(o[3], 1, 16)
            return enc(mn, reg(o[0]), reg(o[1]), pos | (ln - 1) << 5)
        if mn == "CLZ":
            return enc(mn, reg(o[0]), reg(o[1]))
        if mn == "MUL" and o[2].startswith("#"):
            return enc("MUL", reg(o[0]), reg(o[1]), imm(o[2][1:], -256, 255), 7)
        if (m := re.fullmatch(r"(MUL|DIV)(\d*)", mn)):
            tab, k = (MULK, DIVK)[m[1] == "DIV"], int(m[2] or 0)
            if k not in tab:
                raise AsmError(f"no shift {k} for {m[1]}")
            return enc(m[1], reg(o[0]), reg(o[1]), reg(o[2]), tab[k])
        if mn == "LDX":
            return enc(mn, reg(o[0]), reg(o[1]), reg(o[2]))
        if mn == "STX":
            return enc(mn, reg(o[0]), reg(o[2]), reg(o[1]))
        if mn in BRANCH:
            b, m = regimm(o[1])
            t = target(o[2])
            return enc(mn, t & 511, reg(o[0]), b, m | (t >> 9) << 2)
        if mn in ("JMP", "CALL"):
            t = target(o[0])
            return enc(mn, t & 511, 0, 0, (t >> 9) << 2)
        if mn == "JMPX":
            t = target(o[0])
            return enc(mn, t & 511, reg(o[1]), 0, (t >> 9) << 2)
        if mn in ("RET", "HALT"):
            return enc(mn)
        if mn in ("ROMW", "ROMS", "ROMD", "RAMR"):
            a, m = mem(o[1])
            return enc(mn, reg(o[0]), a, 0, m)
        if mn == "RAMW":
            a, m = mem(o[0])
            return enc(mn, 0, a, reg(o[1]), m)
        if mn == "IN":
            a, k = index(o[2]) if len(o) > 2 else (0, 0)
            return enc(mn, reg(o[0]), a, port(o[1]), k)
        if mn == "OUT":
            a, k = index(o[1]) if len(o) > 2 else (0, 0)
            b, im = regimm(o[-1])
            return enc(mn, port(o[0]), a, b, k | im << 2)
        if mn == "SPAN":
            return enc(mn, 0, reg(o[0]))
        raise AsmError(f"unknown instruction '{mn}'")

    for no, s in lines:
        try:
            p.words.append(one(s))
        except (AsmError, IndexError, SyntaxError, NameError) as e:
            raise AsmError(f"line {no}: {s}: {e}") from None
        p.src.append(s)
    if len(p.words) > PROG_WORDS:
        raise AsmError(f"program is {len(p.words)} words, {PROG_WORDS} fit")
    return p


def image(words: list[int]) -> bytes:
    w = list(words) + [0] * (PROG_WORDS - len(words))
    return b"".join(struct.pack("<HHH", x & 0xFFFF, x >> 16 & 0xFFFF, x >> 32) for x in w)


def main(argv) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("-o")
    ap.add_argument("-l")
    a = ap.parse_args(argv)
    p = assemble(open(a.src).read())
    if a.o:
        open(a.o, "wb").write(image(p.words))
    if a.l:
        at = {}
        for n, v in p.labels.items():
            at.setdefault(v, []).append(n)
        with open(a.l, "w") as f:
            for i, (w, s) in enumerate(zip(p.words, p.src)):
                for n in at.get(i, []):
                    f.write(f"{n}:\n")
                f.write(f"  {i:4d} {w:09X}  {s}\n")
    print(f"{a.src}: {len(p.words)} of {PROG_WORDS} program words, "
          f"{p.next_reg} of 512 data words")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
