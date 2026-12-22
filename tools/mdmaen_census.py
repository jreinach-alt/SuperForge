#!/usr/bin/env python3
"""List every MDMAEN ($420B) write in built ROMs, and the channels it fires.

The allocator and no_literals refuse a GP-DMA on a channel the hardware errata
refuse (allocator/substrate.toml `channels.gp_dma_errata`, docs/01), but they
see declarations and masks written as immediates. This reads the ROM itself:
any project's, with or without its source.

    python3 tools/mdmaen_census.py build/*.sfc

It finds the store by its bytes and the mask by an `lda/ldx/ldy #imm` directly
before it. Everything else (a mask from memory, or computed) is printed as
UNRESOLVED with the bytes before it: read those by hand. A match in data is
possible, so an UNRESOLVED line is a question, not a finding. Self-modified or
RAM-resident code assembled at run time is not seen.

Exit 1 when a resolved mask fires a refused channel, unless --list.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "allocator"))
from schemas import load_substrate  # noqa: E402

SUBSTRATE = Path(__file__).resolve().parents[1] / "allocator/substrate.toml"
# opcode -> (mnemonic, the immediate-load opcode that feeds it)
ABS = {0x8D: ("sta", 0xA9), 0x8E: ("stx", 0xA2), 0x8C: ("sty", 0xA0),
       0x0C: ("tsb", 0xA9)}
LONG = {0x8F: ("sta f:", 0xA9)}


def sites(rom: bytes):
    """(offset, mnemonic, mask or None) for each store to $420B."""
    at = rom.find(b"\x0b\x42")
    while at > 0:
        op = rom[at - 1]
        # the long form reaches the register in banks $00-$3F and $80-$BF
        hit = ABS.get(op) or (LONG.get(op) if at + 2 < len(rom)
                              and rom[at + 2] & 0x7F < 0x40 else None)
        if hit:
            i = at - 1
            mask = None
            if i >= 2 and rom[i - 2] == hit[1]:
                mask = rom[i - 1]                       # 8-bit immediate
            elif i >= 3 and rom[i - 3] == hit[1] and rom[i - 1] == 0:
                mask = rom[i - 2]                       # 16-bit immediate
            yield i, hit[0], mask
        at = rom.find(b"\x0b\x42", at + 1)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--list", action="store_true",
                    help="report only: exit 0 whatever is found")
    ap.add_argument("roms", nargs="+", type=Path)
    a = ap.parse_args(argv)
    refused = load_substrate(SUBSTRATE).gp_dma_refused
    bad = 0
    for p in a.roms:
        rom = p.read_bytes()
        by_ch: dict[int, int] = {}
        notes = []
        for off, mn, mask in sites(rom):
            if mask is None:
                notes.append(f"  UNRESOLVED {mn} at ${off:06X}, after "
                             f"{rom[max(0, off - 8):off].hex(' ')}")
                continue
            chs = [c for c in range(8) if mask >> c & 1]
            for c in chs:
                by_ch[c] = by_ch.get(c, 0) + 1
            if hit := [c for c in chs if c in refused]:
                bad += 1
                notes.append(f"  REFUSED CHANNEL {mn} at ${off:06X}: mask "
                             f"${mask:02X} fires ch{hit}")
        print(f"{p.name}: " + (", ".join(
            f"ch{c} x{n}" for c, n in sorted(by_ch.items())) or "no mask"))
        print("\n".join(notes), end="\n" if notes else "")
    print(f"mdmaen_census: {len(a.roms)} ROM(s), {bad} store(s) firing a "
          f"refused channel {sorted(refused)}")
    return 1 if bad and not a.list else 0


if __name__ == "__main__":
    sys.exit(main())
