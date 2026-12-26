#!/usr/bin/env python3
"""fix_checksum.py — compute and patch a linked SNES ROM's header checksum.

    fix_checksum.py ROM...            patch in place (build step)
    fix_checksum.py --check ROM...    verify only, non-zero exit on mismatch

ca65 cannot do this: the checksum covers the whole linked image, including
its own header bytes, so it only exists after ld65 has run. header.inc
therefore ships the canonical UNFILLED pair — complement $FFFF, checksum
$0000 — and this runs over the output.

Why bother, given Mesen/bsnes/snes9x all ignore it: flashcart menus and ROM
verification tools do not. An unfilled checksum reads as a corrupt dump, and
some hardware loaders refuse to boot on it. It is also the difference
between "the emulator accepts this" and "this is a well-formed SFC".

The algorithm (fullsnes, "SNES Cartridge Header"):
  * the complement/checksum pair is defined to sum to $FFFF, so it is
    neutralised to $FFFF/$0000 before summing — which is what makes this
    IDEMPOTENT: re-running on an already-patched ROM recomputes the same
    value rather than folding the old one in;
  * sum every byte of the image, mod $10000.
A non-power-of-two image is refused unless it is ExHiROM (header at
$40FFC0), which is summed as the cartridge mirrors it — see _sum_mirrored.

IT ALSO REFUSES A LYING ROM-SIZE BYTE. $FFD7 declares 2^N KB and it was
FALSE on 20 of 37 rails (docs/94 §1); the byte now comes from the linker
config, and _check_rom_size is what keeps the config and the image from
drifting apart again. This is the only build step that reads the finished
image, so it is the only place that can compare the declaration to the truth
— and a tool that patched a checksum over a lying header would be certifying
the lie.

That refusal is what makes the byte usable as an AUTHORITY rather than just a
field, so `declared_size` below is public: `tools/bare_check.sh` asks each
built image how long it says it is instead of carrying a hand-maintained list
of expected sizes. One decoding, two readers.
"""
import sys
from pathlib import Path

# header offsets within a LoROM image. An ExHiROM image (the 6 MB map,
# allocator/rom_maps.py) carries its header at $40FFC0 — the upper half of
# the first slow bank, which the CPU reads at $00:FFC0 (fullsnes, "SNES
# Cartridge ROM Header" / "ExHiROM Files") — and a byte-identical copy at
# $FFC0 (its ROM0 mirror holds the code bank, header included). Every other
# layout must fail loudly rather than patch garbage.
HDR = 0x7FC0
OFF_TITLE = HDR + 0x00
OFF_MAPMODE = HDR + 0x15
OFF_ROMSIZE = HDR + 0x17
OFF_COMPLEMENT = HDR + 0x1C
OFF_CHECKSUM = HDR + 0x1E

EXHIROM_HDR = 0x40FFC0
EXHIROM_COPY = 0x00FFC0
_T, _MAP, _SIZE, _COMP, _SUM = 0x00, 0x15, 0x17, 0x1C, 0x1E


def is_exhirom(image: bytes) -> bool:
    """An image longer than 4 MB whose $40FFD5 says ExHiROM (map mode 5)."""
    return (len(image) >= EXHIROM_HDR + 0x40
            and (image[EXHIROM_HDR + _MAP] & 0xEF) == 0x25)


def _is_sffx(image: bytes) -> bool:
    return image[HDR - 1] == 0x53 and image[HDR + 0x16] in (0xF4, 0xF5)


def header_offsets(image: bytes) -> list[int]:
    """Where this image's header is, first the one the hardware reads."""
    return [EXHIROM_HDR, EXHIROM_COPY] if is_exhirom(image) else [HDR]


