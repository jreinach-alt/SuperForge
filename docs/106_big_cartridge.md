# A 6 MB cartridge

LoROM, which every game here uses, stops at 4 MB. SUPERFORGE GT needed more and is a 6 MB
**ExHiROM** cartridge, the size the biggest retail carts had. Its map is here for your game.
It is off: a game that does not ask gets the ROM it always got, byte for byte.

## Asking for it

1. In `game.toml`, at the top: `rom_map = "exhirom_6m"`.
2. In `main.asm`, before `header.inc`:

   ```
   .import SF_LD_MAP_MODE
   SF_HDR_MAP_MODE = SF_LD_MAP_MODE
   .include "header.inc"
   ```

3. In the Makefile, link with `vendor/rom/exhirom_6m.cfg`, and after the link run **both**, in this order:

   ```
   python3 tools/exhirom_post.py ROM      # bank $00 becomes a copy of the code bank
   python3 tools/fix_checksum.py ROM
   ```

## What changes for your code

- **Code is linked at `$80:8000`**, in FastROM. The vectors still enter through bank `$00`, which the first
  tool fills with the same 32 KB, so RESET and the NMI should jump long into bank `$80` first thing.
- **A ROM claim's segment is `BANK<ES_R_name_WIN>`.** `_BANK` and `_ADDR` stay what they were, where the CPU
  reads it, but the address is `$0000` or `$8000` depending on the window, so use the symbol and never assume.
- **Windows come in lanes** (`python3 allocator/rom_maps.py table exhirom_6m` lists all 192). A `bank_tiled`
  blob stays inside one lane, so chunk *i* is at bank T0 + *i* as before. The allocator fills the slow lanes first.
  Put `fast = true` on a tiled blob your main loop reads every frame.
- **Battery RAM is at `$A0:6000`, 8 KB**, not `$70:0000`. The `ES_S_*` symbols say so.
- The sound export keeps windows 1 and 2, at `$01:8000` and `$02:8000`.
- A second code segment, `FARCODE`, is at `$FE:8000`.
- No chip: a SuperFX, SA-1 or SuperForge FX board has a map of its own, and the allocator refuses the pair.

## What is tested

`tests/test_exhirom.py`: the map, every bank read in the emulator, the last 2 MB by CPU and by DMA, the
allocator's lanes and the checksum. Nothing else in this repository is built on it, so the first game that is should
read SUPERFORGE GT's `game/forge_gt/` and Makefile ([sf-gt](https://github.com/jreinach-alt/sf-gt)). That game runs
from an FXPak Pro on a real console.
