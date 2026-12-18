"""GSU assembler unit tests — every GSU-2 opcode's encoding, from fullsnes.

The expected bytes below are transcribed from fullsnes' opcode tables
("SNES Cart GSU-n CPU MOV / ALU / JMP and Prefix Opcodes"), NOT generated
from tools/gsu/isa.py — a table checked against itself would be the
tautology CLAUDE.md rule 2 forbids. Where fullsnes lists a book erratum the
test names it and pins the silicon's behaviour (BGE/BLT, MOVES, LJMP).

Pure Python; no emulator. The emulator-side proof that the encodings
EXECUTE as intended is tests/test_gsu_demo.py (cart RAM equals the
reference render).
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.gsu.asm import AsmError, assemble_text  # noqa: E402


def enc(src: str, org: int = 0x8000) -> str:
    return assemble_text(src, org=org).image.hex(" ").upper()


# (source line, expected bytes) — fullsnes column "Opcode".
TABLE = [
    # --- special ---------------------------------------------------------
    ("stop", "00"), ("nop", "01"), ("cache", "02"),
    # --- shifts / rotates ---------------------------------------------------
    ("lsr", "03"), ("rol", "04"), ("asr", "96"), ("ror", "97"),
    ("div2", "3D 96"),
    # --- prefixes ------------------------------------------------------------
    ("alt1", "3D"), ("alt2", "3E"), ("alt3", "3F"),
    ("to r0", "10"), ("to r15", "1F"), ("with r7", "27"), ("from r11", "BB"),
    # --- MOV register / immediate ----------------------------------------------
    ("move r1, r2", "22 11"),            # 2s 1d   MOVE Rd,Rs
    ("moves r1, r2", "21 B2"),           # 2d Bs   MOVES Rd,Rs (book erratum)
    ("ibt r3, #-1", "A3 FF"), ("ibt r0, #127", "A0 7F"),
    ("iwt r4, #$1234", "F4 34 12"), ("iwt r15, #$8000", "FF 00 80"),
    # --- ROM byte loads --------------------------------------------------------
    ("getb", "EF"), ("getbh", "3D EF"), ("getbl", "3E EF"),
    ("getbs", "3F EF"), ("getc", "DF"),
    # --- RAM loads / stores -------------------------------------------------------
    ("ldb (r5)", "3D 45"), ("ldw (r11)", "4B"), ("ldw (r0)", "40"),
    ("lm r3, ($1234)", "3D F3 34 12"), ("lms r3, ($1FE)", "3D A3 FF"),
    ("stb (r2)", "3D 32"), ("stw (r9)", "39"),
    ("sm ($ABCD), r6", "3E F6 CD AB"), ("sms ($20), r6", "3E A6 10"),
    ("sbk", "90"),
    # --- banks / bitmap ---------------------------------------------------------
    ("ramb", "3E DF"), ("romb", "3F DF"),
    ("cmode", "3D 4E"), ("color", "4E"), ("plot", "4C"), ("rpix", "3D 4C"),
    # --- ALU ------------------------------------------------------------------
    ("add r5", "55"), ("add #5", "3E 55"), ("adc r5", "3D 55"),
    ("adc #5", "3F 55"), ("sub r6", "66"), ("sub #6", "3E 66"),
    ("sbc r6", "3D 66"), ("cmp r6", "3F 66"),
    ("and r7", "77"), ("and #7", "3E 77"), ("bic r7", "3D 77"),
    ("bic #7", "3F 77"), ("or r12", "CC"), ("or #12", "3E CC"),
    ("xor r12", "3D CC"), ("xor #12", "3F CC"), ("not", "4F"),
    # --- inc / dec / byte ops -----------------------------------------------
    ("inc r14", "DE"), ("dec r14", "EE"), ("inc r0", "D0"),
    ("swap", "4D"), ("sex", "95"), ("lob", "9E"), ("hib", "C0"),
    ("merge", "70"),
    # --- multiply --------------------------------------------------------------
    ("fmult", "9F"), ("lmult", "3D 9F"), ("mult r3", "83"),
    ("mult #3", "3E 83"), ("umult r3", "3D 83"), ("umult #3", "3F 83"),
    # --- jumps -----------------------------------------------------------------
    ("jmp r8", "98"), ("jmp r13", "9D"),
    ("ljmp r9", "3D 99"),                # PBR = R9, PC = Sreg (book erratum)
    ("loop", "3C"),
    ("link #1", "91"), ("link #4", "94"),
]


@pytest.mark.parametrize("src,expected", TABLE, ids=[t[0] for t in TABLE])
def test_opcode_encoding_matches_fullsnes(src, expected):
    assert enc(src) == expected


BRANCHES = [("bra", 0x05), ("bge", 0x06), ("blt", 0x07), ("bne", 0x08),
            ("beq", 0x09), ("bpl", 0x0A), ("bmi", 0x0B), ("bcc", 0x0C),
            ("bcs", 0x0D), ("bvc", 0x0E), ("bvs", 0x0F)]


@pytest.mark.parametrize("name,op", BRANCHES, ids=[b[0] for b in BRANCHES])
def test_branch_opcode_and_displacement(name, op):
    # Displacement is from the byte AFTER the 2-byte branch: R15 has
    # already advanced past the operand (fullsnes: R15 = R15 + signed(nn)).
    back = assemble_text(f"t: {name} t\n nop", org=0x8000).image
    assert back[:2] == bytes([op, 0xFE])           # -2: onto itself
    fwd = assemble_text(f"{name} t\n nop\n nop\nt: nop", org=0x8000).image
    assert fwd[:2] == bytes([op, 0x02])


def test_bge_blt_follow_silicon_not_the_book():
    """fullsnes 'Mistakes in book2.pdf': BGE/BLT are exchanged in the book.
    BGE (S xor V = 0) is $06 and BLT is $07, as the Mesen core decodes."""
    assert enc("t: bge t") == "06 FE"
    assert enc("t: blt t") == "07 FE"


def test_moves_operand_order_follows_silicon():
    """MOVES Rd,Rs = WITH Rd ; FROM Rs (2d Bs) — the book swaps them."""
    assert enc("moves r3, r9") == "23 B9"


def test_ljmp_bank_is_the_opcode_register():
    """LJMP Rn: PBR = Rn, R15 = Sreg — the book swaps bank/offset. The
    two-operand convenience form names the bank first, then the offset."""
    assert enc("ljmp r8, r4") == "B4 3D 98"


# --- convenience forms: the prefixes the assembler generates --------------

@pytest.mark.parametrize("src,expected", [
    ("add r3, r5", "23 55"),             # WITH r3 ; ADD r5
    ("add r3, r1, r5", "B1 13 55"),      # FROM r1 ; TO r3 ; ADD r5
    ("add r0, r1, r5", "B1 55"),         # Dreg r0 needs no TO
    ("add r3, r0, r5", "13 55"),         # Sreg r0 needs no FROM
    ("sub r2, #1", "22 3E 61"),
    ("cmp r4, r5", "B4 3F 65"),
    ("lsr r2", "22 03"), ("lsr r2, r6", "B6 12 03"),
    ("lmult r5, r3", "B3 15 3D 9F"),
    ("getb r3", "13 EF"), ("color r9", "B9 4E"), ("merge r1", "11 70"),
    ("ldw r4, (r3)", "14 43"), ("ldb r4, (r3)", "14 3D 43"),
    ("stw (r3), r4", "B4 33"), ("stb (r3), r4", "B4 3D 33"),
    ("movew r4, (r3)", "14 43"), ("moveb (r3), r4", "B4 3D 33"),
    ("move r1, #-2", "A1 FE"), ("move r1, #300", "F1 2C 01"),
    ("move r1, ($40)", "3D A1 20"), ("move r1, ($41)", "3D F1 41 00"),
    ("move ($40), r1", "3E A1 20"), ("move ($1000), r1", "3E F1 00 10"),
    ("lea r2, $4000", "F2 00 40"),
    ("ret", "9B 01"),
])
def test_convenience_forms(src, expected):
    assert enc(src) == expected


def test_call_is_link_iwt_nop():
    res = assemble_text("call sub\n stop\nsub: ret", org=0x8000)
    # LINK #4 ; IWT R15,#sub ; NOP — R11 = (addr after LINK) + 4 = the STOP
    assert res.image[:5] == bytes([0x94, 0xFF, 0x06, 0x80, 0x01])
    assert res.image[5] == 0x00


def test_move_imm_with_forward_label_uses_iwt():
    # forward reference: size decided in pass 1 as the long form
    assert enc("move r1, #t\nt: nop") == "F1 03 80 01"


# --- range errors -----------------------------------------------------------

@pytest.mark.parametrize("src", [
    "ldw (r12)", "stb (r12)",            # n = 0..11
    "and r0", "or r0", "bic #0",         # n = 1..15 (70 = MERGE, C0 = HIB)
    "inc r15", "dec r15",                # n = 0..14 (DF/EF)
    "jmp r7", "jmp r14", "ljmp r14",     # n = 8..13
    "link #0", "link #5",
    "ibt r1, #128", "ibt r1, #-129", "iwt r1, #65536",
    "add #16", "lms r1, ($201)", "lms r1, ($200)", "sms ($3), r1",
    "frob r1", "add r16",
])
def test_rejects_out_of_range(src):
    with pytest.raises(AsmError):
        assemble_text(src, org=0x8000)


def test_branch_out_of_range_rejected():
    src = "t: nop\n.res 200\n bra t"
    with pytest.raises(AsmError, match="out of range"):
        assemble_text(src, org=0x8000)


# --- delay slot lint ------------------------------------------------------

def test_multibyte_in_delay_slot_warns_and_strict_refuses():
    src = "t: bra t\n iwt r1, #5\n"
    res = assemble_text(src, org=0x8000)
    assert any("delay slot" in w for w in res.warnings)
    with pytest.raises(AsmError, match="delay slot"):
        assemble_text(src, org=0x8000, strict=True)
    # a one-byte instruction is the normal idiom: no warning
    assert not assemble_text("t: bra t\n nop", org=0x8000).warnings
    # a write to R15 is a jump too
    assert assemble_text("iwt r15, #$8000\n ibt r1, #1", org=0x8000).warnings


# --- directives, expressions, labels ---------------------------------------

def test_directives_and_expressions():
    src = """
    K = 3
    .org $9000
    a: .byte 1, -1, <$1234, >$1234, "hi"
    @x: .word a, @x + 2, K * (2 + 1) << 1
    .align 4, $EE
    b: .res 3, $AA
    .assert b - a = 12, "layout"
    .export a, b
    """
    res = assemble_text(src)
    assert res.org == 0x9000
    assert res.image.hex(" ").upper() == (
        "01 FF 34 12 68 69 00 90 08 90 12 00 AA AA AA")
    assert res.symbols["b"] == 0x900C and res.exports == ["a", "b"]


def test_local_labels_scope_to_the_last_global():
    src = "f: @l: bra @l\n nop\ng: @l: bra @l\n nop"
    assert assemble_text(src, org=0).image.hex(" ").upper() == \
        "05 FE 01 05 FE 01"


def test_assert_and_undefined_symbols_fail():
    with pytest.raises(AsmError, match="layout"):
        assemble_text('.org 0\n.assert 1 = 2, "layout"')
    with pytest.raises(AsmError, match="undefined"):
        assemble_text(".org 0\n iwt r1, #nowhere")
    with pytest.raises(AsmError, match="origin"):
        assemble_text("nop")


def test_cli_writes_image_and_ca65_include(tmp_path):
    from tools.gsu.asm import main
    src = tmp_path / "t.gsu"
    src.write_text("go: iwt r1, #go\n stop\n nop\n.export go\n")
    out, inc, s = tmp_path / "t.bin", tmp_path / "t.inc", tmp_path / "t.s"
    assert main([str(src), "-o", str(out), "--inc", str(inc), "--ca65",
                 str(s), "--org", "$0400"]) == 0
    assert out.read_bytes() == bytes([0xF1, 0x00, 0x04, 0x00, 0x01])
    text = inc.read_text()
    assert "GSU_ORG = $0400" in text and "GSU_GO = $0400" in text
    assert "GSU_SIZE = 5" in text
    assert ".byte $F1, $00, $04, $00, $01" in s.read_text()


def test_include_and_map_sym_key(tmp_path):
    """`.include` pulls generated tables in; --org-symbol reads the
    allocator's symbol_map.json, whose placements key the name as "sym"."""
    import json
    from tools.gsu import asm
    inc = tmp_path / "gen"
    inc.mkdir()
    (inc / "tab.gsu").write_text("tab: .word 1, 2\n")
    src = tmp_path / "m.gsu"
    src.write_text('start: nop\n.include "tab.gsu"\nend:\n')
    m = tmp_path / "symbol_map.json"
    m.write_text(json.dumps({"globals": [{"sym": "ES_G_X", "class": "gsu_ram",
                                          "start": 0x400, "size": 16}]}))
    out = tmp_path / "o.bin"
    incf = tmp_path / "o.inc"
    assert asm.main([str(src), "-o", str(out), "--inc", str(incf), "-I",
                     str(inc), "--org-symbol", "ES_G_X", "--map", str(m)]) == 0
    assert out.read_bytes() == bytes([0x01, 1, 0, 2, 0])
    assert "GSU_ORG = $0400" in incf.read_text()
