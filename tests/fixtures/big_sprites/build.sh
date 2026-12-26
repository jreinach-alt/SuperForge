#!/bin/sh
# build.sh OUT: builds the example into OUT/big_sprites.sfc. Run from the repository's root.
# (A game of its own does this in the Makefile: copy a rail's block there.)
set -e
f=tests/fixtures/big_sprites; mkdir -p "$1"
python3 tools/big_sprites.py --models pico --out "$1"
python3 allocator/allocate.py --game $f --features-dir engine/features --out "$1"
python3 allocator/no_literals.py --map "$1/symbol_map.json" $f/main.asm engine/features/big_sprites/big_sprites.asm
ca65 -I "$1" -I vendor/rom -I engine/features/scene_mgr -I engine/features/input -I engine/features/fade \
    -I engine/features/oam_sprites -I engine/features/big_sprites --bin-include-dir "$1" -o "$1/big_sprites.o" $f/main.asm
ld65 -C vendor/rom/lorom_512k.cfg -o "$1/big_sprites.sfc" "$1/big_sprites.o"
python3 tools/fix_checksum.py "$1/big_sprites.sfc"