def _sum_mirrored(data: bytes) -> int:
    """Byte sum mod $10000, over the image as the cartridge mirrors it.

    A power-of-two image is summed as it is. A non-power-of-two one is the
    ExHiROM case and only that (the caller refuses it elsewhere): fullsnes,
    "ROM Size / Checksum Notes" — the "bigger half" (the largest power of two
    that fits) once, then the "smaller half" repeated until the sum covers
    the declared, rounded-up size: 6 MB = 4 MB + 2 x the last 2 MB; 5 MB =
    4 MB + 4 x the last 1 MB. Its own
    test (tests/test_rom_header.py) checks it against a sum written out by
    hand. A tail that does not divide the head is refused: no shipped
    cartridge has one, so there is no rule to implement for it."""
    n = len(data)
    if not n & (n - 1):
        return sum(data) & 0xFFFF
    head = 1 << (n.bit_length() - 1)       # (a SuperForge FX image above 8 MB,
    tail = n - head                         # docs/notes/sffx.md, is 8 MB + 4 MB twice)
    if head % tail:
        raise SystemExit(
            f"fix_checksum: {n} B = {head} + {tail} B, and the tail does not "
            f"divide the head; no cartridge mirrors that, so there is no "
            f"checksum rule for it.")
    return (sum(data[:head]) + sum(data[head:]) * (head // tail)) & 0xFFFF


def compute(image: bytes) -> int:
    """The checksum this image should carry."""
    buf = bytearray(image)
    for h in header_offsets(image):
        buf[h + _COMP:h + _COMP + 2] = b"\xFF\xFF"
        buf[h + _SUM:h + _SUM + 2] = b"\x00\x00"
    return _sum_mirrored(bytes(buf))


def stored(image: bytes) -> tuple[int, int]:
    """The (complement, checksum) pair currently in the header."""
    h = header_offsets(image)[0]
    return (int.from_bytes(image[h + _COMP:h + _COMP + 2], "little"),
            int.from_bytes(image[h + _SUM:h + _SUM + 2], "little"))


def _validate_layout(image: bytes, path: Path) -> None:
    """Refuse to patch anything that is not the LoROM (or ExHiROM) image we
    think it is.

    SCOPE, stated honestly: this is a heuristic, not a format
    check. A constructed binary with printable text at $7FC0 and bit 0 clear
    at $7FD5 WILL be patched. That is acceptable because this runs as a build
    step over its own ld65 output and nothing else — it is a guard against
    being pointed at the wrong file, not a validator for arbitrary input. Do
    not rely on it to reject hostile or unknown binaries."""
    if is_exhirom(image):
        a, b = EXHIROM_HDR, EXHIROM_COPY
        if image[a:a + _COMP] != image[b:b + _COMP] or \
                image[a + 0x20:a + 0x40] != image[b + 0x20:b + 0x40]:
            raise SystemExit(
                f"{path}: ExHiROM header at ${a:06X} and its copy at ${b:06X} "
                f"differ — the ROM0 mirror was not made (tools/exhirom_post.py "
                f"runs before this tool)")
        h = a
    else:
        h = HDR
        if len(image) < HDR + 0x30:
            raise SystemExit(f"{path}: too small to hold a LoROM header "
                             f"({len(image)} B)")
    title = image[h + _T:h + _T + 21]
    if not all(0x20 <= b < 0x7F for b in title):
        raise SystemExit(
            f"{path}: no printable 21-char title at ${h:04X} — not the "
            f"LoROM layout this tool patches (HiROM? headered .smc?)")
    mapmode = image[h + _MAP]
    # Low nibble: 0 = LoROM, 1 = HiROM, 3 = the SA-1 board (LoROM-layout
    # header at $7FC0, docs/notes/sa1.md), 5 = ExHiROM. Bit 0 alone would call the
    # SA-1's $23 a HiROM.
    if h == HDR and (mapmode & 0x0F) in (0x1, 0x5):
        raise SystemExit(f"{path}: map mode ${mapmode:02X} is HiROM; this "
                         f"tool patches LoROM and ExHiROM images only")
    if h == HDR and len(image) & (len(image) - 1) and not (len(image) == 12 << 20 and _is_sffx(image)):
        raise SystemExit(
            f"fix_checksum: {len(image)} B is not a power of two. A LoROM image "
            f"is mirrored the plain way only when it is; only the ExHiROM layout "
            f"(header at $40FFC0) may be another size.")
    _check_rom_size(image, path)


def declared_size(image: bytes) -> int | None:
    """The image length $FFD7 declares, in bytes — 2^N KB, or None if N is
    out of range.

    THE ONE DECODING OF THAT BYTE IN THIS TREE, and it is public because it
    has two readers. `_check_rom_size` below compares it to the truth on
    every linked image on every build; `tools/bare_check.sh`'s census uses it
    as the PER-IMAGE expected size, in place of the hand-maintained list of
    `rom:size` pairs the landing gate carried until 2026-08-23. Both read the
    format from here, so neither can drift into an opinion of its own about
    where the byte lives or what it means.
    """
    n = image[header_offsets(image)[0] + _SIZE]
    return 1024 << n if n < 32 else None


def size_matches(image: bytes) -> bool:
    """Is $FFD7 a TRUE declaration of this image? Equal for a power-of-two
    image; for a non-power-of-two (ExHiROM) one, the power of two it rounds
    up to (fullsnes: "the ROM Size entry is rounded-up")."""
    declared, n = declared_size(image), len(image)
    if declared is None or n == 0:
        return False
    if not n & (n - 1):
        return declared == n
    return declared == 1 << n.bit_length()


def _check_rom_size(image: bytes, path: Path) -> None:
    """$FFD7 declares 2^N KB. Refuse an image whose declaration is not true.

    THIS IS THE GATE ON docs/94 R0's fourth clause, and it exists because the
    declaration was FALSE on 20 of 37 rails: vendor/rom/header.inc carried a
    hardcoded 32 KB default that every rail not overriding it inherited while
    linking 524,288 B. The byte is now imported from the linker config
    (SF_LD_ROM_SIZE), and this is what stops the config and the image drifting
    apart again — the check runs on every linked image on every build, because
    every rail's recipe already runs this tool.

    Deliberately a HARD REFUSAL rather than a warning, and deliberately here
    rather than in a separate gate: this is the one build step that already
    reads the finished image, so it is the only place that can see both the
    declaration and the truth. A tool that patched a checksum over a lying
    header would be certifying the lie."""
    off = header_offsets(image)[0] + _SIZE
    n = image[off]
    declared = declared_size(image)
    if len(image) == 12 << 20 and n == 14 and _is_sffx(image):
        return          # a SuperForge FX image above 8 MB: 12 MB is its largest
                        # size, and the byte can only name the 16 above it
    if not size_matches(image):
        shown = f"{declared} B" if declared is not None else f"2^{n} KB"
        raise SystemExit(
            f"{path}: header ${off:04X} declares ROM size ${n:02X} "
            f"= {shown}, but the image is {len(image)} B. The declaration "
            f"lies. The byte comes from the linker config's SF_LD_ROM_SIZE "
            f"export (vendor/rom/*.cfg) — fix it there, or define "
            f"SF_HDR_ROM_SIZE before including header.inc.")


def process(path: Path, check_only: bool) -> bool:
    image = path.read_bytes()
    _validate_layout(image, path)
    want = compute(image)
    want_c = want ^ 0xFFFF
    have_c, have = stored(image)
    h0 = header_offsets(image)[0]
    title = image[h0 + _T:h0 + _T + 21].decode("ascii").rstrip()
    copies_ok = all(image[h + _COMP:h + _COMP + 4] == image[h0 + _COMP:h0 + _COMP + 4]
                    for h in header_offsets(image))

    if (have, have_c) == (want, want_c) and copies_ok:
        print(f"  {path.name}: checksum ${want:04X} OK ({title})")
        return True
    if check_only:
        print(f"  {path.name}: checksum ${have:04X}/${have_c:04X} but the "
              f"image sums to ${want:04X}/${want_c:04X} ({title})",
              file=sys.stderr)
        return False

    buf = bytearray(image)
    for h in header_offsets(image):
        buf[h + _COMP:h + _COMP + 2] = want_c.to_bytes(2, "little")
        buf[h + _SUM:h + _SUM + 2] = want.to_bytes(2, "little")
    path.write_bytes(bytes(buf))
    print(f"  {path.name}: checksum ${want:04X} written ({title})")
    return True


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    check_only = "--check" in argv
    roms = [Path(a) for a in argv if a != "--check"]
    if not roms:
        print(__doc__, file=sys.stderr)
        return 2
    ok = True
    for rom in roms:
        ok &= process(rom, check_only)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
