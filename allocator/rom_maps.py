#!/usr/bin/env python3
"""rom_maps.py — where an allocator ROM window lives on the cartridge.

The allocator packs ROM claims into 32 KB WINDOWS and names each by its index.
A ROM MAP says, for every window index, the CPU bank and address the program
reads it at and the file offset it occupies in the image. Two maps exist:

  lorom        (the default; every rail in this tree) — window n is bank n,
               $8000-$FFFF, file offset n * $8000. Unbounded: the linker config
               owns the cartridge size. Byte-for-byte what the allocator did
               before this module existed.

  exhirom_6m   SUPERFORGE GT's — a 6 MB ExHiROM image (map mode $35). 192 windows in
               LANES. Inside one lane, consecutive windows sit in consecutive
               banks at the same address, which is the one promise a
               bank-tiled blob's readers depend on (chunk i at bank T0 + i, one
               window base for all chunks); a tiled run never crosses a lane.

                 lane  windows   CPU                     file
                 ROM0  0         $80:8000-$FFFF          $8000
                 U1    1..31     $w:8000-$FFFF           $400000 + w * $10000 + $8000
                 L1    32..63    $40+(w-32):0000-$7FFF   $400000 + (w-32) * $10000
                 U0    64..126   $80+(w-63):8000-$FFFF   (2(w-63)+1) * $8000
                 L0    127..190  $C0+(w-127):0000-$7FFF  2(w-127) * $8000
                 MIR   191       $00:8000-$FFFF          $408000

               THE SLOW LANES COME FIRST, so the allocator's first fit puts
               every claim it can in slow ROM, as every claim was on the 4 MB
               LoROM image (banks $01-$7D, 8 clocks a byte): a CPU loop over
               ROM data then costs what it did, so a frame's work ends where
               it did, and the audio CPU — whose handshakes the race's start
               waits on — sees the CPU's writes when it did. Only the claims
               no slow lane can hold go to the fast first 4 MB: the two
               bank-tiled blobs longer than a slow lane (the worlds, 48
               windows; the car frames, 44 — read by GP-DMA, 8 clocks a byte
               from any bank).

               Windows 1..31 are where they were on the 4 MB LoROM image:
               bank w, $8000, slow — ExHiROM's banks $01-$1F, $8000-$FFFF,
               are the upper halves of the extra 2 MB's banks $41-$5F. So the
               audio export keeps its LoROM form and its two windows, 1 and 2
               ($01:8000, $02:8000), and TAD's loader reads it at the same
               addresses and the same speed as before. The upper-half lanes
               are addressed in the banks whose $0000-$7FFF is the system area
               ($00-$3F, $80-$BF), so a window there reads exactly like a
               LoROM data bank (work RAM and I/O under DB, ROM at $8000+). The
               lower-half lanes only exist in $C0-$FF / $40-$7D, banks that
               are ROM from $0000. U0/L0 are the first 4 MB (FastROM banks),
               U1/L1 the extra 2 MB (slow banks).

               Linker-owned windows: 0 = ROM0 ($80:8000, CODE + RODATA +
               HEADER + VECTORS, file $8000); 125 = FARCODE ($FE:8000, file
               $3E8000, the $BE:8000 of lane U0); 191 = the ROM0 MIRROR (file
               $408000, which the CPU reads at $00:8000-$FFFF: the vectors,
               the header the emulator and the FXPak detect at $40FFC0, and
               every DB = 0 read of a ROM0 label — tools/exhirom_post.py
               copies ROM0 there after the link). The audio export's
               segments AUDIO_DATA0 / AUDIO_DATA1 are windows 1 and 2, which
               the tad claims pin.

`python3 allocator/rom_maps.py cfg exhirom_6m` prints the ld65 config; the
committed vendor/rom/exhirom_6m.cfg is that output (tests/test_exhirom.py
holds the two equal), so a change to the map is made here and regenerated.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field

WINDOW = 0x8000
# the lanes in FastROM banks ($80-$FF): a `fast = true` rom claim is packed
# into one of these when a run is free there (allocate.place_rom)
FAST_LANES = ("U0", "L0")


@dataclass(frozen=True)
class RomWindow:
    index: int
    bank: int           # the CPU bank claims in this window are addressed at
    addr: int           # the CPU address of the window's first byte
    file: int           # the image offset of the window's first byte
    lane: str


@dataclass(frozen=True)
class RomMap:
    name: str
    count: int | None                  # None = unbounded (lorom)
    reserved: dict = field(default_factory=dict)     # window -> linker owner
    sram_bank: int = 0x70
    sram_addr: int = 0x0000
    sram_bytes: int | None = None      # None = the substrate's cap
    image_bytes: int | None = None
    map_mode: int = 0x30
    rom_size_byte: int | None = None
    header_file: int = 0x7FC0

    @property
    def finite(self) -> bool:
        return self.count is not None

    def window(self, w: int) -> RomWindow:
        if w < 0 or (self.count is not None and w >= self.count):
            raise IndexError(f"{self.name}: no ROM window {w}")
        if self.name == "lorom":
            return RomWindow(w, w, 0x8000, w * WINDOW, "lorom")
        return _exhirom_window(w)

    def lane(self, w: int) -> str:
        return self.window(w).lane

    def windows(self):
        return [self.window(w) for w in range(self.count)]


def _exhirom_window(w: int) -> RomWindow:
    if w == 0:
        return RomWindow(w, 0x80, 0x8000, WINDOW, "ROM0")
    if w < 32:
        return RomWindow(w, w, 0x8000, 0x400000 + w * 0x10000 + WINDOW, "U1")
    if w < 64:
        j = w - 32
        return RomWindow(w, 0x40 + j, 0x0000, 0x400000 + j * 0x10000, "L1")
    if w < 127:
        j = w - 63
        return RomWindow(w, 0x80 + j, 0x8000, (2 * j + 1) * WINDOW, "U0")
    if w < 191:
        j = w - 127
        return RomWindow(w, 0xC0 + j, 0x0000, 2 * j * WINDOW, "L0")
    if w == 191:
        return RomWindow(w, 0x00, 0x8000, 0x400000 + WINDOW, "MIR")
    raise IndexError(w)


LOROM = RomMap("lorom", None)

# the ExHiROM image's fixed facts, beside the map that implies them
EXHIROM_ROM0 = 0          # window of the code bank
EXHIROM_FAR = 125         # window of FARCODE ($FE:8000 = lane U0's $BE:8000)
EXHIROM_MIRROR = 191      # window the ROM0 copy fills ($00:8000)
EXHIROM_AUDIO = (1, 2)    # AUDIO_DATA0, AUDIO_DATA1: $01:8000, $02:8000
EXHIROM_6M = RomMap(
    "exhirom_6m", 192,
    reserved={EXHIROM_ROM0: "ROM0 (CODE, RODATA, HEADER, VECTORS)",
              EXHIROM_FAR: "FARCODE",
              EXHIROM_MIRROR: "the ROM0 mirror (bank $00)"},
    # SRAM: $A0-$BF:6000-$7FFF is where both the FXPak (A21 = 1, A22 = 0,
    # $6000-$7FFF) and Mesen2 (ExHiROM: $80-$BF:6000-$7FFF) decode it; an
    # 8 KB window per bank
    sram_bank=0xA0, sram_addr=0x6000, sram_bytes=0x2000,
    image_bytes=6 * 1024 * 1024, map_mode=0x35, rom_size_byte=0x0D,
    header_file=0x40FFC0)

MAPS = {m.name: m for m in (LOROM, EXHIROM_6M)}


def get(name: str | None) -> RomMap:
    if name is None:
        return LOROM
    try:
        return MAPS[name]
    except KeyError:
        raise ValueError(f"unknown rom_map {name!r} (maps: {sorted(MAPS)})") from None


# ---------------------------------------------------------------------------
# the ld65 config, generated
# ---------------------------------------------------------------------------
def exhirom_cfg(m: RomMap = EXHIROM_6M) -> str:
    a0, a1 = EXHIROM_AUDIO
    assert (m.window(a0).bank + 1, m.window(a0).addr) == (m.window(a1).bank, m.window(a1).addr) \
        == (m.window(a1).bank, 0x8000), "the audio windows are not adjacent LoROM banks"
    head = f"""\
