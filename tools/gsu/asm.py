#!/usr/bin/env python3
"""gsu asm — SuperForge's own assembler for the GSU-2 (SuperFX) RISC core.

Written for this repo; no third-party assembler's code was consulted. The
encodings come from tools/gsu/isa.py, which cites fullsnes and records how
the book's three errata are resolved.

USAGE
    python3 tools/gsu/asm.py SRC.gsu -o OUT.bin [--inc OUT.inc]
        [--org EXPR | --org-symbol NAME --map symbol_map.json]
        [--ca65 OUT.s] [--list OUT.lst] [--prefix GSU_] [--strict]

  -o        the raw image (bytes from the origin, in address order)
  --inc     a ca65 include: `<PREFIX>ORG`, `<PREFIX>SIZE`, and one
            `<PREFIX><LABEL> = $xxxx` per `.export`ed label — what the
            65816 side uses to start the GSU at a routine and to check the
            image landed where the GSU expects it.
  --ca65    the same image as ca65 `.byte` source (an alternative to
            `.incbin` + the inc; it carries the labels as ca65 equates).
  --org-symbol/--map  take the origin from an allocator-emitted symbol in a
            symbol_map.json, so the address the code was assembled for is
            the address the allocator placed it at, by construction.

SYNTAX (case-insensitive mnemonics and registers r0..r15)

  label:            a global label     @local:  local to the last global
  NAME = expr       a constant         ; comment
  .org expr   .byte/.db a, "str", ...   .word/.dw a, ...   .res n[, fill]
  .align n[, fill]   .export a, b, ...   .assert expr[, "message"]

  expressions: $hex %bin decimal 0x.., labels, `*` (this address),
  unary - ~ < (low byte) > (high byte) ^ (bank byte), binary * / % + - << >>
  & | ^, parentheses.

  Official forms (the source/destination default to R0, selected by the
  FROM/TO/WITH prefixes, which are also accepted raw):
      add r5        add #3       ibt r1, #-4     iwt r2, #$1234
      ldw (r3)      stb (r4)     lms r1, ($20)   sm ($1234), r7
      jmp r11       ljmp r8      link #4         bra label
  Convenience forms — the assembler emits the prefixes:
      add r3, r5         R3 = R3 + R5     (WITH r3; ADD r5)
      add r3, r1, r5     R3 = R1 + R5     (FROM r1; TO r3; ADD r5)
      lsr r2  /  lsr r2, r6                (unary ops: Rd[, Rs])
      ldw r4, (r3)       stw (r3), r4     ldb/stb likewise
      move rD, rS (2s 1d)  moves rD, rS (2d Bs)  move rN, #imm (IBT/IWT)
      move rN, (addr)  move (addr), rN    (LMS/LM, SMS/SM by address)
      call label  = LINK #4 ; IWT R15,#label ; NOP
      ret         = JMP R11 ; NOP
      ljmp rB, rO = FROM rO ; LJMP rB       (PBR = rB, PC = rO)

DELAY SLOTS (fullsnes "Jump Notes"). After any branch, JMP, LJMP, LOOP or
any write to R15 (IWT/IBT/MOVE r15, an ALU op with TO r15), the GSU has
ALREADY FETCHED the next byte and executes it before the first instruction
at the target. A one-byte instruction there is the normal idiom (usually
NOP). A multi-byte instruction there takes its FIRST byte from the delay
slot and the rest from the target — almost always a bug, so the assembler
warns (an error under --strict). Prefixes before a Bxx survive the branch
(fullsnes "Prefix Opcodes"); prefixes before JMP/LJMP/LOOP do not.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

try:
    from tools.gsu import isa
except ImportError:                       # run as a script: tools/gsu/asm.py
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from tools.gsu import isa


class AsmError(Exception):
    def __init__(self, msg: str, where: str = ""):
        super().__init__(f"{where}: {msg}" if where else msg)


# ---------------------------------------------------------------------------
# expressions
# ---------------------------------------------------------------------------

_TOK = re.compile(r"""
    \s*(?:
      (?P<hex>\$[0-9a-fA-F]+|0[xX][0-9a-fA-F]+)
    | (?P<bin>%[01]+)
    | (?P<dec>\d+)
    | (?P<chr>'(?:[^'\\]|\\.)')
    | (?P<name>@?[A-Za-z_][A-Za-z0-9_.]*)
    | (?P<op><<|>>|<=|>=|<>|[-+*/%&|^~<>()=])
    )""", re.X)


def _tokens(text: str, where: str) -> list[tuple[str, str]]:
    out, pos = [], 0
    text = text.rstrip()
    while pos < len(text):
        m = _TOK.match(text, pos)
        if not m or m.end() == pos:
            raise AsmError(f"cannot parse expression near {text[pos:]!r}", where)
        pos = m.end()
        kind = m.lastgroup
        out.append((kind, m.group(kind)))
    return out


class _Unresolved(Exception):
    pass


class Expr:
    """A parsed expression; eval() resolves names through a callback."""

    _BIN = [("=", "<>", "<", ">", "<=", ">="), ("|",), ("^",), ("&",),
            ("<<", ">>"), ("+", "-"), ("*", "/", "%")]

    def __init__(self, text: str, where: str):
        self.text, self.where = text.strip(), where
        self.toks = _tokens(self.text, where)
        if not self.toks:
            raise AsmError("empty expression", where)
        self.i = 0
        self.tree = self._parse(0)
        if self.i != len(self.toks):
            raise AsmError(f"trailing junk in expression {self.text!r}", where)

    def _peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else (None, None)

    def _parse(self, level):
        if level == len(self._BIN):
            return self._unary()
        node = self._parse(level + 1)
        while True:
            kind, val = self._peek()
            if kind == "op" and val in self._BIN[level]:
                self.i += 1
                node = ("bin", val, node, self._parse(level + 1))
            else:
                return node

    def _unary(self):
        kind, val = self._peek()
        if kind == "op" and val in ("-", "~", "<", ">", "^", "+"):
            self.i += 1
            return ("un", val, self._unary())
        return self._primary()

    def _primary(self):
        kind, val = self._peek()
        if kind is None:
            raise AsmError(f"expression ends early: {self.text!r}", self.where)
        self.i += 1
        if kind == "hex":
            return ("num", int(val[1:] if val[0] == "$" else val[2:], 16))
        if kind == "bin":
            return ("num", int(val[1:], 2))
        if kind == "dec":
            return ("num", int(val))
        if kind == "chr":
            body = val[1:-1]
            return ("num", ord(body.encode().decode("unicode_escape")))
        if kind == "name":
            return ("name", val)
        if kind == "op" and val == "*":
            return ("pc",)
        if kind == "op" and val == "(":
            node = self._parse(0)
            k2, v2 = self._peek()
            if v2 != ")":
                raise AsmError(f"missing ')' in {self.text!r}", self.where)
            self.i += 1
            return node
        raise AsmError(f"unexpected {val!r} in {self.text!r}", self.where)

    def names(self, node=None) -> set[str]:
        node = self.tree if node is None else node
        if node[0] == "name":
            return {node[1]}
        out = set()
        for child in node[1:]:
            if isinstance(child, tuple):
                out |= self.names(child)
        return out

    def eval(self, lookup, pc: int) -> int:
        return self._ev(self.tree, lookup, pc)

    def _ev(self, n, lookup, pc):
        t = n[0]
        if t == "num":
            return n[1]
        if t == "pc":
            return pc
        if t == "name":
            return lookup(n[1])
        if t == "un":
            v = self._ev(n[2], lookup, pc)
            return {"-": -v, "+": v, "~": ~v, "<": v & 0xFF,
                    ">": (v >> 8) & 0xFF, "^": (v >> 16) & 0xFF}[n[1]]
        a, b = self._ev(n[2], lookup, pc), self._ev(n[3], lookup, pc)
        op = n[1]
        if op in ("/", "%") and b == 0:
            raise AsmError(f"division by zero in {self.text!r}", self.where)
        return {"+": a + b, "-": a - b, "*": a * b,
                "/": int(a / b) if (a < 0) != (b < 0) else a // b,
                "%": a % b, "<<": a << b, ">>": a >> b, "&": a & b,
                "|": a | b, "^": a ^ b, "=": int(a == b), "<>": int(a != b),
                "<": int(a < b), ">": int(a > b), "<=": int(a <= b),
                ">=": int(a >= b)}[op]


# ---------------------------------------------------------------------------
# statements
# ---------------------------------------------------------------------------

_REG = re.compile(r"^r(1[0-5]|[0-9])$", re.I)
_MEM = re.compile(r"^\((.*)\)$")


def _reg(tok: str) -> int | None:
    m = _REG.match(tok.strip())
    return int(m.group(1)) if m else None


def _split_operands(text: str) -> list[str]:
    """Split on top-level commas (not inside quotes or parentheses)."""
    out, depth, cur, q = [], 0, "", None
    for ch in text:
        if q:
            cur += ch
            if ch == q:
                q = None
            continue
        if ch in "\"'":
            q = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
            continue
        cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def _strip_comment(line: str) -> str:
    q = None
    for i, ch in enumerate(line):
        if q:
            if ch == q:
                q = None
        elif ch in "\"'":
            # a char literal like ';' — treat quotes as opaque
            q = ch
        elif ch == ";":
            return line[:i]
    return line


@dataclass
class Stmt:
    where: str
    src: str
    kind: str                  # label | equ | dir | insn
    name: str = ""
    args: list[str] = field(default_factory=list)
    scope: str = ""            # the global label in force (for @locals)
    addr: int = 0
    size: int = 0
    choice: str = ""           # pass-1 size decision for move/ibt pseudo forms


@dataclass
class Result:
    org: int
    image: bytes
    symbols: dict[str, int]
    exports: list[str]
    listing: list[str]
    warnings: list[str]


class Assembler:
    def __init__(self, org: int | None = None, strict: bool = False,
                 defines: dict[str, int] | None = None):
        self.cli_org = org
        self.strict = strict
        self.symbols: dict[str, int] = dict(defines or {})
        self.exports: list[str] = []
        self.warnings: list[str] = []
        self.include_dirs: list[str] = []
        self._depth = 0

    # -- source -> statements ------------------------------------------
    def parse(self, text: str, fname: str) -> list[Stmt]:
        stmts: list[Stmt] = []
        scope = ""
        for ln, raw in enumerate(text.splitlines(), 1):
            where = f"{fname}:{ln}"
            line = _strip_comment(raw).strip()
            while line:
                m = re.match(r"^(@?[A-Za-z_][A-Za-z0-9_]*):", line)
                if m:
                    lab = m.group(1)
                    if not lab.startswith("@"):
                        scope = lab
                    stmts.append(Stmt(where, raw, "label", lab, scope=scope))
                    line = line[m.end():].strip()
                    continue
                m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+)$", line)
                if m:
                    stmts.append(Stmt(where, raw, "equ", m.group(1),
                                      [m.group(2)], scope=scope))
                    break
                m = re.match(r"^(\.?[A-Za-z][A-Za-z0-9]*)\s*(.*)$", line)
                if not m:
                    raise AsmError(f"cannot parse {line!r}", where)
                word, rest = m.group(1).lower(), m.group(2).strip()
                if word.startswith("."):
                    if word == ".include":
                        stmts.extend(self._include(rest, fname, where))
                    elif word == ".equ":
                        a = _split_operands(rest)
                        stmts.append(Stmt(where, raw, "equ", a[0], [a[1]],
                                          scope=scope))
                    else:
                        stmts.append(Stmt(where, raw, "dir", word,
                                          _split_operands(rest), scope=scope))
                else:
                    stmts.append(Stmt(where, raw, "insn", word,
                                      _split_operands(rest), scope=scope))
                break
        return stmts

    def _include(self, rest: str, fname: str, where: str) -> list[Stmt]:
        """`.include "file"` — searched beside the including file, then in
        each -I directory. Generated tables (sin/recip LUTs, meshes) arrive
        this way, so the hand-written source stays readable."""
        name = rest.strip()
        if not (len(name) >= 2 and name[0] == name[-1] == '"'):
            raise AsmError(".include wants a quoted file name", where)
        name = name[1:-1]
        for d in [Path(fname).parent, *self.include_dirs]:
            cand = Path(d) / name
            if cand.is_file():
                self._depth += 1
                if self._depth > 16:
                    raise AsmError(".include nested too deep", where)
                try:
                    return self.parse(cand.read_text(), str(cand))
                finally:
                    self._depth -= 1
        raise AsmError(f".include: {name!r} not found", where)

    # -- symbols -------------------------------------------------------
    def _qual(self, name: str, scope: str) -> str:
        return f"{scope}{name}" if name.startswith("@") else name

    def _lookup(self, scope: str, strict: bool):
        def lk(name: str) -> int:
            q = self._qual(name, scope)
            if q in self.symbols:
                return self.symbols[q]
            if strict:
                raise AsmError(f"undefined symbol {name!r}")
            raise _Unresolved(name)
        return lk

    def value(self, text: str, st: Stmt, strict: bool = True) -> int:
        e = Expr(text, st.where)
        try:
            return e.eval(self._lookup(st.scope, strict), st.addr)
        except AsmError as exc:
            raise AsmError(str(exc), st.where) from None

    def try_value(self, text: str, st: Stmt) -> int | None:
        try:
            return self.value(text, st, strict=False)
        except _Unresolved:
            return None

    # -- the two passes --------------------------------------------------
    def assemble(self, text: str, fname: str = "<src>") -> Result:
        stmts = self.parse(text, fname)
        org = self.cli_org
        # pass 1: addresses + size decisions
        pc = org
        for st in stmts:
            if st.kind == "dir" and st.name == ".org":
                v = self.value(st.args[0], st)
                if pc is not None and org is not None and pc != org:
                    raise AsmError(".org after code: one contiguous image "
                                   "per source file", st.where)
                if self.cli_org is not None and v != self.cli_org:
                    raise AsmError(
                        f".org ${v:X} disagrees with the origin given on the "
                        f"command line (${self.cli_org:X})", st.where)
                org = pc = v
                continue
            if pc is None and st.kind in ("label", "insn", "dir"):
                raise AsmError("no origin: give .org or --org/--org-symbol",
                               st.where)
            st.addr = pc if pc is not None else 0
            if st.kind == "label":
                q = self._qual(st.name, st.scope)
                if q in self.symbols:
                    raise AsmError(f"duplicate label {st.name!r}", st.where)
                self.symbols[q] = pc
            elif st.kind == "equ":
                v = self.try_value(st.args[0], st)
                if v is None:
                    raise AsmError(f"constant {st.name} uses a symbol not "
                                   f"yet defined (define constants before "
                                   f"use)", st.where)
                if st.name in self.symbols and self.symbols[st.name] != v:
                    raise AsmError(f"duplicate symbol {st.name!r}", st.where)
                self.symbols[st.name] = v
            elif st.kind == "dir":
                st.size = self._dir_size(st, pc)
                pc += st.size
            else:
                st.size = len(self._encode(st, final=False))
                pc += st.size
        if org is None:
            org = 0
        # pass 2: emit
        image = bytearray()
        listing: list[str] = []
        prev_jump: Stmt | None = None
        for st in stmts:
            if st.kind == "dir":
                data = self._dir_emit(st)
            elif st.kind == "insn":
                data = self._encode(st, final=True)
            else:
                if st.kind == "label":
                    listing.append(f"{st.addr:06X}            {st.src.rstrip()}")
                continue
            if len(data) != st.size:
                raise AsmError("internal: size changed between passes "
                               f"({st.size} -> {len(data)})", st.where)
            if prev_jump is not None and st.kind == "insn" and data:
                if self._is_prefix(st) or len(data) > 1:
                    if len(data) > 1 and not self._is_prefix(st):
                        msg = (f"{st.where}: multi-byte instruction "
                               f"'{st.src.strip()}' sits in the delay slot of "
                               f"'{prev_jump.src.strip()}' — only its first "
                               f"byte executes from here (fullsnes Jump Notes "
                               f"case 3)")
                        if self.strict:
                            raise AsmError(msg)
                        self.warnings.append(msg)
            if st.kind == "insn" and data:
                prev_jump = st if self._is_jump(st, data) else None
            elif st.kind == "dir" and data:
                prev_jump = None
            image += data
            listing.append(f"{st.addr:06X} {data[:6].hex(' ').upper():<17} "
                           f"{st.src.rstrip()}")
        for st in stmts:
            if st.kind == "dir" and st.name == ".assert":
                v = self.value(st.args[0], st)
                if not v:
                    msg = st.args[1].strip('"') if len(st.args) > 1 else \
                        f"assertion failed: {st.args[0]}"
                    raise AsmError(msg, st.where)
        for name in self.exports:
            if name not in self.symbols:
                raise AsmError(f".export of undefined symbol {name!r}")
        return Result(org, bytes(image), dict(self.symbols),
                      list(self.exports), listing, self.warnings)

    # -- directives --------------------------------------------------------
    def _dir_size(self, st: Stmt, pc: int) -> int:
        n = st.name
        if n in (".byte", ".db"):
            return sum(len(_unquote(a)) if a[:1] == '"' else 1 for a in st.args)
        if n in (".word", ".dw"):
            return 2 * len(st.args)
        if n == ".res":
            return self.value(st.args[0], st)
        if n == ".align":
            a = self.value(st.args[0], st)
            if a <= 0 or a & (a - 1):
                raise AsmError(".align takes a power of two", st.where)
            return (-pc) % a
        if n in (".export", ".assert"):
            if n == ".export":
                self.exports += [a.strip() for a in st.args]
            return 0
        raise AsmError(f"unknown directive {n}", st.where)

    def _dir_emit(self, st: Stmt) -> bytes:
        n = st.name
        out = bytearray()
        if n in (".byte", ".db"):
            for a in st.args:
                if a[:1] == '"':
                    out += _unquote(a)
                else:
                    v = self.value(a, st)
                    _range(v, -128, 255, "byte", st)
                    out.append(v & 0xFF)
        elif n in (".word", ".dw"):
            for a in st.args:
                v = self.value(a, st)
                _range(v, -32768, 65535, "word", st)
                out += (v & 0xFFFF).to_bytes(2, "little")
        elif n in (".res", ".align"):
            fill = self.value(st.args[1], st) if len(st.args) > 1 else 0
            out += bytes([fill & 0xFF]) * st.size
        return bytes(out)

    # -- instructions ------------------------------------------------------
    @staticmethod
    def _is_prefix(st: Stmt) -> bool:
        return st.name in ("to", "with", "from", "alt1", "alt2", "alt3")

    @staticmethod
    def _is_jump(st: Stmt, data: bytes) -> bool:
        if st.name in isa.JUMPS or st.name in ("call", "ret"):
            return st.name not in ("call", "ret")   # pseudo ops carry their NOP
        # writes to R15: iwt/ibt/move r15, or an op whose Dreg is r15
        if st.name in ("iwt", "ibt", "move", "lm", "lms", "lea") and st.args:
            return _reg(st.args[0]) == 15
        if st.args and _reg(st.args[0]) == 15 and st.name in (
                isa.ALU_OPS | set(isa.IMPLIED_USES) | {"ldw", "ldb", "moves"}):
            return True
        return False

    def _imm(self, tok: str, st: Stmt, final: bool) -> int:
        if not tok.startswith("#"):
            raise AsmError(f"expected an immediate '#...', got {tok!r}",
                           st.where)
        if final:
            return self.value(tok[1:], st)
        v = self.try_value(tok[1:], st)
        return 0 if v is None else v

    def _regarg(self, tok: str, st: Stmt, lo=0, hi=15) -> int:
        r = _reg(tok)
        if r is None:
            raise AsmError(f"expected a register r0..r15, got {tok!r}",
                           st.where)
        if not lo <= r <= hi:
            raise AsmError(f"{st.name} takes r{lo}..r{hi}, got r{r}",
                           st.where)
        return r

    @staticmethod
    def _sel(rd: int | None, rs: int | None) -> bytes:
        """Prefixes selecting Dreg=rd, Sreg=rs (None = not used)."""
        if rd is not None and rs is not None and rd == rs:
            return b"" if rd == 0 else bytes([0x20 | rd])        # WITH
        out = b""
        if rs is not None and rs != 0:
            out += bytes([0xB0 | rs])                              # FROM
        if rd is not None and rd != 0:
            out += bytes([0x10 | rd])                              # TO
        return out

    def _encode(self, st: Stmt, final: bool) -> bytes:
        try:
            return self._encode_inner(st, final)
        except AsmError as e:
            if str(e).startswith(st.where):
                raise
            raise AsmError(str(e), st.where) from None

    def _encode_inner(self, st: Stmt, final: bool) -> bytes:
        n, a = st.name, st.args
        pre = lambda p: b"" if p is None else bytes([p])   # noqa: E731

        # ---- pseudo ops --------------------------------------------------
        if n == "call":
            self._nargs(st, 1)
            tgt = self._val16(a[0], st, final)
            return bytes([isa.LINK_BASE | 4, isa.IWT_BASE | 15]) + \
                tgt.to_bytes(2, "little") + b"\x01"
        if n == "ret":
            self._nargs(st, 0)
            return bytes([0x9B, 0x01])                    # JMP R11 ; NOP
        if n == "lea":
            self._nargs(st, 2)
            r = self._regarg(a[0], st)
            return bytes([isa.IWT_BASE | r]) + \
                self._val16(a[1], st, final).to_bytes(2, "little")
        if n in ("move", "moves") and len(a) == 2 and n == "move":
            dm, sm_ = _MEM.match(a[0]), _MEM.match(a[1])
            if a[1].startswith("#"):
                r = self._regarg(a[0], st)
                return self._ibt_or_iwt(st, r, a[1], final)
            if sm_ and _reg(a[1]) is None:        # move rN, (addr)
                r = self._regarg(a[0], st)
                return self._mem(st, r, sm_.group(1), load=True, final=final)
            if dm and _reg(a[0]) is None:         # move (addr), rN
                r = self._regarg(a[1], st)
                return self._mem(st, r, dm.group(1), load=False, final=final)
            rd, rs = self._regarg(a[0], st), self._regarg(a[1], st)
            return bytes([0x20 | rs, 0x10 | rd])
        if n == "moves":
            self._nargs(st, 2)
            rd, rs = self._regarg(a[0], st), self._regarg(a[1], st)
            return bytes([0x20 | rd, 0xB0 | rs])
        if n in ("movew", "moveb"):
            self._nargs(st, 2)
            op = "w" if n == "movew" else "b"
            if _MEM.match(a[1]):
                return self._encode_inner(Stmt(st.where, st.src, "insn",
                                               "ld" + op, a, st.scope,
                                               st.addr), final)
            return self._encode_inner(Stmt(st.where, st.src, "insn",
                                           "st" + op, a, st.scope, st.addr),
                                      final)

        # ---- immediates / memory ----------------------------------------
        if n == "ibt":
            self._nargs(st, 2)
            r = self._regarg(a[0], st)
            v = self._imm(a[1], st, final)
            _range(v, -128, 127, "IBT immediate (sign-extended byte)", st)
            return bytes([isa.IBT_BASE | r, v & 0xFF])
        if n == "iwt":
            self._nargs(st, 2)
            r = self._regarg(a[0], st)
            v = self._imm(a[1], st, final)
            _range(v, -32768, 65535, "IWT immediate", st)
            return bytes([isa.IWT_BASE | r]) + (v & 0xFFFF).to_bytes(2, "little")
        if n in ("lms", "lm"):
            self._nargs(st, 2)
            r = self._regarg(a[0], st)
            m = _MEM.match(a[1])
            if not m:
                raise AsmError(f"{n} wants '(addr)'", st.where)
            return self._mem(st, r, m.group(1), True, final, force=n)
        if n in ("sms", "sm"):
            self._nargs(st, 2)
            m = _MEM.match(a[0])
            if not m:
                raise AsmError(f"{n} wants '(addr)' first", st.where)
            r = self._regarg(a[1], st)
            return self._mem(st, r, m.group(1), False, final, force=n)

        # ---- branches ----------------------------------------------------
        if n in isa.BRANCHES:
            self._nargs(st, 1)
            op = isa.BRANCHES[n]
            if not final:
                return bytes([op, 0])
            tgt = self.value(a[0], st)
            disp = tgt - (st.addr + 2)
            if not -128 <= disp <= 127:
                raise AsmError(f"branch target out of range ({disp:+d} bytes)",
                               st.where)
            return bytes([op, disp & 0xFF])

        if n == "link":
            self._nargs(st, 1)
            v = self._imm(a[0], st, final)
            _range(v, 1, 4, "LINK #n", st)
            return bytes([isa.LINK_BASE | v])

        # ---- load / store through a register ------------------------------
        if n in ("ldw", "ldb"):
            p, base, lo, hi = isa.REG_OPS[n]
            if len(a) == 1:
                rd, mem = None, a[0]
            else:
                self._nargs(st, 2)
                rd, mem = self._regarg(a[0], st), a[1]
            m = _MEM.match(mem)
            if not m:
                raise AsmError(f"{n} wants '(rN)'", st.where)
            rn = self._regarg(m.group(1), st, lo, hi)
            return self._sel(rd, None) + pre(p) + bytes([base | rn])
        if n in ("stw", "stb"):
            p, base, lo, hi = isa.REG_OPS[n]
            if len(a) == 1:
                rs, mem = None, a[0]
            else:
                self._nargs(st, 2)
                mem, rs = a[0], self._regarg(a[1], st)
            m = _MEM.match(mem)
            if not m:
                raise AsmError(f"{n} wants '(rN)'", st.where)
            rn = self._regarg(m.group(1), st, lo, hi)
            return self._sel(None, rs) + pre(p) + bytes([base | rn])

        # ---- ljmp (bank register in the opcode, PC from Sreg) ------------
        if n == "ljmp":
            p, base, lo, hi = isa.REG_OPS[n]
            if len(a) == 2:
                rb = self._regarg(a[0], st, lo, hi)
                ro = self._regarg(a[1], st)
                return self._sel(None, ro) + pre(p) + bytes([base | rb])
            self._nargs(st, 1)
            return pre(p) + bytes([base | self._regarg(a[0], st, lo, hi)])

        # ---- cmp: Sreg - Rn, no destination ------------------------------
        if n == "cmp":
            p, base, lo, hi = isa.REG_OPS[n]
            if len(a) == 2:
                rs = self._regarg(a[0], st)
                rn = self._regarg(a[1], st, lo, hi)
                return self._sel(None, rs) + pre(p) + bytes([base | rn])
            self._nargs(st, 1)
            return pre(p) + bytes([base | self._regarg(a[0], st, lo, hi)])

        # ---- ALU (register or 4-bit immediate), 1/2/3 operands -------------
        if n in isa.ALU_OPS:
            if len(a) == 1:
                rd = rs = None
                operand = a[0]
            elif len(a) == 2:
                rd = rs = self._regarg(a[0], st)
                operand = a[1]
            elif len(a) == 3:
                rd, rs = self._regarg(a[0], st), self._regarg(a[1], st)
                operand = a[2]
            else:
                raise AsmError(f"{n} takes 1-3 operands", st.where)
            if operand.startswith("#"):
                if n not in isa.IMM4_OPS:
                    raise AsmError(f"{n} has no immediate form", st.where)
                p, base, lo, hi = isa.IMM4_OPS[n]
                v = self._imm(operand, st, final)
                _range(v, lo, hi, f"{n} #n", st)
                return self._sel(rd, rs) + bytes([p, base | v])
            p, base, lo, hi = isa.REG_OPS[n]
            rn = self._regarg(operand, st, lo, hi)
            return self._sel(rd, rs) + pre(p) + bytes([base | rn])

        # ---- other register-operand ops ----------------------------------
        if n in isa.REG_OPS:
            self._nargs(st, 1)
            p, base, lo, hi = isa.REG_OPS[n]
            return pre(p) + bytes([base | self._regarg(a[0], st, lo, hi)])

        # ---- implied (with the unary convenience forms) -------------------
        if n in isa.IMPLIED:
            p, op = isa.IMPLIED[n]
            body = pre(p) + bytes([op])
            if not a:
                return body
            uses = isa.IMPLIED_USES.get(n)
            if uses is None:
                raise AsmError(f"{n} takes no operands", st.where)
            us, ud = uses
            if len(a) == 1:
                r = self._regarg(a[0], st)
                rd = r if ud else None
                rs = r if us else None
            elif len(a) == 2 and us and ud:
                rd, rs = self._regarg(a[0], st), self._regarg(a[1], st)
            else:
                raise AsmError(f"{n}: too many operands", st.where)
            return self._sel(rd, rs) + body

        raise AsmError(f"unknown mnemonic {n!r}", st.where)

    def _nargs(self, st: Stmt, k: int):
        if len(st.args) != k:
            raise AsmError(f"{st.name} takes {k} operand(s), got "
                           f"{len(st.args)}", st.where)

    def _val16(self, text: str, st: Stmt, final: bool) -> int:
        v = self.value(text, st) if final else (self.try_value(text, st) or 0)
        _range(v, -32768, 65535, "16-bit value", st)
        return v & 0xFFFF

    def _ibt_or_iwt(self, st: Stmt, r: int, tok: str, final: bool) -> bytes:
        if not final:
            v = self.try_value(tok[1:], st)
            st.choice = "ibt" if v is not None and -128 <= v <= 127 else "iwt"
        if st.choice == "ibt":
            v = self._imm(tok, st, final)
            return bytes([isa.IBT_BASE | r, v & 0xFF])
        v = self._imm(tok, st, final)
        _range(v, -32768, 65535, "immediate", st)
        return bytes([isa.IWT_BASE | r]) + (v & 0xFFFF).to_bytes(2, "little")

    def _mem(self, st: Stmt, r: int, addr_text: str, load: bool, final: bool,
             force: str = "") -> bytes:
        """LMS/SMS (short: even address < $200) or LM/SM (any 16-bit)."""
        if not final and not force:
            v = self.try_value(addr_text, st)
            st.choice = "short" if v is not None and 0 <= v <= 0x1FE \
                and not v & 1 else "long"
        choice = {"lms": "short", "sms": "short", "lm": "long",
                  "sm": "long"}.get(force, st.choice)
        v = self.value(addr_text, st) if final else \
            (self.try_value(addr_text, st) or 0)
        alt = isa.ALT1 if load else isa.ALT2
        if choice == "short":
            if final and (v & 1 or not 0 <= v <= 0x1FE):
                raise AsmError(f"short address must be even and < $200, got "
                               f"${v:X}", st.where)
            return bytes([alt, isa.IBT_BASE | r, (v >> 1) & 0xFF])
        _range(v, 0, 0xFFFF, "RAM address", st)
        return bytes([alt, isa.IWT_BASE | r]) + (v & 0xFFFF).to_bytes(2, "little")


def _unquote(tok: str) -> bytes:
    return tok.strip()[1:-1].encode("latin-1").decode("unicode_escape") \
        .encode("latin-1")


def _range(v: int, lo: int, hi: int, what: str, st: Stmt):
    if not lo <= v <= hi:
        raise AsmError(f"{what} out of range: {v} not in [{lo}, {hi}]",
                       st.where)


# ---------------------------------------------------------------------------
# outputs
# ---------------------------------------------------------------------------

def ca65_inc(res: Result, prefix: str, src_name: str) -> str:
    lines = [f"; GENERATED by tools/gsu/asm.py from {src_name} — do not edit.",
             "; GSU-side addresses of the exported labels (GSU program bank",
             "; space). Pin the origin at the .incbin site against the",
             "; allocator's claim so a drift stops the build.",
             f"{prefix}ORG = ${res.org:04X}",
             f"{prefix}SIZE = {len(res.image)}"]
    for name in res.exports:
        lines.append(f"{prefix}{name.upper()} = ${res.symbols[name] & 0xFFFF:04X}")
    return "\n".join(lines) + "\n"


def ca65_source(res: Result, prefix: str, src_name: str) -> str:
    out = [f"; GENERATED by tools/gsu/asm.py from {src_name} — do not edit.",
           f"; {len(res.image)} bytes of GSU code/data assembled for "
           f"${res.org:04X}."]
    for i in range(0, len(res.image), 16):
        chunk = res.image[i:i + 16]
        out.append("    .byte " + ", ".join(f"${b:02X}" for b in chunk))
    for name in res.exports:
        out.append(f"{prefix}{name.upper()} = ${res.symbols[name] & 0xFFFF:04X}")
    return "\n".join(out) + "\n"


def assemble_text(text: str, org: int | None = None, strict: bool = False,
                  fname: str = "<src>",
                  defines: dict[str, int] | None = None,
                  include_dirs: list[str] | None = None) -> Result:
    a = Assembler(org=org, strict=strict, defines=defines)
    a.include_dirs = list(include_dirs or [])
    return a.assemble(text, fname)


def _org_from_map(map_path: str, symbol: str) -> int:
    data = json.loads(Path(map_path).read_text())
    found = _find_symbol(data, symbol)
    if found is None:
        raise SystemExit(f"gsu asm: symbol {symbol} not in {map_path}")
    return found


def _find_symbol(node, symbol):
    if isinstance(node, dict):
        if symbol in node and isinstance(node[symbol], int):
            return node[symbol]
        if node.get("symbol") == symbol or node.get("sym") == symbol:
            for k in ("start", "offset", "value", "addr"):
                if isinstance(node.get(k), int):
                    return node[k]
        for v in node.values():
            r = _find_symbol(v, symbol)
            if r is not None:
                return r
    elif isinstance(node, list):
        for v in node:
            r = _find_symbol(v, symbol)
            if r is not None:
                return r
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("src")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--inc")
    ap.add_argument("--ca65")
    ap.add_argument("--list")
    ap.add_argument("--org")
    ap.add_argument("--org-symbol")
    ap.add_argument("--map")
    ap.add_argument("--prefix", default="GSU_")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("-I", dest="incdir", action="append", default=[],
                    help="extra .include search directory")
    ap.add_argument("-D", action="append", default=[],
                    help="NAME=VALUE constant visible to the source")
    args = ap.parse_args(argv)
    org = None
    if args.org:
        org = int(args.org.lstrip("$"), 16) if args.org.startswith("$") \
            else int(args.org, 0)
    if args.org_symbol:
        if not args.map:
            ap.error("--org-symbol needs --map")
        org = _org_from_map(args.map, args.org_symbol)
    defines = {}
    for d in args.D:
        k, v = d.split("=", 1)
        defines[k] = int(v.lstrip("$"), 16) if v.startswith("$") else int(v, 0)
    src = Path(args.src)
    try:
        res = assemble_text(src.read_text(), org=org, strict=args.strict,
                            fname=str(src), defines=defines,
                            include_dirs=args.incdir)
    except AsmError as e:
        print(f"gsu asm: error: {e}", file=sys.stderr)
        return 1
    for w in res.warnings:
        print(f"gsu asm: warning: {w}", file=sys.stderr)
    Path(args.out).write_bytes(res.image)
    if args.inc:
        Path(args.inc).write_text(ca65_inc(res, args.prefix, src.name))
    if args.ca65:
        Path(args.ca65).write_text(ca65_source(res, args.prefix, src.name))
    if args.list:
        Path(args.list).write_text("\n".join(res.listing) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