# superforge — a 6 MB ExHiROM image (map mode $35, FastROM).
#
# GENERATED by `python3 allocator/rom_maps.py cfg {m.name}` — do not edit;
# change allocator/rom_maps.py and regenerate (tests/test_exhirom.py holds
# this file equal to the generator's output). docs/106_big_cartridge.md
# has the map. The MEMORY areas are listed in FILE order, which is the order
# ld65 writes them: the first 4 MB interleave the lower and upper halves of
# banks $C0-$FF, the last 2 MB those of banks $40-$5F (whose upper halves are
# read at $00-$1F, $8000-$FFFF: windows 1..31 sit at bank w as on LoROM).
#
# Window w (the allocator's index) holds segment BANK<w>. ROM0 is the code
# bank at $80:8000 (file $8000); FARCODE the second code bank at $FE:8000
# (file $3E8000); ROMMIRROR (file $408000, CPU $00:8000) is filled after the
# link with a copy of ROM0's 32 KB by tools/exhirom_post.py, so the
# vectors, the header at $40FFC0 and every DB = 0 read of a ROM0 label see
# ROM0, as they did through LoROM's $00/$80 mirror. AUDIO_DATA0 -> ROM{a0} and
# AUDIO_DATA1 -> ROM{a1} ($01:8000, $02:8000: the LoROM export, as on the 4 MB
# image), listed ahead of BANK{a0}/BANK{a1}.
MEMORY {{
    ZP:     start = $00,      size = $0100, type = rw, define = yes;
    RAM:    start = $0100,    size = $1F00, type = rw, define = yes;
    TADZP:  start = $F0,      size = $0002, type = rw, define = yes;
    TADBSS: start = $1F00,    size = $0010, type = rw, define = yes;
"""
    areas, segs = [], []
    for w in sorted(m.windows(), key=lambda x: x.file):
        i = w.index
        cpu = (w.bank << 16) | w.addr
        if i == EXHIROM_ROM0:
            areas += [f"    ROM0:      start = ${cpu:06X},  size = $7FC0, type = ro, file = %O, fill = yes, fillval = $00;",
                      "    ROMH:      start = $00FFC0,  size = $0020, type = ro, file = %O, fill = yes;",
                      "    ROMV:      start = $00FFE0,  size = $0020, type = ro, file = %O, fill = yes;"]
        elif i == EXHIROM_FAR:
            areas.append(f"    ROMFAR:    start = $FE8000,  size = $8000, type = ro, file = %O, fill = yes, fillval = $00;")
        elif i == EXHIROM_MIRROR:
            areas.append(f"    ROMMIRROR: start = ${(0x40 << 16) | 0x8000:06X},  size = $8000, type = ro, file = %O, fill = yes, fillval = $00;")
        else:
            areas.append(f"    {f'ROM{i}:':11}start = ${cpu:06X},  size = $8000, type = ro, file = %O, fill = yes, fillval = $00;")
            segs.append(f"    {f'BANK{i}:':11} load = {f'ROM{i},':7} type = ro,  optional = yes;")
    segs.sort(key=lambda s: int(s.split("BANK")[1].split(":")[0]))
    far_cpu = m.window(EXHIROM_FAR)
    assert far_cpu.file == ((0xFE - 0xC0) << 16) + 0x8000
    body = "\n".join(areas)
    seg_head = """\
}
SEGMENTS {
    ZEROPAGE:   load = TADZP,  type = zp,  optional = yes;
    BSS:        load = TADBSS, type = bss, optional = yes;
    CODE:       load = ROM0,   type = ro,  define = yes;
    RODATA:     load = ROM0,   type = ro;
    HEADER:     load = ROMH,   type = ro;
    VECTORS:    load = ROMV,   type = ro;
    AUDIO_DATA0: load = ROM1,  type = ro,  optional = yes;
    AUDIO_DATA1: load = ROM2,  type = ro,  optional = yes;
    FARCODE:    load = ROMFAR, type = ro,  optional = yes;
"""
    tail = f"""\
}}

# The image's declarations, DECIDED here (docs/94 R0): vendor/rom/header.inc
# imports the size byte, your main.asm the map mode, and
# tools/fix_checksum.py refuses an image whose header does not match its
# length and layout. $FFD7 = $0D: 2^13 KB, the power of two the 6 MB image
# rounds up to (fullsnes: the size byte is rounded up).
SYMBOLS {{
    SF_LD_ROM_SIZE: type = export, value = ${m.rom_size_byte:02X};   # 6 MB, declared as 8 MB
    SF_LD_MAP_MODE: type = export, value = ${m.map_mode:02X};   # ExHiROM + FastROM
}}
"""
    return head + body + "\n" + seg_head + "\n".join(segs) + "\n" + tail


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) == 2 and argv[0] == "cfg" and argv[1] == "exhirom_6m":
        sys.stdout.write(exhirom_cfg())
        return 0
    if len(argv) == 2 and argv[0] == "table":
        m = get(argv[1])
        for w in m.windows():
            own = m.reserved.get(w.index, "")
            print(f"window {w.index:3d}  {w.lane}  ${w.bank:02X}:{w.addr:04X}  file ${w.file:06X}  {own}")
        return 0
    print("usage: rom_maps.py cfg exhirom_6m | rom_maps.py table exhirom_6m", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
