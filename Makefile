# superforge — build: allocator -> gates -> toy ROM.
# Run from superforge/. The allocator is part of the BUILD: an infeasible
# declaration or a raw address literal STOPS the build (non-zero exit).

# `make PYTHON=<venv python>` (or PY=) when pytest lives only in a venv
# What tools/setup.sh installed here because the system was closed to it
ifneq ($(wildcard .toolchain),)
export PATH := $(CURDIR)/.toolchain/venv/bin:$(CURDIR)/.toolchain/cc65/usr/bin:$(PATH)
ifneq ($(wildcard .toolchain/cc65),)
# where .macpack finds its files: the packaged ca65 looks in /usr/share only
export CC65_HOME := $(CURDIR)/.toolchain/cc65/usr/share/cc65
endif
endif
PY      := $(or $(PYTHON),python3)
BUILD   := build

# `make -n gates` IS NOT A DRY RUN. The gates body is one shell line with
# $(MAKE) inside it, and GNU make EXECUTES any recipe line naming $(MAKE) even
# under -n, so `make -n gates` really clears build/gates_summary.txt and runs
# every gate's sub-make (engine re-arm audit-1 paper cut). Refused unless BUILD
# is overridden on the command line, which sends everything the recipe does
# into a throwaway directory: tools/batch_union.py's parse check does exactly
# that (make -f <copy> -n gates BUILD=<tmp>) and is unaffected.
ifneq (,$(filter gates,$(MAKECMDGOALS)))
ifneq (,$(findstring n,$(firstword -$(MAKEFLAGS))))
ifneq (command line,$(origin BUILD))
$(error make -n gates is not a dry run: the gates recipe runs $$(MAKE), which -n still executes. Pass BUILD=<scratch dir> to sandbox it, or run the gates for real)
endif
endif
endif

VROM    := vendor/rom
CA65    := ca65 --cpu 65816
LD65    := ld65

# `microzero`, `probes`, `measure` and `rom-unbacked` were absent here until
# `make rail-registered` was written and named microzero on its first run —
# the FIRST rail in the tree, missing site 1 of the six. All four are recipe
# targets that build no file of their own name, so a stray file called
# `microzero` in the repo root would have made `make microzero` a silent
# no-op. The other three are the same shape and are fixed alongside it.
.PHONY: all toy alloc no-literals toy-bad rom-unbacked clean test width-check \
	map-check import-check \
	cleanroom print-width-targets \
	time-check tick-check tick-census falsify determinism \
	probe-colmap probe-pfs probe-objview microzero room probes measure \
	rail-registered \
	register register-write push gates breaker shmup platformer split_v_fight \
	hud_game \
	m7dg-assets m7_dungeon m7dg-labels m7dg-measure m7dg-measure-logic \
	sh2-assets split_h_2p_demo sh2-variants sh2-labels sh2-measure bare-check \
	m7x-assets mode7_explore pfs-assets platformer_stream scroller \
	lakeside heathaze smelter mill mill-direct aurora \
	scroller-tb tb-measure tb-picture rate-oracle \
	camera_follow maze jumper patrol sprite_game four_pads fp-labels sa1_demo sa1_boost_demo nightwheel gsu_msu_proof gsu-msu-content \
	msu1_demo msu1-busysim msu1-content \
	msu1_fmv_demo msu1-fmv-busysim msu1-fmv-content \
	last_light last-light-content \
	sffx_room sffx_hall sffx_first gsu_demo gsu_m7_demo alpenglow gsu_copytest mtap-probe stomper scroll_run brawler \
	split_h_matrix_demo split_h_persp3_demo \
	svd-assets split_v_demo svd-nowin split_v_seamtrial \
	split_h_demo shd-autodemo shp-assets split_h_persp_demo shp-autodemo \
	racer rc-assets seam_irq_trial sit-origin sit-mistime \
	split_h_irq_grad_demo shg-nograd shg-origin \
	m7c-assets mode7_chamber railshooter rs-assets rs-probe m7_oshoot mo-assets \
	rpg rpg-assets boss bs-assets boss_saucer sau-assets \
	meteor_event met-assets mode7_flight m7f-assets

all: toy

# Every rule that writes into $(BUILD) carries it as an order-only
# prerequisite — nothing may depend on "some earlier target happened to
# create the directory" (that masked bug broke the clean-slate build).
$(BUILD):
	mkdir -p $(BUILD)

# ---- the allocator: emits the map or fails the build ----------------------
alloc $(BUILD)/engine_state_toy.inc $(BUILD)/engine_state_globals.inc \
		$(BUILD)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/toy/*/feature.toml) engine/toy/game.toml \
		engine/toy/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game engine/toy --out $(BUILD)

# ---- the no-literals gate: engine sources use emitted symbols only --------
no-literals: $(BUILD)/symbol_map.json
	$(PY) allocator/no_literals.py --map $(BUILD)/symbol_map.json \
		engine/toy/main.asm

# ---- the good toy ROM -----------------------------------------------------
$(BUILD)/toy.o: engine/toy/main.asm $(BUILD)/engine_state_toy.inc \
		$(BUILD)/engine_state_globals.inc \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc | $(BUILD)
	$(CA65) -I $(BUILD) -I $(VROM) -o $@ engine/toy/main.asm

$(BUILD)/toy.sfc: $(BUILD)/toy.o $(VROM)/lorom_32k.cfg | $(BUILD)
	$(LD65) -C $(VROM)/lorom_32k.cfg -o $@ $(BUILD)/toy.o
	$(PY) tools/fix_checksum.py $@

toy: no-literals $(BUILD)/toy.sfc

# ---- microzero: the tiny complete game ------------------
MZ      := game/microzero
MZ_MAP  := $(BUILD)/mz
MZ_ASM  := $(MZ)/main.asm $(wildcard $(MZ)/scenes/*.asm) \
           $(wildcard engine/features/*/*.asm)

$(MZ_MAP)/engine_state_globals.inc $(MZ_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(MZ)/game.toml \
		$(MZ)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(MZ) --features-dir engine/features \
		--out $(MZ_MAP)

$(BUILD)/assets/font_2bpp.bin: tools/gen_font.py vendor/fonts/unscii-8.hex | $(BUILD)
	$(PY) tools/gen_font.py vendor/fonts/unscii-8.hex $@

# The VWF face: 1bpp LEFT-ALIGNED glyph masks + the per-glyph advance table.
# The compositor's only two inputs, so a face swap is this rule's input changing
# and nothing else (docs/11_font_assets.md §3 keeps the face question open).
$(BUILD)/assets/vwf_glyphs.bin $(BUILD)/assets/vwf_widths.bin: \
		tools/gen_vwf_font.py vendor/fonts/unscii-8.hex | $(BUILD)
	$(PY) tools/gen_vwf_font.py vendor/fonts/unscii-8.hex $(BUILD)/assets

$(BUILD)/assets/world_map.bin $(BUILD)/assets/floor_tiles.bin \
$(BUILD)/assets/floor_pal.bin: tools/gen_m7_assets.py | $(BUILD)
	$(PY) tools/gen_m7_assets.py $(BUILD)/assets

# The collision flag table: DERIVED from gen_m7_assets' tile-semantics sets,
# so it cannot drift from the map it describes (the design review).
$(BUILD)/assets/col_flags.bin: tools/gen_col_flags.py tools/gen_m7_assets.py | $(BUILD)
	$(PY) tools/gen_col_flags.py $(BUILD)/assets

$(BUILD)/assets/poses_ab.bin $(BUILD)/assets/poses_cd.bin: \
		tools/gen_pose_tables.py | $(BUILD)
	$(PY) tools/gen_pose_tables.py --lines 180 --scale-far 436 \
		--scale-near 77 $(BUILD)/assets

$(BUILD)/assets/gradient_tabs.bin: tools/gen_gradient.py | $(BUILD)
	$(PY) tools/gen_gradient.py $(BUILD)/assets

$(BUILD)/assets/car_chr.bin $(BUILD)/assets/car_pal.bin: \
		tools/gen_car_sprite.py | $(BUILD)
	$(PY) tools/gen_car_sprite.py $(BUILD)/assets

$(BUILD)/assets/sky_chr.bin $(BUILD)/assets/sky_map.bin \
$(BUILD)/assets/sky_pal.bin: tools/gen_sky.py | $(BUILD)
	$(PY) tools/gen_sky.py $(BUILD)/assets

$(MZ_MAP)/move_lut.inc: tools/gen_move_lut.py | $(BUILD)
	$(PY) tools/gen_move_lut.py $(MZ_MAP)

$(BUILD)/mz_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(MZ_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(MZ_MAP) -I vendor/tad -o $@ $<

$(BUILD)/mz_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/microzero.sfc: $(MZ_ASM) $(MZ)/world.inc \
		$(MZ_MAP)/engine_state_globals.inc \
		$(BUILD)/assets/font_2bpp.bin $(BUILD)/assets/world_map.bin \
		$(BUILD)/assets/poses_ab.bin $(BUILD)/assets/gradient_tabs.bin \
		$(BUILD)/assets/car_chr.bin $(BUILD)/assets/sky_chr.bin \
		$(BUILD)/assets/vwf_glyphs.bin $(BUILD)/assets/vwf_widths.bin \
		$(BUILD)/assets/col_flags.bin \
		$(MZ_MAP)/move_lut.inc \
		$(BUILD)/mz_tad_wrapper.o $(BUILD)/mz_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(MZ_MAP)/symbol_map.json $(MZ_ASM)
	$(CA65) -I $(MZ_MAP) -I $(VROM) -I $(MZ) -I engine/features/scene_mgr \
		-I engine/features/input -I engine/features/fade \
		-I engine/features/bg_text -I engine/features/mode7_floor \
		-I engine/features/split_band -I engine/features/mode7_persp \
		-I engine/features/rgb_gradient -I engine/features/mode7_stream \
		-I engine/features/oam_sprites -I engine/features/player_car \
		-I engine/features/race_logic -I engine/features/sky_band \
		-I engine/features/vwf -I engine/features/col_map \
		-I engine/features/region -I engine/features/tick_scale \
		-I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/microzero.o $(MZ)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/microzero.o \
		$(BUILD)/mz_tad_wrapper.o $(BUILD)/mz_tad_data.o
	$(PY) tools/fix_checksum.py $@

microzero: $(BUILD)/microzero.sfc

# ---- room: "the room" ---------------------------------
# A playable slice whose subject is WINDOWING: a lantern the player carries,
# built from WH0/WH1 per scanline, with colour math confined to its outside.
RM      := game/room
RM_MAP  := $(BUILD)/rm
RM_ASM  := $(RM)/main.asm $(wildcard $(RM)/scenes/*.asm) \
           $(wildcard engine/features/*/*.asm)

$(RM_MAP)/engine_state_globals.inc $(RM_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(RM)/game.toml \
		$(RM)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(RM) --features-dir engine/features \
		--out $(RM_MAP)

$(BUILD)/assets/bg1_chr.bin $(BUILD)/assets/bg1_map.bin \
$(BUILD)/assets/bg1_pal.bin $(BUILD)/assets/bg2_chr.bin \
$(BUILD)/assets/bg2_map.bin $(BUILD)/assets/bg2_pal.bin: \
		tools/gen_room_assets.py | $(BUILD)
	$(PY) tools/gen_room_assets.py $(BUILD)/assets

$(BUILD)/assets/hero_chr.bin $(BUILD)/assets/hero_pal.bin: \
		tools/gen_hero_sprite.py | $(BUILD)
	$(PY) tools/gen_hero_sprite.py $(BUILD)/assets

$(BUILD)/assets/iris_lut.bin: tools/gen_iris_lut.py | $(BUILD)
	$(PY) tools/gen_iris_lut.py $(BUILD)/assets

$(BUILD)/assets/crc16_lut.bin: tools/gen_crc16_lut.py | $(BUILD)
	$(PY) tools/gen_crc16_lut.py $(BUILD)/assets

# --- TAD audio objects (room) ----------------------------------------------
# Separate compilation units: tad-audio.s owns its own
# .bss/.zeropage layout; the generated export owns AUDIO_DATA0. Neither is
# in RM_ASM — the no_literals scope covers hand-authored engine ASM only,
# and these are vendored + generated (assets/audio/README.md). The wrapper
# needs the ROOM's emitted map for its allocator<->linker bridge asserts,
# so its object is per-game.
$(BUILD)/rm_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(RM_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(RM_MAP) -I vendor/tad -o $@ $<

$(BUILD)/rm_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/room.sfc: $(RM_ASM) $(RM_MAP)/engine_state_globals.inc \
		$(BUILD)/assets/font_2bpp.bin \
		$(BUILD)/assets/bg1_chr.bin $(BUILD)/assets/bg1_map.bin \
		$(BUILD)/assets/bg1_pal.bin $(BUILD)/assets/bg2_chr.bin \
		$(BUILD)/assets/bg2_map.bin $(BUILD)/assets/bg2_pal.bin \
		$(BUILD)/assets/hero_chr.bin $(BUILD)/assets/hero_pal.bin \
		$(BUILD)/assets/iris_lut.bin $(BUILD)/assets/crc16_lut.bin \
		$(BUILD)/rm_tad_wrapper.o $(BUILD)/rm_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_64k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(RM_MAP)/symbol_map.json $(RM_ASM)
	$(CA65) -I $(RM_MAP) -I $(VROM) -I $(RM) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/input2 \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/oam_sprites -I engine/features/room_bg \
		-I engine/features/room_hero -I engine/features/room_logic \
		-I engine/features/window_iris -I engine/features/save \
		-I engine/features/region -I engine/features/tick_scale \
		-I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/room.o $(RM)/main.asm
	$(LD65) -C $(VROM)/lorom_64k.cfg -o $@ $(BUILD)/room.o \
		$(BUILD)/rm_tad_wrapper.o $(BUILD)/rm_tad_data.o
	$(PY) tools/fix_checksum.py $@

room: $(BUILD)/room.sfc

# ---- breaker: the paddle-and-ball rail ----------
# The BG keystone: a per-rail BG feature (breaker_bg) owning BOTH of the
# rail's co-resident layers.
BK      := game/breaker
BK_MAP  := $(BUILD)/bk
BK_ASM  := $(BK)/main.asm $(wildcard $(BK)/scenes/*.asm) \
           $(wildcard engine/features/*/*.asm)

$(BK_MAP)/engine_state_globals.inc $(BK_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(BK)/game.toml \
		$(BK)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(BK) --features-dir engine/features \
		--out $(BK_MAP)

$(BUILD)/assets/brk_bg_chr.bin $(BUILD)/assets/brk_bg_pal.bin \
$(BUILD)/assets/brk_sky_chr.bin $(BUILD)/assets/brk_sky_pal.bin \
$(BUILD)/assets/brk_obj_chr.bin $(BUILD)/assets/brk_obj_pal.bin \
$(BUILD)/assets/brk_grad.bin: tools/gen_breaker_assets.py | $(BUILD)
	$(PY) tools/gen_breaker_assets.py $(BUILD)/assets

# --- TAD audio objects (breaker) -------------------------------------------
# Per-game objects for the same reason room's are: the wrapper needs THIS
# game's emitted map for its allocator<->linker bridge asserts. Neither is in
# BK_ASM — the no_literals scope covers hand-authored engine ASM only, and
# these are vendored + generated (assets/audio/README.md).
$(BUILD)/bk_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(BK_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(BK_MAP) -I vendor/tad -o $@ $<

$(BUILD)/bk_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/breaker.sfc: $(BK_ASM) $(BK)/breaker.inc \
		$(BK_MAP)/engine_state_globals.inc \
		$(BUILD)/assets/font_2bpp.bin \
		$(BUILD)/assets/brk_bg_chr.bin $(BUILD)/assets/brk_bg_pal.bin \
		$(BUILD)/assets/brk_sky_chr.bin $(BUILD)/assets/brk_sky_pal.bin \
		$(BUILD)/assets/brk_obj_chr.bin $(BUILD)/assets/brk_obj_pal.bin \
		$(BUILD)/assets/brk_grad.bin \
		$(BUILD)/bk_tad_wrapper.o $(BUILD)/bk_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_64k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(BK_MAP)/symbol_map.json $(BK_ASM)
	$(CA65) -I $(BK_MAP) -I $(VROM) -I $(BK) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/oam_sprites -I engine/features/breaker_bg \
		-I engine/features/breaker_obj -I engine/features/rgb_gradient \
		-I engine/features/region -I engine/features/tick_scale \
		-I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/breaker.o $(BK)/main.asm
	$(LD65) -C $(VROM)/lorom_64k.cfg -o $@ $(BUILD)/breaker.o \
		$(BUILD)/bk_tad_wrapper.o $(BUILD)/bk_tad_data.o
	$(PY) tools/fix_checksum.py $@

breaker: $(BUILD)/breaker.sfc

# ---- hud_game: the text-surface rail ---------------
# The smallest rail in the tree: ONE scene, no transitions, no audio. Its
# subject is bg_text end-to-end — the label printed once under the enter-time
# forced blank, the counter reprinted through the VBlank cell queue only on
# the frames its value changed.
HD      := game/hud_game
HD_MAP  := $(BUILD)/hud
HD_ASM  := $(HD)/main.asm $(wildcard $(HD)/scenes/*.asm) \
           $(wildcard engine/features/*/*.asm)

$(HD_MAP)/engine_state_globals.inc $(HD_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(HD)/game.toml \
		$(HD)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(HD) --features-dir engine/features \
		--out $(HD_MAP)

$(BUILD)/assets/hud_obj_chr.bin $(BUILD)/assets/hud_obj_pal.bin: \
		tools/gen_hud_assets.py | $(BUILD)
	$(PY) tools/gen_hud_assets.py $(BUILD)/assets

$(BUILD)/hd_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(HD_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(HD_MAP) -I vendor/tad -o $@ $<

$(BUILD)/hd_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/hud_game.sfc: $(HD_ASM) $(HD)/hud.inc \
		$(HD_MAP)/engine_state_globals.inc \
		$(BUILD)/hd_tad_wrapper.o $(BUILD)/hd_tad_data.o \
		$(BUILD)/assets/font_2bpp.bin \
		$(BUILD)/assets/hud_obj_chr.bin $(BUILD)/assets/hud_obj_pal.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(HD_MAP)/symbol_map.json $(HD_ASM)
	$(CA65) -I $(HD_MAP) -I $(VROM) -I $(HD) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/oam_sprites \
		-I engine/features/region -I engine/features/tick_scale \
		-I engine/features/hud_obj \
		-I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/hud_game.o $(HD)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/hud_game.o \
		$(BUILD)/hd_tad_wrapper.o $(BUILD)/hd_tad_data.o
	$(PY) tools/fix_checksum.py $@

hud_game: $(BUILD)/hud_game.sfc

# ---- gsu_demo: the SuperFX (GSU-2) rail -------------------------------------
# A SuperFX cart: the allocator derives the header from the gsu_ram claims,
# the GSU program is assembled by tools/gsu/asm.py AT its allocator-placed
# Game Pak RAM offset (--org-symbol reads symbol_map.json), and the tables,
# meshes and object tables it includes come from tools/gsu/poly_ref.py — the
# same file the tests use as the bit-exact reference renderer.
GD      := game/gsu_demo
GD_MAP  := $(BUILD)/gd
GD_GEN  := $(BUILD)/gd/gen
GD_ASM  := $(GD)/main.asm $(wildcard $(GD)/scenes/*.asm) \
           $(wildcard engine/features/*/*.asm)

$(GD_MAP)/engine_state_globals.inc $(GD_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(GD)/game.toml \
		$(GD)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(GD) --features-dir engine/features \
		--out $(GD_MAP)

$(GD_GEN)/poly_data.gsu $(GD_GEN)/gsu_poly_pal.bin \
		$(GD_GEN)/gsu_poly_counts.inc: tools/gsu/poly_ref.py \
		$(wildcard $(GD)/meshes/*.obj) | $(BUILD)
	$(PY) tools/gsu/poly_ref.py gen $(GD_GEN) --meshes $(GD)/meshes

$(GD_GEN)/gsu_poly.bin $(GD_GEN)/gsu_poly.inc: \
		engine/features/gsu_poly/poly.gsu $(GD_GEN)/poly_data.gsu \
		tools/gsu/asm.py tools/gsu/isa.py $(GD_MAP)/symbol_map.json
	$(PY) tools/gsu/asm.py engine/features/gsu_poly/poly.gsu --strict \
		-I $(GD_GEN) --org-symbol ES_G_GPOLY_IMG --map $(GD_MAP)/symbol_map.json \
		-o $(GD_GEN)/gsu_poly.bin --inc $(GD_GEN)/gsu_poly.inc \
		--list $(GD_GEN)/gsu_poly.lst

$(BUILD)/gsu_demo.sfc: $(GD_ASM) $(GD)/gd.inc \
		$(GD_MAP)/engine_state_globals.inc \
		$(GD_GEN)/gsu_poly.bin $(GD_GEN)/gsu_poly.inc \
		$(GD_GEN)/gsu_poly_pal.bin $(GD_GEN)/gsu_poly_counts.inc \
		$(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_gsu_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(GD_MAP)/symbol_map.json $(GD_ASM)
	$(CA65) -I $(GD_MAP) -I $(VROM) -I $(GD) -I $(GD_GEN) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/input2 -I engine/features/mtap \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/gsu -I engine/features/gsu_poly \
		--bin-include-dir $(BUILD)/assets --bin-include-dir $(GD_GEN) \
		-o $(BUILD)/gsu_demo.o $(GD)/main.asm
	$(LD65) -C $(VROM)/lorom_gsu_512k.cfg -o $@ $(BUILD)/gsu_demo.o
	$(PY) tools/fix_checksum.py $@

gsu_demo: $(BUILD)/gsu_demo.sfc

# ---- gsu_m7_demo: SuperFX solids as SPRITES over a Mode 7 floor -------------
# The GSU draws each solid into a 32 x 32 cell of an OBJ-layout atlas
# (gsu_obj: SCMR OBJ mode, two buffers, the STOP interrupt) and projects it
# onto the floor (gsu_opoly); the NMI copies atlas + OAM in one VBlank and
# points the floor at the picture's camera. opoly.gsu is assembled AT its
# allocator-placed Game Pak RAM offset; its tables, meshes and floor tables
# come from tools/gsu/opoly_ref.py — the tests' bit-exact reference. The
# poses are this rail's own (192 rows below a 32-line HUD), generated into
# its private dir (the shared poses_*.bin names are other rails').
GM7      := game/gsu_m7_demo
GM7_MAP  := $(BUILD)/gm7
GM7_GEN  := $(BUILD)/gm7/gen
GM7_ASM  := $(GM7)/main.asm $(wildcard $(GM7)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)

$(GM7_MAP)/engine_state_globals.inc $(GM7_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(GM7)/game.toml \
		$(GM7)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(GM7) --features-dir engine/features \
		--out $(GM7_MAP)

$(GM7_GEN)/opoly_const.gsu $(GM7_GEN)/opoly_data.gsu $(GM7_GEN)/gsu_opoly_pal.bin \
		$(GM7_GEN)/gsu_opoly_tabs.inc: tools/gsu/opoly_ref.py tools/gsu/poly_ref.py \
		$(wildcard $(GM7)/meshes/*.obj) | $(BUILD)
	$(PY) tools/gsu/opoly_ref.py gen $(GM7_GEN) --meshes $(GM7)/meshes

$(GM7_GEN)/gsu_opoly.bin $(GM7_GEN)/gsu_opoly.inc: \
		engine/features/gsu_opoly/opoly.gsu $(GM7_GEN)/opoly_const.gsu \
		$(GM7_GEN)/opoly_data.gsu tools/gsu/asm.py tools/gsu/isa.py \
		$(GM7_MAP)/symbol_map.json
	$(PY) tools/gsu/asm.py engine/features/gsu_opoly/opoly.gsu --strict \
		-I $(GM7_GEN) --org-symbol ES_G_GOPOLY_IMG --map $(GM7_MAP)/symbol_map.json \
		-o $(GM7_GEN)/gsu_opoly.bin --inc $(GM7_GEN)/gsu_opoly.inc \
		--list $(GM7_GEN)/gsu_opoly.lst

$(GM7_GEN)/gm7_poses_ab.bin $(GM7_GEN)/gm7_poses_cd.bin: tools/gen_pose_tables.py | $(BUILD)
	@mkdir -p $(GM7_GEN)/poses
	$(PY) tools/gen_pose_tables.py --lines 192 --scale-far 960 \
		--scale-near 72 $(GM7_GEN)/poses
	mv $(GM7_GEN)/poses/poses_ab.bin $(GM7_GEN)/gm7_poses_ab.bin
	mv $(GM7_GEN)/poses/poses_cd.bin $(GM7_GEN)/gm7_poses_cd.bin
	@rmdir $(GM7_GEN)/poses 2>/dev/null || true

$(BUILD)/gsu_m7_demo.sfc: $(GM7_ASM) $(GM7)/gm7.inc \
		$(GM7_MAP)/engine_state_globals.inc \
		$(GM7_GEN)/gsu_opoly.bin $(GM7_GEN)/gsu_opoly.inc \
		$(GM7_GEN)/gsu_opoly_pal.bin $(GM7_GEN)/gsu_opoly_tabs.inc \
		$(GM7_GEN)/gm7_poses_ab.bin $(GM7_GEN)/gm7_poses_cd.bin \
		$(BUILD)/assets/m7c_map.bin $(BUILD)/assets/m7c_pal.bin \
		$(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_gsu_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(GM7_MAP)/symbol_map.json $(GM7_ASM)
	$(CA65) -I $(GM7_MAP) -I $(VROM) -I $(GM7) -I $(GM7_GEN) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/input2 -I engine/features/mtap \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/m7c_floor -I engine/features/mode7_persp \
		-I engine/features/split_band -I engine/features/oam_sprites \
		-I engine/features/gsu_obj -I engine/features/gsu_opoly \
		-I engine/features/gsu \
		--bin-include-dir $(BUILD)/assets --bin-include-dir $(GM7_GEN) \
		-o $(BUILD)/gsu_m7_demo.o $(GM7)/main.asm
	$(LD65) -C $(VROM)/lorom_gsu_512k.cfg -o $@ $(BUILD)/gsu_m7_demo.o
	$(PY) tools/fix_checksum.py $@

gsu_m7_demo: $(BUILD)/gsu_m7_demo.sfc

# ---- gsu_copytest: one launch, no buttons - which copy stops the console? ----
# gsu_m7_demo's scene as TEST 1, then the copies between gsu_demo's (runs on
# a 1992 NTSC SNES) and the old gobj_copy (stops it), one difference each.
# The proof build (CT_PLANT) takes the part and the kind of fault from two
# bytes of battery RAM, so one ROM proves every part (tests/test_gsu_copytest.py).
CPT      := game/gsu_copytest
CPT_MAP  := $(BUILD)/cpt
CPT_GEN  := $(BUILD)/cpt/gen
CPT_ASM  := $(CPT)/main.asm $(CPT)/copytest.asm $(GM7)/scenes/fly.asm \
            $(wildcard engine/features/*/*.asm)

$(CPT_MAP)/engine_state_globals.inc $(CPT_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(CPT)/game.toml \
		$(CPT)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(CPT) --features-dir engine/features \
		--out $(CPT_MAP)

$(BUILD)/assets/copytest_font.bin: tools/gsu/copytest_font.py \
		$(BUILD)/assets/font_2bpp.bin
	$(PY) tools/gsu/copytest_font.py $(BUILD)/assets/font_2bpp.bin $@

$(CPT_GEN)/copytest_params.bin $(CPT_GEN)/copytest_gold.inc: tools/gsu/copytest_ref.py \
		tools/gsu/opoly_ref.py tools/gsu/poly_ref.py $(GM7_GEN)/gsu_opoly.inc \
		$(wildcard $(GM7)/meshes/*.obj)
	@mkdir -p $(CPT_GEN)
	$(PY) tools/gsu/copytest_ref.py $(CPT_GEN) --opoly-inc $(GM7_GEN)/gsu_opoly.inc \
		--meshes $(GM7)/meshes

CPT_DEPS := $(CPT_ASM) $(GM7)/gm7.inc $(CPT_MAP)/engine_state_globals.inc \
		$(CPT_GEN)/copytest_params.bin $(CPT_GEN)/copytest_gold.inc \
		$(GM7_GEN)/gsu_opoly.bin $(GM7_GEN)/gsu_opoly.inc \
		$(GM7_GEN)/gsu_opoly_pal.bin $(GM7_GEN)/gsu_opoly_tabs.inc \
		$(GM7_GEN)/gm7_poses_ab.bin $(GM7_GEN)/gm7_poses_cd.bin \
		$(BUILD)/assets/m7c_map.bin $(BUILD)/assets/m7c_pal.bin \
		$(BUILD)/assets/font_2bpp.bin $(BUILD)/assets/copytest_font.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_gsu_512k.cfg

# $(call cpt_rom,OUT,DEFINES)
define cpt_rom
	$(CA65) -I $(CPT_MAP) -I $(VROM) -I $(GM7) -I $(GM7_GEN) -I $(CPT_GEN) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/input2 -I engine/features/mtap \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/m7c_floor -I engine/features/mode7_persp \
		-I engine/features/split_band -I engine/features/oam_sprites \
		-I engine/features/gsu_obj -I engine/features/gsu_opoly \
		-I engine/features/gsu -I $(CPT) $(2) \
		--bin-include-dir $(BUILD)/assets --bin-include-dir $(GM7_GEN) \
		--bin-include-dir $(CPT_GEN) \
		-o $(basename $(1)).o $(CPT)/main.asm
	$(LD65) -C $(VROM)/lorom_gsu_512k.cfg -o $(1) $(basename $(1)).o
	$(PY) tools/fix_checksum.py $(1)
endef

$(BUILD)/gsu_copytest.sfc: $(CPT_DEPS) | $(BUILD)
	$(PY) allocator/no_literals.py --map $(CPT_MAP)/symbol_map.json $(CPT_ASM)
	$(call cpt_rom,$@,)

$(BUILD)/gsu_copytest_plant.sfc: $(CPT_DEPS) | $(BUILD)
	$(call cpt_rom,$@,-D CT_PLANT=1)

gsu_copytest: $(BUILD)/gsu_copytest.sfc $(BUILD)/gsu_copytest_plant.sfc

# ---- alpenglow: "the last mail of the day", a film of 2:49 (SuperFX) -------------------------
# Timed by game/alpenglow/film.toml alone. tools/alpenglow/way.py paints the ground of the whole
# way and plans how it goes up, cast.py says who plays, build.py makes the ROM's data. The far
# country is committed quantised (art/alpenglow/film_pano.npz; its README says how it is made).
AG       := game/alpenglow
AG_MAP   := $(BUILD)/ag
AG_GEN   := $(BUILD)/ag/gen
AG_ART   := art/alpenglow
AG_TOOLS := tools/alpenglow
AG_FEATS := scene_mgr input input2 mtap fade fly_scene fly_world fly_ground
AG_TAD   := $(AG)/audio/export
AG_ASM   := $(AG)/main.asm $(AG)/card.asm $(AG)/check.asm $(wildcard $(AG)/scenes/*.asm) $(foreach f,$(AG_FEATS),$(wildcard engine/features/$(f)/*.asm))
AG_PLAN  := $(foreach t,film ground scene_ref color,$(AG_TOOLS)/$(t).py) $(AG)/film.toml

$(AG_MAP)/engine_state_globals.inc $(AG_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(AG)/game.toml $(AG)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(AG) --features-dir engine/features --out $(AG_MAP)

$(AG_GEN)/way.npz: $(AG_TOOLS)/way.py $(AG_TOOLS)/pano_way.py $(AG_PLAN) $(AG_ART)/film_pano.npz
	mkdir -p $(AG_GEN)
	$(PY) $(AG_TOOLS)/way.py $@

$(AG_GEN)/light.npz: $(AG_PLAN) $(foreach t,cast rehearse models plane sprites light cost,$(AG_TOOLS)/$(t).py) $(AG_ART)/film_pano.npz
	mkdir -p $(AG_GEN)
	$(PY) $(AG_TOOLS)/cast.py $(AG_ART) $@

$(AG_GEN)/ag_data.inc: $(wildcard $(AG_TOOLS)/*.py) $(AG_GEN)/way.npz $(AG_ART)/film_pano.npz $(AG_MAP)/symbol_map.json
	$(PY) $(AG_TOOLS)/outs.py $(AG_MAP)/symbol_map.json $(AG_GEN)
	$(PY) $(AG_TOOLS)/build.py $(AG_ART) $(AG_GEN)/way.npz $(AG_GEN)

$(AG_GEN)/scene.bin: engine/features/fly_scene/scene.gsu $(AG_GEN)/ag_data.inc tools/gsu/asm.py tools/gsu/isa.py
	$(PY) tools/gsu/asm.py engine/features/fly_scene/scene.gsu --strict \
		-I $(AG_GEN) --prefix FSJ_ --org-symbol ES_G_FS_IMG \
		--map $(AG_MAP)/symbol_map.json -o $(AG_GEN)/scene.bin \
		--inc $(AG_GEN)/scene.inc --list $(AG_GEN)/scene.lst

# (image.bin comes with it: the chip's program and what is in its pool at the beginning)
$(AG_GEN)/cast.bin: $(AG_GEN)/scene.bin $(AG_GEN)/light.npz
	$(PY) $(AG_TOOLS)/build.py $(AG_ART) $(AG_GEN)/way.npz $(AG_GEN) after

# The sound driver with this game's own songs, sounds and instruments. The export is
# committed; `make alpenglow-audio` writes it again (needs tad-compiler, see
# assets/audio/README.md for the pinned one).
$(BUILD)/ag_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(AG_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(AG_MAP) -I vendor/tad -o $@ $<

$(BUILD)/ag_tad_data.o: $(AG_TAD)/tad_audio_data.asm \
		$(AG_TAD)/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir $(AG_TAD) -o $@ $<

TAD_COMPILER ?= tad-compiler
.PHONY: alpenglow-audio
alpenglow-audio:
	$(PY) tools/alpenglow/instruments.py $(AG)/audio/samples
	cd $(AG)/audio && $(TAD_COMPILER) ca65-export --lorom --segment AUDIO_DATA0 \
		-a export/tad_audio_data.asm -b export/tad_audio_data.bin \
		-i export/tad_audio_enums.inc alpenglow.terrificaudio

$(BUILD)/alpenglow.sfc: $(AG_ASM) $(AG)/film.inc \
		$(AG_MAP)/engine_state_globals.inc $(AG_GEN)/scene.bin $(AG_GEN)/cast.bin \
		$(AG_GEN)/ag_data.inc \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_gsu_2m.cfg $(AG_TAD)/tad_audio_enums.inc \
		$(BUILD)/ag_tad_wrapper.o $(BUILD)/ag_tad_data.o | $(BUILD)
	$(PY) allocator/no_literals.py --map $(AG_MAP)/symbol_map.json $(AG_ASM)
	$(CA65) -I $(AG_MAP) -I $(VROM) -I $(AG) -I $(AG_GEN) -I vendor/tad -I $(AG_TAD) \
		$(foreach f,$(AG_FEATS),-I engine/features/$(f)) --bin-include-dir $(AG_GEN) \
		-o $(BUILD)/alpenglow.o $(AG)/main.asm
	$(LD65) -C $(VROM)/lorom_gsu_2m.cfg -o $@ $(BUILD)/alpenglow.o \
		$(BUILD)/ag_tad_wrapper.o $(BUILD)/ag_tad_data.o
	$(PY) tools/fix_checksum.py $@

.PHONY: alpenglow
alpenglow: $(BUILD)/alpenglow.sfc

# The console build: the same film, counted while it runs (check.asm), a sentence behind GOOD NIGHT and
# the figures under SELECT. Not a rail, and not what is shipped.
$(BUILD)/alpenglow_console.sfc: $(BUILD)/alpenglow.sfc
	$(CA65) -D AG_CONSOLE=1 -I $(AG_MAP) -I $(VROM) -I $(AG) -I $(AG_GEN) -I vendor/tad -I $(AG_TAD) \
		$(foreach f,$(AG_FEATS),-I engine/features/$(f)) --bin-include-dir $(AG_GEN) \
		-o $(BUILD)/alpenglow_console.o $(AG)/main.asm
	$(LD65) -C $(VROM)/lorom_gsu_2m.cfg -o $@ $(BUILD)/alpenglow_console.o \
		$(BUILD)/ag_tad_wrapper.o $(BUILD)/ag_tad_data.o
	$(PY) tools/fix_checksum.py $@

.PHONY: alpenglow-console
alpenglow-console: $(BUILD)/alpenglow_console.sfc

# The console build for the cart's USB link: it starts by itself and leaves its figures in the save RAM (save.asm;
# tools/gsu/save_decode.py). Its map is the film's with film_save's claims added, or it is not built.
AGU_MAP := $(BUILD)/agu
$(AGU_MAP)/symbol_map.json: $(AG_MAP)/symbol_map.json engine/features/film_save/feature.toml $(AG)/game.toml $(AG)/state.toml
	mkdir -p $(AGU_MAP)/game
	sed 's/^globals = \[/globals = ["film_save", /' $(AG)/game.toml > $(AGU_MAP)/game/game.toml
	cp $(AG)/state.toml $(AGU_MAP)/game/
	$(PY) allocator/allocate.py --game $(AGU_MAP)/game --features-dir engine/features --out $(AGU_MAP)
	$(PY) $(AG_TOOLS)/same_map.py $(AG_MAP)/symbol_map.json $@ film_save || { rm -f $@; exit 1; }

$(BUILD)/alpenglow_usb.sfc: $(BUILD)/alpenglow.sfc $(AG)/save.asm $(AGU_MAP)/symbol_map.json
	$(PY) allocator/no_literals.py --map $(AGU_MAP)/symbol_map.json $(AG_ASM) $(AG)/save.asm
	$(CA65) -D AG_CONSOLE=1 -D AG_USB=1 -I $(AGU_MAP) -I $(VROM) -I $(AG) -I $(AG_GEN) -I vendor/tad -I $(AG_TAD) \
		$(foreach f,$(AG_FEATS),-I engine/features/$(f)) --bin-include-dir $(AG_GEN) \
		-o $(BUILD)/alpenglow_usb.o $(AG)/main.asm
	$(LD65) -C $(VROM)/lorom_gsu_2m.cfg -o $@ $(BUILD)/alpenglow_usb.o \
		$(BUILD)/ag_tad_wrapper.o $(BUILD)/ag_tad_data.o
	$(PY) tools/fix_checksum.py $@

.PHONY: alpenglow-usb
alpenglow-usb: $(BUILD)/alpenglow_usb.sfc

# Is every byte of a 2 MB SuperFX image there, for both chips? A probe for the console, not
# a rail (tests/fixtures/gsu_rom2m, tests/test_gsu_rom2m.py).
R2M     := tests/fixtures/gsu_rom2m
R2M_MAP := $(BUILD)/rom2m
$(R2M_MAP)/engine_state_globals.inc $(R2M_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(R2M)/game.toml $(R2M)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(R2M) --features-dir engine/features --out $(R2M_MAP)

$(BUILD)/gsu_rom2m.sfc: $(R2M)/main.asm $(R2M)/read.gsu $(R2M)/gen.py $(R2M_MAP)/engine_state_globals.inc \
		$(BUILD)/assets/font_2bpp.bin tools/gsu/asm.py tools/gsu/isa.py \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc $(VROM)/lorom_gsu_2m.cfg | $(BUILD)
	$(PY) $(R2M)/gen.py $(BUILD)/assets/font_2bpp.bin $(R2M_MAP)
	$(PY) tools/gsu/asm.py $(R2M)/read.gsu --strict -I $(R2M_MAP) --prefix RD_ --org-symbol ES_G_R2M_IMG \
		--map $(R2M_MAP)/symbol_map.json -o $(R2M_MAP)/read.bin --inc $(R2M_MAP)/read.inc --list $(R2M_MAP)/read.lst
	$(CA65) -I $(R2M_MAP) -I $(VROM) --bin-include-dir $(R2M_MAP) -o $(BUILD)/gsu_rom2m.o $(R2M)/main.asm
	$(LD65) -C $(VROM)/lorom_gsu_2m.cfg -o $@ $(BUILD)/gsu_rom2m.o
	$(PY) tools/fix_checksum.py $@

.PHONY: gsu_rom2m
gsu_rom2m: $(BUILD)/gsu_rom2m.sfc

# The same proof, its result in the save RAM: for a console nobody looks at (tools/gsu/save_decode.py).
R2U     := tests/fixtures/gsu_rom2m_usb
R2U_MAP := $(BUILD)/rom2m_usb
$(R2U_MAP)/engine_state_globals.inc $(R2U_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(R2U)/game.toml $(R2U)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(R2U) --features-dir engine/features --out $(R2U_MAP)

$(BUILD)/gsu_rom2m_usb.sfc: $(BUILD)/gsu_rom2m.sfc $(R2M)/save.asm $(R2U_MAP)/engine_state_globals.inc
	$(PY) tools/gsu/asm.py $(R2M)/read.gsu --strict -I $(R2M_MAP) --prefix RD_ --org-symbol ES_G_R2M_IMG \
		--map $(R2U_MAP)/symbol_map.json -o $(R2U_MAP)/read.bin --inc $(R2U_MAP)/read.inc --list $(R2U_MAP)/read.lst
	$(CA65) -D R2M_USB=1 -I $(R2U_MAP) -I $(R2M_MAP) -I $(VROM) -I $(R2M) --bin-include-dir $(R2U_MAP) --bin-include-dir $(R2M_MAP) \
		-o $(BUILD)/gsu_rom2m_usb.o $(R2M)/main.asm
	$(LD65) -C $(VROM)/lorom_gsu_2m.cfg -o $@ $(BUILD)/gsu_rom2m_usb.o
	$(PY) tools/fix_checksum.py $@

.PHONY: gsu_rom2m_usb
gsu_rom2m_usb: $(BUILD)/gsu_rom2m_usb.sfc

# ---- gsu_msu_proof: the SuperFX and the MSU-1 in ONE ROM (docs/notes/gsu.md §9) ----
# gsu_m7_demo's scene (its scenes/fly.asm and gm7.inc, included from there; its
# GSU image and tables reused from $(GM7_GEN), assembled for the same offset)
# while the MSU-1 plays a track and 64 KB of the .msu file is loaded and
# checked, then a film and a result screen. The files beside the ROM are
# generated, not committed: `make gsu-msu-content`; the tests generate their own.
GMP      := game/gsu_msu_proof
GMP_MAP  := $(BUILD)/gmp
GMP_ASM  := $(GMP)/main.asm $(GMP)/proof.asm $(GMP)/film.asm $(GMP)/result.asm \
            $(GM7)/scenes/fly.asm \
            $(wildcard engine/features/*/*.asm)

$(GMP_MAP)/engine_state_globals.inc $(GMP_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(GMP)/game.toml \
		$(GMP)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(GMP) --features-dir engine/features \
		--out $(GMP_MAP)

$(BUILD)/gmp_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(GMP_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(GMP_MAP) -I vendor/tad -o $@ $<

$(BUILD)/gmp_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/gsu_msu_proof.sfc: $(GMP_ASM) $(GMP)/gmp.inc $(GM7)/gm7.inc \
		$(GMP_MAP)/engine_state_globals.inc \
		$(BUILD)/gmp_tad_wrapper.o $(BUILD)/gmp_tad_data.o \
		$(GM7_GEN)/gsu_opoly.bin $(GM7_GEN)/gsu_opoly.inc \
		$(GM7_GEN)/gsu_opoly_pal.bin $(GM7_GEN)/gsu_opoly_tabs.inc \
		$(GM7_GEN)/gm7_poses_ab.bin $(GM7_GEN)/gm7_poses_cd.bin \
		$(BUILD)/assets/m7c_map.bin $(BUILD)/assets/m7c_pal.bin \
		$(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_gsu_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(GMP_MAP)/symbol_map.json $(GMP_ASM)
	$(CA65) -I $(GMP_MAP) -I $(VROM) -I $(GMP) -I $(GM7) -I $(GM7_GEN) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/tap_check \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/m7c_floor -I engine/features/mode7_persp \
		-I engine/features/split_band -I engine/features/oam_sprites \
		-I engine/features/gsu_obj -I engine/features/gsu_opoly \
		-I engine/features/gsu -I engine/features/msu1 \
		-I engine/features/msu1_fmv2 -I engine/features/blank_bands \
		-I engine/features/irq -I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets --bin-include-dir $(GM7_GEN) \
		-o $(BUILD)/gsu_msu_proof.o $(GMP)/main.asm
	$(LD65) -C $(VROM)/lorom_gsu_512k.cfg -o $@ $(BUILD)/gsu_msu_proof.o \
		$(BUILD)/gmp_tad_wrapper.o $(BUILD)/gmp_tad_data.o
	$(PY) tools/fix_checksum.py $@

gsu_msu_proof: $(BUILD)/gsu_msu_proof.sfc

gsu-msu-content: $(BUILD)/gsu_msu_proof.sfc $(BUILD)/microzero.sfc
	$(PY) tools/gen_gsu_msu_proof.py content --rom $(BUILD)/gsu_msu_proof.sfc

# ---- sprite_game: the OBJ-only catch game -
# The oam_sprites ISOLATION rail: no BG feature, no text — two 8x8 sprites
# from ONE shared tile through TWO OBJ palettes, over the backdrop colour.
# Chase the yellow dot with the red player; a catch bumps the score and jumps
# the dot to the next of four preset spots.
SPRG      := game/sprite_game
SPRG_MAP  := $(BUILD)/sprg
SPRG_ASM  := $(SPRG)/main.asm $(wildcard $(SPRG)/scenes/*.asm) \
             $(wildcard engine/features/*/*.asm)

$(SPRG_MAP)/engine_state_globals.inc $(SPRG_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SPRG)/game.toml \
		$(SPRG)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SPRG) --features-dir engine/features \
		--out $(SPRG_MAP)

$(BUILD)/assets/sprg_obj_chr.bin $(BUILD)/assets/sprg_obj_pal.bin: \
		tools/gen_sprite_game_assets.py | $(BUILD)
	$(PY) tools/gen_sprite_game_assets.py $(BUILD)/assets

$(BUILD)/sprg_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(SPRG_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(SPRG_MAP) -I vendor/tad -o $@ $<

$(BUILD)/sprg_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/sprite_game.sfc: $(SPRG_ASM) $(SPRG)/sprg.inc \
		$(SPRG_MAP)/engine_state_globals.inc \
		$(BUILD)/assets/sprg_obj_chr.bin $(BUILD)/assets/sprg_obj_pal.bin \
		$(BUILD)/sprg_tad_wrapper.o $(BUILD)/sprg_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SPRG_MAP)/symbol_map.json $(SPRG_ASM)
	$(CA65) -I $(SPRG_MAP) -I $(VROM) -I $(SPRG) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade \
		-I engine/features/oam_sprites \
		-I engine/features/region -I engine/features/tick_scale \
		-I engine/features/sprg_obj \
		-I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/sprite_game.o $(SPRG)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/sprite_game.o \
		$(BUILD)/sprg_tad_wrapper.o $(BUILD)/sprg_tad_data.o
	$(PY) tools/fix_checksum.py $@

sprite_game: $(BUILD)/sprite_game.sfc

# ---- four_pads: four players on four pads (docs/102) -
# The `mtap` demo: a four-pad adapter in port 2 gives players 3 and 4. Each
# player moves a token with its own d-pad and flips it with A; a lamp per
# player is LIT while its pad holds a button. Without the adapter, players 3
# and 4 are absent. OBJ-only, forked from sprite_game; no audio.
FP      := game/four_pads
FP_MAP  := $(BUILD)/fp
FP_ASM  := $(FP)/main.asm $(wildcard $(FP)/scenes/*.asm) \
           $(wildcard engine/features/*/*.asm)
FP_INC  := -I $(FP_MAP) -I $(VROM) -I $(FP) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/input2 -I engine/features/mtap \
		-I engine/features/fade -I engine/features/oam_sprites \
		-I engine/features/region -I engine/features/tick_scale \
		-I engine/features/fp_obj

$(FP_MAP)/engine_state_globals.inc $(FP_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(FP)/game.toml \
		$(FP)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(FP) --features-dir engine/features \
		--out $(FP_MAP)

$(BUILD)/assets/fp_obj_chr.bin $(BUILD)/assets/fp_obj_pal.bin: \
		tools/gen_four_pads_assets.py | $(BUILD)
	$(PY) tools/gen_four_pads_assets.py $(BUILD)/assets

$(BUILD)/four_pads.sfc: $(FP_ASM) $(FP)/fp.inc \
		$(FP_MAP)/engine_state_globals.inc \
		$(BUILD)/assets/fp_obj_chr.bin $(BUILD)/assets/fp_obj_pal.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(FP_MAP)/symbol_map.json $(FP_ASM)
	$(CA65) $(FP_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/four_pads.o $(FP)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/four_pads.o
	$(PY) tools/fix_checksum.py $@

four_pads: $(BUILD)/four_pads.sfc

# ---- sa1_demo: a second CPU on the cart (docs/notes/sa1.md) -----------------------
# A rotozoom drawn by EITHER CPU through one kernel and delivered to VRAM by
# the SA-1's character conversion; A switches the CPU, the HUD shows measured
# frames per image for each. The only rail on an SA-1 board: composing `sa1`
# makes the allocator emit the $23 map mode and chipset byte, and the link is
# against sa1_512k.cfg (sa1.asm imports the symbol only that config exports).
S1      := game/sa1_demo
S1_MAP  := $(BUILD)/sa1d
S1_ASM  := $(S1)/main.asm $(wildcard $(S1)/scenes/*.asm) \
           $(wildcard engine/features/*/*.asm)
S1_INC  := -I $(S1_MAP) -I $(VROM) -I $(S1) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/region -I engine/features/tick_scale \
		-I engine/features/sa1 -I engine/features/sa1d_rz \
		-I engine/features/sa1d_bg

$(S1_MAP)/engine_state_globals.inc $(S1_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(S1)/game.toml \
		$(S1)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(S1) --features-dir engine/features \
		--out $(S1_MAP)

$(BUILD)/assets/sa1d_tex.bin $(BUILD)/assets/sa1d_sin.bin \
		$(BUILD)/assets/sa1d_pal.bin: tools/gen_sa1_demo_assets.py | $(BUILD)
	$(PY) tools/gen_sa1_demo_assets.py $(BUILD)/assets

$(BUILD)/sa1_demo.sfc: $(S1_ASM) $(S1)/sa1d.inc \
		$(S1_MAP)/engine_state_globals.inc \
		$(BUILD)/assets/font_2bpp.bin $(BUILD)/assets/sa1d_tex.bin \
		$(BUILD)/assets/sa1d_sin.bin $(BUILD)/assets/sa1d_pal.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/sa1_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(S1_MAP)/symbol_map.json $(S1_ASM)
	$(CA65) $(S1_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/sa1_demo.o $(S1)/main.asm
	$(LD65) -C $(VROM)/sa1_512k.cfg -o $@ $(BUILD)/sa1_demo.o
	$(PY) tools/fix_checksum.py $@

# The labelled twin (fp-labels' pattern): tests/test_sa1_demo.py compares the
# SA-1's I-RAM copy of the kernel with the ROM bytes between the rz_rows and
# rz_rows_end labels, and the `cmp` proves the labels describe the shipped ROM.
$(BUILD)/sa1_demo.lbl: $(BUILD)/sa1_demo.sfc
	$(CA65) $(S1_INC) --bin-include-dir $(BUILD)/assets -g \
		-o $(BUILD)/sa1_demo_dbg.o $(S1)/main.asm
	$(LD65) -C $(VROM)/sa1_512k.cfg -Ln $@ \
		-o $(BUILD)/sa1_demo_dbg.sfc $(BUILD)/sa1_demo_dbg.o
	$(PY) tools/fix_checksum.py $(BUILD)/sa1_demo_dbg.sfc
	cmp $(BUILD)/sa1_demo_dbg.sfc $(BUILD)/sa1_demo.sfc

sa1_demo: $(BUILD)/sa1_demo.sfc $(BUILD)/sa1_demo.lbl

# ---- nightwheel: a machine whose great parts turn and scale live (docs/notes/nightwheel.md)
# The SA-1 draws a 192-pixel wheel and a 64-pixel pinion from ROM textures at
# any angle and size, 30 pictures a second; the S-CPU delivers them through
# three windows a frame. The art is vendor/art/nightwheel (converted renders).
CO      := game/nightwheel
CO_MAP  := $(BUILD)/nightwheel
CO_ASM  := $(CO)/main.asm $(CO)/diag.asm $(CO)/save.asm $(CO)/snap.asm $(wildcard $(CO)/scenes/*.asm) \
           $(wildcard engine/features/*/*.asm)
CO_INC  := -I $(CO_MAP) -I $(VROM) -I $(CO) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/irq \
		-I engine/features/blank_bands -I engine/features/sa1 \
		-I engine/features/nw_kern -I engine/features/nw_scr \
		-I engine/features/region \
		-I vendor/tad -I assets/audio/nightwheel/export
CO_BLOBS := $(addprefix $(BUILD)/assets/nw_, wlo0.bin wlo1.bin whi0.bin whi1.bin \
		slo0.bin slo1.bin shi0.bin shi1.bin mlo0.bin mlo1.bin mhi0.bin mhi1.bin \
		rows0.bin rows1.bin rows2.bin cells.bin hall.bin roof.bin chain.bin keep.bin \
		ochr.bin cold.bin sky.bin sin.bin hw.bin light.bin zoom.bin hid.bin glyph.bin \
		$(foreach k,0 1 2 3 4 5 6 7,p$(k)0.bin p$(k)1.bin))

$(CO_MAP)/engine_state_globals.inc $(CO_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(CO)/game.toml \
		$(CO)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(CO) --features-dir engine/features \
		--out $(CO_MAP)

$(CO_BLOBS) &: tools/gen_nightwheel_assets.py vendor/fonts/unscii-8.hex $(wildcard vendor/art/nightwheel/*.png) | $(BUILD)
	$(PY) tools/gen_nightwheel_assets.py $(BUILD)/assets

# --- its own audio: the project, song and sounds are assets/audio/nightwheel
$(BUILD)/nw_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(CO_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(CO_MAP) -I vendor/tad -o $@ $<

$(BUILD)/nw_tad_data.o: assets/audio/nightwheel/export/tad_audio_data.asm \
		assets/audio/nightwheel/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/nightwheel/export -o $@ $<
CO_TAD  := $(BUILD)/nw_tad_wrapper.o $(BUILD)/nw_tad_data.o

$(BUILD)/nightwheel.sfc: $(CO_TAD) $(CO_ASM) $(CO)/nightwheel.inc \
		$(CO_MAP)/engine_state_globals.inc $(CO_BLOBS) \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/sa1_2m.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(CO_MAP)/symbol_map.json $(CO_ASM)
	$(CA65) $(CO_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/nightwheel.o $(CO)/main.asm
	$(LD65) -C $(VROM)/sa1_2m.cfg -o $@ $(BUILD)/nightwheel.o $(CO_TAD)
	$(PY) tools/fix_checksum.py $@

# The strained twin: a chip that is often too slow and windows that open late or
# not at all. Nothing wrong may show; pictures only come later
$(BUILD)/nightwheel_strain.sfc: $(BUILD)/nightwheel.sfc
	$(CA65) -D NW_STRAIN $(CO_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/nightwheel_strain.o $(CO)/main.asm
	$(LD65) -C $(VROM)/sa1_2m.cfg -o $@ $(BUILD)/nightwheel_strain.o $(CO_TAD)
	$(PY) tools/fix_checksum.py $@

# The console check of the tile delivery (scenes/diag.asm), and its own two controls:
# one loses a tile's place on purpose, one plays the console's board
CO_DIAG := $(BUILD)/nightwheel_diag.sfc $(BUILD)/nightwheel_diag_slip.sfc $(BUILD)/nightwheel_diag_core.sfc \
           $(BUILD)/nightwheel_check_usb.sfc $(BUILD)/nightwheel_check_usb_slip.sfc \
           $(BUILD)/nightwheel_show_usb.sfc
$(BUILD)/nightwheel_diag.sfc:      CO_D := -D NW_DIAG
$(BUILD)/nightwheel_diag_slip.sfc: CO_D := -D NW_DIAG -D NW_DIAG_SLIP
$(BUILD)/nightwheel_diag_core.sfc: CO_D := -D NW_DIAG -D NW_CORE
# ...and the one that leaves its result in the save file (save.asm), with its control
$(BUILD)/nightwheel_check_usb.sfc:      CO_D := -D NW_DIAG -D NW_SAVE
$(BUILD)/nightwheel_check_usb_slip.sfc: CO_D := -D NW_DIAG -D NW_SAVE -D NW_DIAG_SLIP
# the show itself, one round, looking at its own live tiles twelve times (snap.asm)
$(BUILD)/nightwheel_show_usb.sfc:       CO_D := -D NW_SAVE -D NW_SNAP
$(CO_DIAG): $(BUILD)/nightwheel.sfc
	$(CA65) $(CO_D) $(CO_INC) --bin-include-dir $(BUILD)/assets \
		-o $(@:.sfc=.o) $(CO)/main.asm
	$(LD65) -C $(VROM)/sa1_2m.cfg -o $@ $(@:.sfc=.o) $(CO_TAD)
	$(PY) tools/fix_checksum.py $@
nightwheel_diag: $(CO_DIAG)

nightwheel: $(BUILD)/nightwheel.sfc $(BUILD)/nightwheel_strain.sfc $(CO_DIAG)

# ---- sa1_boost_demo: the whole update on the SA-1 (docs/notes/sa1_boost.md) -------
# ONE SOURCE, TWO CARTS. game.toml asks for `cart = "sa1"` + `boost = true`:
# the allocator places the update's state in I-RAM/BW-RAM and the rail links
# against sa1_512k.cfg. `--board plain` re-allocates the SAME game for a plain
# LoROM cart (update on the S-CPU, state in DP/WRAM, lorom_512k.cfg) — the
# sources are not touched; only the map differs. Both are built by this target.
SBD      := game/sa1_boost_demo
SBD_MAP  := $(BUILD)/sbd
SBDP_MAP := $(BUILD)/sbd_plain
SBD_ASM  := $(SBD)/main.asm $(wildcard $(SBD)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)
SBD_INC  := -I $(VROM) -I $(SBD) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/region -I engine/features/sa1 \
		-I engine/features/boost
SBD_DEPS := allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SBD)/game.toml \
		$(SBD)/state.toml

$(SBD_MAP)/engine_state_globals.inc $(SBD_MAP)/symbol_map.json: $(SBD_DEPS) | $(BUILD)
	$(PY) allocator/allocate.py --game $(SBD) --features-dir engine/features \
		--out $(SBD_MAP)

$(SBDP_MAP)/engine_state_globals.inc $(SBDP_MAP)/symbol_map.json: $(SBD_DEPS) | $(BUILD)
	$(PY) allocator/allocate.py --game $(SBD) --features-dir engine/features \
		--board plain --out $(SBDP_MAP)

$(BUILD)/sa1_boost_demo.sfc: $(SBD_ASM) $(SBD)/sbd.inc \
		$(SBD_MAP)/engine_state_globals.inc $(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/sa1_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SBD_MAP)/symbol_map.json $(SBD_ASM)
	$(CA65) -I $(SBD_MAP) $(SBD_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/sa1_boost_demo.o $(SBD)/main.asm
	$(LD65) -C $(VROM)/sa1_512k.cfg -o $@ $(BUILD)/sa1_boost_demo.o
	$(PY) tools/fix_checksum.py $@

$(BUILD)/sa1_boost_demo_plain.sfc: $(SBD_ASM) $(SBD)/sbd.inc \
		$(SBDP_MAP)/engine_state_globals.inc $(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SBDP_MAP)/symbol_map.json $(SBD_ASM)
	$(CA65) -I $(SBDP_MAP) $(SBD_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/sa1_boost_demo_plain.o $(SBD)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/sa1_boost_demo_plain.o
	$(PY) tools/fix_checksum.py $@

# The labelled twin (sa1_demo's pattern): tests/sbd_fault_probe.py patches a
# COPY of the boosted ROM at labelled sites to force an SA-1 timeout and a
# refusal; the `cmp` proves the labels describe the shipped ROM.
$(BUILD)/sa1_boost_demo.lbl: $(BUILD)/sa1_boost_demo.sfc
	$(CA65) -I $(SBD_MAP) $(SBD_INC) --bin-include-dir $(BUILD)/assets -g \
		-o $(BUILD)/sa1_boost_demo_dbg.o $(SBD)/main.asm
	$(LD65) -C $(VROM)/sa1_512k.cfg -Ln $@ \
		-o $(BUILD)/sa1_boost_demo_dbg.sfc $(BUILD)/sa1_boost_demo_dbg.o
	$(PY) tools/fix_checksum.py $(BUILD)/sa1_boost_demo_dbg.sfc
	cmp $(BUILD)/sa1_boost_demo_dbg.sfc $(BUILD)/sa1_boost_demo.sfc

sa1_boost_demo: $(BUILD)/sa1_boost_demo.sfc $(BUILD)/sa1_boost_demo_plain.sfc \
		$(BUILD)/sa1_boost_demo.lbl

# --- the labelled twin (m7_dungeon's pattern): same sources, `-g` + `-Ln`, and
# the `cmp` proves the label file describes the binary that ships. The cost
# test (tests/test_mtap_cost.py) puts execution breakpoints on fp_pads_begin /
# fp_pads_end by NAME through it.
$(BUILD)/four_pads.lbl: $(BUILD)/four_pads.sfc
	$(CA65) $(FP_INC) --bin-include-dir $(BUILD)/assets -g \
		-o $(BUILD)/four_pads_dbg.o $(FP)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -Ln $@ \
		-o $(BUILD)/four_pads_dbg.sfc $(BUILD)/four_pads_dbg.o
	$(PY) tools/fix_checksum.py $(BUILD)/four_pads_dbg.sfc
	cmp $(BUILD)/four_pads_dbg.sfc $(BUILD)/four_pads.sfc

fp-labels: $(BUILD)/four_pads.lbl

# ---- msu1_demo: the MSU-1 chip end to end (docs/104) -
# A looping MSU-1 music track with a fade and a half-volume toggle, and a
# 224x128 20 fps video streamed from the data file into BG1; the SPC plays the
# same song when the chip or the track is missing. The ROM is the rail; the
# FILES BESIDE IT (msu1_demo.msu, msu1_demo-1.pcm) are generated content,
# kept out of git: `make msu1-content` renders them (tools/gen_msu1.py) and
# the tests generate their own small fixtures. No .msu beside the ROM = no
# chip, by the emulator's and the FXPak's own rule.
MSD      := game/msu1_demo
MSD_MAP  := $(BUILD)/msd
MSD_ASM  := $(MSD)/main.asm $(wildcard $(MSD)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)
MSD_INC  := -I $(MSD_MAP) -I $(VROM) -I $(MSD) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/msu1 -I engine/features/msu1_fmv \
		-I vendor/tad -I assets/audio/export

$(MSD_MAP)/engine_state_globals.inc $(MSD_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(MSD)/game.toml \
		$(MSD)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(MSD) --features-dir engine/features \
		--out $(MSD_MAP)

$(BUILD)/msd_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(MSD_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(MSD_MAP) -I vendor/tad -o $@ $<

$(BUILD)/msd_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/msu1_demo.sfc: $(MSD_ASM) $(MSD)/msd.inc \
		$(MSD_MAP)/engine_state_globals.inc \
		$(BUILD)/msd_tad_wrapper.o $(BUILD)/msd_tad_data.o \
		$(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(MSD_MAP)/symbol_map.json $(MSD_ASM)
	$(CA65) $(MSD_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/msu1_demo.o $(MSD)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/msu1_demo.o \
		$(BUILD)/msd_tad_wrapper.o $(BUILD)/msd_tad_data.o
	$(PY) tools/fix_checksum.py $@

msu1_demo: $(BUILD)/msu1_demo.sfc

# --- the BUSY-SIM twin: the same sources with -D MSU1_BUSY_SIM=N, so every
# status poll reports DATA BUSY + AUDIO BUSY for the first N polls of a wait —
# the shape a cart produces and Mesen2 never does. tests/test_msu1_demo.py
# runs it to prove each wait waits (docs/104 §4). A test variant, not a ship
# artifact: it differs from msu1_demo.sfc inside the MSU1_STATUS macro and in
# the loop-seek bound below.
MSD_BUSY_N := 5
# ...and the VBlank seek bound lowered below BUSY_N + 1, so the loop re-seek
# trips the failure report (ES_MSU_FAIL + the status line) while still
# completing — the real build keeps msu1.asm's 120.
MSD_READY_MAX := 3
$(BUILD)/msu1_demo_busysim.sfc: $(BUILD)/msu1_demo.sfc
	$(CA65) $(MSD_INC) --bin-include-dir $(BUILD)/assets \
		-D MSU1_BUSY_SIM=$(MSD_BUSY_N) -D MSU1_READY_MAX=$(MSD_READY_MAX) \
		-o $(BUILD)/msu1_demo_busysim.o $(MSD)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/msu1_demo_busysim.o \
		$(BUILD)/msd_tad_wrapper.o $(BUILD)/msd_tad_data.o
	$(PY) tools/fix_checksum.py $@

msu1-busysim: $(BUILD)/msu1_demo_busysim.sfc

# --- the CONTENT: the demo's real music + video, beside build/msu1_demo.sfc.
# Not part of any gate (generated, large, kept out of git). Inputs are named
# in docs/104 §8: a WAV recorded from this tree's own SPC song and frames
# captured from this tree's own rails (tools/gen_msu1_content.py records
# both, then tools/gen_msu1.py packs them).
# The rails it films are prerequisites, so one command works on a fresh clone.
msu1-content: $(BUILD)/msu1_demo.sfc $(BUILD)/mode7_flight.sfc \
		$(BUILD)/racer.sfc $(BUILD)/platformer_stream.sfc \
		$(BUILD)/railshooter.sfc
	$(PY) tools/gen_msu1_content.py --rom $(BUILD)/msu1_demo.sfc

# ---- the emulator core with the SuperForge FX chip (vendor/sffx_chip, GPL) ----
# Everything for the chip BUILDS without it; running a ROM needs it. Without the
# folder this says so and is no failure: the chip's tests then skip.
.PHONY: sffx-core sffx-chip-test
SFFX_CHIP := vendor/sffx_chip
sffx-core:
	@if [ -f $(SFFX_CHIP)/build.sh ]; then bash $(SFFX_CHIP)/build.sh --if-needed; \
	 else echo "sffx-core: $(SFFX_CHIP) is not in this tree; the SuperForge FX tests will skip"; fi

# The emulated chip against its reference model. Not in `make gates`: run it after a
# change in $(SFFX_CHIP).
sffx-chip-test: sffx-core
	cd $(SFFX_CHIP) && SFX_MESEN_CORE="$$(python3 $(CURDIR)/vendor/sffx_core.py)" \
		$(PY) -m pytest tests -q -c /dev/null --rootdir=. -p no:cacheprovider

# ---- sffx_room: the smallest 3D game on the SuperForge FX chip (docs/sffx.md) ----
# The one to COPY. Its chip data is one blob from tools/gen_sffx_room.py, linked at
# image offset $080000 (sffx.cfg's CHIP segment); finish.py sizes the image.
SFXR      := game/sffx_room
SFXR_MAP  := $(BUILD)/sfxr
SFXR_GEN  := $(BUILD)/sfxr_gen
SFXR_ASM  := $(SFXR)/main.asm $(wildcard $(SFXR)/scenes/*.asm) \
             $(wildcard engine/features/*/*.asm)
SFXR_INC  := -I $(SFXR_MAP) -I $(SFXR_GEN) -I $(VROM) -I $(SFXR) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/irq -I engine/features/tap_check \
		-I engine/features/sffx -I engine/features/sffx_view

$(SFXR_MAP)/engine_state_globals.inc $(SFXR_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SFXR)/game.toml \
		$(SFXR)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SFXR) --features-dir engine/features \
		--out $(SFXR_MAP)

$(SFXR_GEN)/sffx_room.bin $(SFXR_GEN)/sffx_room.inc $(SFXR_GEN)/sffx_sin.inc &: \
		tools/gen_sffx_room.py tools/sffx/dl.py tools/sffx/colour.py | $(BUILD)
	$(PY) tools/gen_sffx_room.py $(SFXR_GEN)
	$(PY) tools/sffx/dl.py sin $(SFXR_GEN)/sffx_sin.inc

$(BUILD)/sffx_room.sfc: $(SFXR_ASM) $(SFXR)/room.inc \
		$(SFXR_MAP)/engine_state_globals.inc \
		$(SFXR_GEN)/sffx_room.bin $(SFXR_GEN)/sffx_room.inc \
		$(SFXR_GEN)/sffx_sin.inc $(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/sffx.cfg tools/sffx/finish.py | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SFXR_MAP)/symbol_map.json $(SFXR_ASM)
	$(CA65) $(SFXR_INC) --bin-include-dir $(BUILD)/assets \
		--bin-include-dir $(SFXR_GEN) \
		-o $(BUILD)/sffx_room.o $(SFXR)/main.asm
	$(LD65) -C $(VROM)/sffx.cfg -Ln $(BUILD)/sffx_room.lbl -o $@ $(BUILD)/sffx_room.o
	$(PY) tools/sffx/finish.py $@
	$(PY) tools/fix_checksum.py $@

sffx_room: $(BUILD)/sffx_room.sfc

# ---- sffx_hall: textured 3D flown live on the SuperForge FX chip (docs/notes/sffx.md)
# To run it: `make sffx-core` (vendor/sffx_core.py), or a cartridge with the chip.
# The chip data is one blob from tools/gen_sffx_hall.py, linked at image offset
# $080000 (sffx.cfg's CHIP segment); finish.py sizes the image.
SFXH      := game/sffx_hall
SFXH_MAP  := $(BUILD)/sfxh
SFXH_GEN  := $(BUILD)/sfxh_gen
SFXH_ASM  := $(SFXH)/main.asm $(wildcard $(SFXH)/scenes/*.asm) \
             $(wildcard engine/features/*/*.asm)
SFXH_INC  := -I $(SFXH_MAP) -I $(SFXH_GEN) -I $(VROM) -I $(SFXH) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/irq -I engine/features/tap_check \
		-I engine/features/sffx -I engine/features/sffx_view

$(SFXH_MAP)/engine_state_globals.inc $(SFXH_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SFXH)/game.toml \
		$(SFXH)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SFXH) --features-dir engine/features \
		--out $(SFXH_MAP)

$(SFXH_GEN)/sffx_hall.bin $(SFXH_GEN)/sffx_hall.inc $(SFXH_GEN)/sffx_sin.inc: \
		tools/gen_sffx_hall.py tools/sffx/dl.py tools/sffx/colour.py | $(BUILD)
	$(PY) tools/gen_sffx_hall.py $(SFXH_GEN)
	$(PY) tools/sffx/dl.py sin $(SFXH_GEN)/sffx_sin.inc

$(BUILD)/sffx_hall.sfc: $(SFXH_ASM) $(SFXH)/hall.inc \
		$(SFXH_MAP)/engine_state_globals.inc \
		$(SFXH_GEN)/sffx_hall.bin $(SFXH_GEN)/sffx_hall.inc \
		$(SFXH_GEN)/sffx_sin.inc $(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/sffx.cfg tools/sffx/finish.py | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SFXH_MAP)/symbol_map.json $(SFXH_ASM)
	$(CA65) $(SFXH_INC) --bin-include-dir $(BUILD)/assets \
		--bin-include-dir $(SFXH_GEN) \
		-o $(BUILD)/sffx_hall.o $(SFXH)/main.asm
	$(LD65) -C $(VROM)/sffx.cfg -Ln $(BUILD)/sffx_hall.lbl -o $@ $(BUILD)/sffx_hall.o
	$(PY) tools/sffx/finish.py $@
	$(PY) tools/fix_checksum.py $@

# The twin with a planted late window now and then (SFV_LATE_SIM, sffx_view.asm):
# the guards have to catch it and the picture has to come up whole all the same.
$(BUILD)/sffx_hall_late.sfc: $(BUILD)/sffx_hall.sfc
	$(CA65) $(SFXH_INC) --bin-include-dir $(BUILD)/assets \
		--bin-include-dir $(SFXH_GEN) -D SFV_LATE_SIM=1 \
		-o $(BUILD)/sffx_hall_late.o $(SFXH)/main.asm
	$(LD65) -C $(VROM)/sffx.cfg -o $@ $(BUILD)/sffx_hall_late.o
	$(PY) tools/sffx/finish.py $@
	$(PY) tools/fix_checksum.py $@

# Two more twins for the wait after ABORT and after an error (sffx_wait): _wait
# stops the chip in mid-picture and writes cart RAM the moment the wait is over;
# _nowait is the same with the wait taken out, which the emulator has to notice.
$(BUILD)/sffx_hall_wait.sfc $(BUILD)/sffx_hall_nowait.sfc: \
		$(BUILD)/sffx_hall_%.sfc: $(BUILD)/sffx_hall.sfc
	$(CA65) -g $(SFXH_INC) --bin-include-dir $(BUILD)/assets \
		--bin-include-dir $(SFXH_GEN) -D SFFX_WAIT_SIM=1 \
		$(if $(filter nowait,$*),-D SFFX_WAIT_PLANT=1) \
		-o $(BUILD)/sffx_hall_$*.o $(SFXH)/main.asm
	$(LD65) -C $(VROM)/sffx.cfg -Ln $(BUILD)/sffx_hall_$*.lbl -o $@ $(BUILD)/sffx_hall_$*.o
	$(PY) tools/sffx/finish.py $@
	$(PY) tools/fix_checksum.py $@

sffx_hall: $(BUILD)/sffx_hall.sfc $(BUILD)/sffx_hall_late.sfc \
		$(BUILD)/sffx_hall_wait.sfc $(BUILD)/sffx_hall_nowait.sfc

# ---- sffx_first: the SuperForge FX chip's first run on a console (docs/notes/sffx.md, 8)
# sffx_hall's scene and chip data, two display lists more, and the values the chip has
# to produce (game/sffx_first/expect.json, the reference model's). The last step
# stamps the ROM's own sum into it. No -D anywhere: there is one build of this ROM.
SFX1      := game/sffx_first
SFX1_MAP  := $(BUILD)/sfx1
SFX1_GEN  := $(BUILD)/sfx1_gen
SFX1_ASM  := $(SFX1)/main.asm $(wildcard $(SFX1)/scenes/*.asm) \
             $(SFXH)/scenes/fly.asm $(wildcard engine/features/*/*.asm)
SFX1_INC  := -I $(SFX1_MAP) -I $(SFX1_GEN) -I $(VROM) -I $(SFX1) -I $(SFXH) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/irq -I engine/features/tap_check \
		-I engine/features/sffx -I engine/features/sffx_view

$(SFX1_MAP)/engine_state_globals.inc $(SFX1_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SFX1)/game.toml \
		$(SFX1)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SFX1) --features-dir engine/features \
		--out $(SFX1_MAP)

$(SFX1_GEN)/sffx_first.bin $(SFX1_GEN)/sffx_first.inc $(SFX1_GEN)/first_exp.bin \
		$(SFX1_GEN)/sffx_hall.inc $(SFX1_GEN)/sffx_sin.inc: \
		tools/gen_sffx_first.py tools/gen_sffx_hall.py tools/sffx/dl.py \
		tools/sffx/colour.py $(SFX1)/expect.json | $(BUILD)
	$(PY) tools/gen_sffx_first.py data $(SFX1_GEN)
	$(PY) tools/sffx/dl.py sin $(SFX1_GEN)/sffx_sin.inc

$(BUILD)/sffx_first.sfc: $(SFX1_ASM) $(SFX1)/first.inc $(SFXH)/hall.inc \
		$(SFX1_MAP)/engine_state_globals.inc \
		$(SFX1_GEN)/sffx_first.bin $(SFX1_GEN)/sffx_first.inc \
		$(SFX1_GEN)/first_exp.bin $(SFX1_GEN)/sffx_hall.inc \
		$(SFX1_GEN)/sffx_sin.inc $(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/sffx.cfg tools/sffx/finish.py | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SFX1_MAP)/symbol_map.json $(SFX1_ASM)
	$(CA65) $(SFX1_INC) --bin-include-dir $(BUILD)/assets \
		--bin-include-dir $(SFX1_GEN) \
		-o $(BUILD)/sffx_first.o $(SFX1)/main.asm
	$(LD65) -C $(VROM)/sffx.cfg -Ln $(BUILD)/sffx_first.lbl -o $@ $(BUILD)/sffx_first.o
	$(PY) tools/sffx/finish.py $@
	$(PY) tools/fix_checksum.py $@
	$(PY) tools/gen_sffx_first.py stamp $@
	$(PY) tools/fix_checksum.py --check $@

sffx_first: $(BUILD)/sffx_first.sfc

# ---- msu1_fmv_demo: 8bpp FMV in a forced-blank letterbox (docs/105) -
# 224x144, 256 colours a frame, 30 fps NTSC / 25 fps PAL, streamed from the
# MSU-1 data port through the letterbox bands (blank_bands + scanline IRQ)
# and VBlank, with the soundtrack started on the first frame's VBlank. The
# FILES BESIDE IT (msu1_fmv_demo.msu, msu1_fmv_demo-1.pcm) are generated
# content, kept out of git: `make msu1-fmv-content` renders them.
MFD      := game/msu1_fmv_demo
MFD_MAP  := $(BUILD)/mfd
MFD_ASM  := $(MFD)/main.asm $(wildcard $(MFD)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)
MFD_INC  := -I $(MFD_MAP) -I $(VROM) -I $(MFD) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/msu1 -I engine/features/apu_unmute \
		-I engine/features/msu1_fmv2 \
		-I engine/features/blank_bands -I engine/features/irq

$(MFD_MAP)/engine_state_globals.inc $(MFD_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(MFD)/game.toml \
		$(MFD)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(MFD) --features-dir engine/features \
		--out $(MFD_MAP)

$(BUILD)/msu1_fmv_demo.sfc: $(MFD_ASM) $(MFD)/fmd.inc \
		$(MFD_MAP)/engine_state_globals.inc \
		$(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(MFD_MAP)/symbol_map.json $(MFD_ASM)
	$(CA65) $(MFD_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/msu1_fmv_demo.o $(MFD)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/msu1_fmv_demo.o
	$(PY) tools/fix_checksum.py $@

msu1_fmv_demo: $(BUILD)/msu1_fmv_demo.sfc

# --- the BUSY-SIM twin (docs/104 §4): -D MSU1_BUSY_SIM=N, so every MSU-1
# status poll reports both busy bits for the first N polls of a wait. Proves
# the film's header seek, its soundtrack cue and its stream seek all wait.
$(BUILD)/msu1_fmv_demo_busysim.sfc: $(BUILD)/msu1_fmv_demo.sfc
	$(CA65) $(MFD_INC) --bin-include-dir $(BUILD)/assets \
		-D MSU1_BUSY_SIM=$(MSD_BUSY_N) \
		-o $(BUILD)/msu1_fmv_demo_busysim.o $(MFD)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/msu1_fmv_demo_busysim.o
	$(PY) tools/fix_checksum.py $@

msu1-fmv-busysim: $(BUILD)/msu1_fmv_demo_busysim.sfc

# --- the CONTENT: the film and its soundtrack, beside build/msu1_fmv_demo.sfc.
# Generated, large, never committed (docs/105 §8); needs the filmed rails
# built (the tool says which).
# Films eight rails, and records its music from msu1_demo's SPC song.
msu1-fmv-content: $(BUILD)/msu1_fmv_demo.sfc $(BUILD)/msu1_demo.sfc \
		$(BUILD)/mode7_flight.sfc $(BUILD)/microzero.sfc \
		$(BUILD)/heathaze.sfc $(BUILD)/railshooter.sfc $(BUILD)/aurora.sfc \
		$(BUILD)/platformer_stream.sfc $(BUILD)/mill.sfc $(BUILD)/lakeside.sfc
	$(PY) tools/gen_msu1_fmv_content.py --rom $(BUILD)/msu1_fmv_demo.sfc

# ---- last_light: LAST LIGHT, a 70 s film for MSU-1 (docs/notes/106) --------------
# The player only: msu1_fmv2 in its letterbox, looping. The FILES BESIDE IT
# (last_light.msu, last_light-1.pcm) are the film. They are large and never
# committed: `make last-light-content` renders them (hours on a graphics
# card, days without one; it carries on where it stopped).
LL       := game/last_light
LL_MAP   := $(BUILD)/ll
LL_ASM   := $(LL)/main.asm $(wildcard $(LL)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)
LL_INC   := -I $(LL_MAP) -I $(VROM) -I $(LL) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/msu1 -I engine/features/apu_unmute \
		-I engine/features/msu1_fmv2 \
		-I engine/features/blank_bands -I engine/features/irq

$(LL_MAP)/engine_state_globals.inc $(LL_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(LL)/game.toml \
		$(LL)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(LL) --features-dir engine/features \
		--out $(LL_MAP)

$(BUILD)/last_light.sfc: $(LL_ASM) $(LL)/last_light.inc \
		$(LL_MAP)/engine_state_globals.inc \
		$(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(LL_MAP)/symbol_map.json $(LL_ASM)
	$(CA65) $(LL_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/last_light.o $(LL)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/last_light.o
	$(PY) tools/fix_checksum.py $@

last_light: $(BUILD)/last_light.sfc

# --- the CONTENT: render, score, encode (art/fgt/film/film_make.py says what
# it needs: Blender, ffmpeg, numpy, Pillow, scipy).
last-light-content: $(BUILD)/last_light.sfc
	$(PY) art/fgt/film/film_make.py --rom $(BUILD)/last_light.sfc

# --- the mtap probe: the input stack composed ALONE (tests/test_mtap.py) ---
# A test fixture, not a rail (tests/fixtures/mtap_probe — no game/ dir, so the
# rail gates never see it). Allocated, no_literals-checked over the FEATURE
# files it composes (its own boot block arms NMITIMEN with no scene manager to
# own it — fixture scaffolding), assembled and linked like any 32 KB probe.
MTP      := tests/fixtures/mtap_probe
MTP_MAP  := $(BUILD)/mtap_probe
MTP_FEAT := engine/features/input/input.asm engine/features/input2/input2.asm \
            engine/features/mtap/mtap.asm

$(MTP_MAP)/engine_state_globals.inc $(MTP_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(MTP)/game.toml \
		$(MTP)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(MTP) --features-dir engine/features \
		--out $(MTP_MAP)

$(BUILD)/mtap_probe.sfc: $(MTP)/main.asm $(MTP_FEAT) \
		$(MTP_MAP)/engine_state_globals.inc \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/lorom_32k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(MTP_MAP)/symbol_map.json $(MTP_FEAT)
	$(CA65) -I $(MTP_MAP) -I $(VROM) -I engine/features/input \
		-I engine/features/input2 -I engine/features/mtap \
		-o $(BUILD)/mtap_probe.o $(MTP)/main.asm
	$(LD65) -C $(VROM)/lorom_32k.cfg -o $@ $(BUILD)/mtap_probe.o
	$(PY) tools/fix_checksum.py $@

# The probe's labelled twin (fp-labels' pattern): the worst-case cost test
# (tests/test_mtap_cost.py) breaks on mp_read_begin / mp_read_end by NAME, and
# the `cmp` proves the label file describes the probe that ships.
$(BUILD)/mtap_probe.lbl: $(BUILD)/mtap_probe.sfc
	$(CA65) -I $(MTP_MAP) -I $(VROM) -I engine/features/input \
		-I engine/features/input2 -I engine/features/mtap -g \
		-o $(BUILD)/mtap_probe_dbg.o $(MTP)/main.asm
	$(LD65) -C $(VROM)/lorom_32k.cfg -Ln $@ \
		-o $(BUILD)/mtap_probe_dbg.sfc $(BUILD)/mtap_probe_dbg.o
	$(PY) tools/fix_checksum.py $(BUILD)/mtap_probe_dbg.sfc
	cmp $(BUILD)/mtap_probe_dbg.sfc $(BUILD)/mtap_probe.sfc

mtap-probe: $(BUILD)/mtap_probe.sfc $(BUILD)/mtap_probe.lbl

# ---- shmup: the vertical shooter ----------------
# The rail that debuts POOL. Its BG feature (shmup_bg) owns both co-resident
# layers and shares ONE CHR page between them; its OBJ feature
# (shmup_obj) owns the sprites AND the pools they live in.
SH      := game/shmup
SH_MAP  := $(BUILD)/sh
SH_ASM  := $(SH)/main.asm $(wildcard $(SH)/scenes/*.asm) \
           $(wildcard engine/features/*/*.asm)

$(SH_MAP)/engine_state_globals.inc $(SH_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SH)/game.toml \
		$(SH)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SH) --features-dir engine/features \
		--out $(SH_MAP)

# The art comes from the pack's ORIGINAL PNGs, vendored under
# vendor/art/spaceship_pack — not from a converted .inc blob. See the
# generator's header and the asset-import rule.
$(BUILD)/assets/shm_bg_chr.bin $(BUILD)/assets/shm_bg_pal.bin \
$(BUILD)/assets/shm_obj_chr.bin $(BUILD)/assets/shm_ship_pal.bin \
$(BUILD)/assets/shm_foe_pal.bin $(BUILD)/assets/shm_burst_pal.bin: \
		tools/gen_shmup_assets.py $(wildcard vendor/art/spaceship_pack/*.png) \
		| $(BUILD)
	$(PY) tools/gen_shmup_assets.py $(BUILD)/assets

# --- TAD audio objects (shmup) ---------------------------------------------
# Per-game objects for the same reason room's and breaker's are: the wrapper
# needs THIS game's emitted map for its allocator<->linker bridge asserts.
# Neither is in SH_ASM — the no_literals scope covers hand-authored engine ASM
# only, and these are vendored + generated (assets/audio/README.md).
$(BUILD)/sh_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(SH_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(SH_MAP) -I vendor/tad -o $@ $<

$(BUILD)/sh_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/shmup.sfc: $(SH_ASM) $(SH)/shmup.inc \
		$(SH_MAP)/engine_state_globals.inc \
		$(BUILD)/assets/font_2bpp.bin \
		$(BUILD)/assets/shm_bg_chr.bin $(BUILD)/assets/shm_bg_pal.bin \
		$(BUILD)/assets/shm_obj_chr.bin $(BUILD)/assets/shm_ship_pal.bin \
		$(BUILD)/assets/shm_foe_pal.bin $(BUILD)/assets/shm_burst_pal.bin \
		$(BUILD)/sh_tad_wrapper.o $(BUILD)/sh_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_64k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SH_MAP)/symbol_map.json $(SH_ASM)
	$(CA65) -I $(SH_MAP) -I $(VROM) -I $(SH) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/oam_sprites -I engine/features/shmup_bg \
		-I engine/features/shmup_obj \
		-I engine/features/region -I engine/features/tick_scale \
		-I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/shmup.o $(SH)/main.asm
	$(LD65) -C $(VROM)/lorom_64k.cfg -o $@ $(BUILD)/shmup.o \
		$(BUILD)/sh_tad_wrapper.o $(BUILD)/sh_tad_data.o
	$(PY) tools/fix_checksum.py $@

shmup: $(BUILD)/shmup.sfc

# ---- platformer: the flagship rail --------------
# The rail that debuts PARALLAX. Its BG feature (platformer_bg) owns BOTH
# co-resident layers -- which is the whole point here, because a
# level layer plus a parallax sky layer is exactly the composition
# F-A measured as refused -- and drives BG2HOFS from a three-entry HDMA
# non-repeat-pause table rather than a 224-entry per-scanline fill.
PL      := game/platformer
PL_MAP  := $(BUILD)/pl
PL_ASM  := $(PL)/main.asm $(wildcard $(PL)/scenes/*.asm) \
           $(wildcard engine/features/*/*.asm)

$(PL_MAP)/engine_state_globals.inc $(PL_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(PL)/game.toml \
		$(PL)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(PL) --features-dir engine/features \
		--out $(PL_MAP)

# The art is HAND-AUTHORED in the generator, not imported: a converted hero or
# ghost blob is png2snes output whose source PNGs this rail does not carry, so
# a byte conversion would owe a ground-truth render it cannot produce
# (the asset-import rule). See the generator's header.
$(BUILD)/assets/plf_bg_chr.bin $(BUILD)/assets/plf_bg_pal.bin \
$(BUILD)/assets/plf_obj_chr.bin $(BUILD)/assets/plf_hero_pal.bin \
$(BUILD)/assets/plf_ghost_pal.bin $(BUILD)/assets/plf_level.bin \
$(BUILD)/assets/plf_sky.bin $(BUILD)/assets/plf_grad.bin: \
		tools/gen_platformer_assets.py | $(BUILD)
	$(PY) tools/gen_platformer_assets.py $(BUILD)/assets

# --- TAD audio objects (platformer) ---------------------------------------
# Per-game objects for the same reason room's, breaker's and shmup's are: the
# wrapper needs THIS game's emitted map for its allocator<->linker bridge
# asserts. Neither is in PL_ASM -- the no_literals scope covers hand-authored
# engine ASM only, and these are vendored + generated.
$(BUILD)/pl_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(PL_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(PL_MAP) -I vendor/tad -o $@ $<

$(BUILD)/pl_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/platformer.sfc: $(PL_ASM) $(PL)/platformer.inc \
		$(PL_MAP)/engine_state_globals.inc \
		$(BUILD)/assets/font_2bpp.bin $(BUILD)/assets/crc16_lut.bin \
		$(BUILD)/assets/plf_bg_chr.bin $(BUILD)/assets/plf_bg_pal.bin \
		$(BUILD)/assets/plf_obj_chr.bin $(BUILD)/assets/plf_hero_pal.bin \
		$(BUILD)/assets/plf_ghost_pal.bin $(BUILD)/assets/plf_level.bin \
		$(BUILD)/assets/plf_sky.bin $(BUILD)/assets/plf_grad.bin \
		$(BUILD)/pl_tad_wrapper.o $(BUILD)/pl_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_64k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(PL_MAP)/symbol_map.json $(PL_ASM)
	$(CA65) -I $(PL_MAP) -I $(VROM) -I $(PL) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/oam_sprites -I engine/features/save \
		-I engine/features/platformer_bg -I engine/features/platformer_obj \
		-I engine/features/rgb_gradient \
		-I engine/features/region -I engine/features/tick_scale \
		-I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/platformer.o $(PL)/main.asm
	$(LD65) -C $(VROM)/lorom_64k.cfg -o $@ $(BUILD)/platformer.o \
		$(BUILD)/pl_tad_wrapper.o $(BUILD)/pl_tad_data.o
	$(PY) tools/fix_checksum.py $@

platformer: $(BUILD)/platformer.sfc

# ---- the measurement probes -------------------
# probe_vblank: fresh superforge code — allocator-mapped + no-literals-gated.
$(BUILD)/probe_map/engine_state_probe.inc $(BUILD)/probe_map/symbol_map.json: \
		allocator/substrate.toml vendor/probes/probe_vblank/game.toml \
		vendor/probes/probe_vblank/state.toml \
		vendor/probes/probe_vblank/probe_vblank/feature.toml | $(BUILD)
	$(PY) allocator/allocate.py --game vendor/probes/probe_vblank \
		--out $(BUILD)/probe_map

$(BUILD)/probe_vblank.sfc: vendor/probes/probe_vblank.asm \
		$(BUILD)/probe_map/engine_state_probe.inc \
		$(BUILD)/probe_map/symbol_map.json \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc | $(BUILD)
	$(PY) allocator/no_literals.py --map $(BUILD)/probe_map/symbol_map.json \
		vendor/probes/probe_vblank.asm
	$(CA65) -I $(BUILD)/probe_map -I $(VROM) -o $(BUILD)/probe_vblank.o \
		vendor/probes/probe_vblank.asm
	$(LD65) -C $(VROM)/lorom_32k.cfg -o $@ $(BUILD)/probe_vblank.o

# probe_colmap: DESIGN-REVIEW scaffolding for the col_map work (
# item 2 — the per-query cost must be MEASURED). Not wired into `probes` or
# `measure`: it moves no pin and is not part of the substrate instrument set.
$(BUILD)/colmap_map/engine_state_probe.inc $(BUILD)/colmap_map/symbol_map.json: \
		allocator/substrate.toml vendor/probes/probe_colmap/game.toml \
		vendor/probes/probe_colmap/state.toml \
		vendor/probes/probe_colmap/probe_colmap/feature.toml | $(BUILD)
	$(PY) allocator/allocate.py --game vendor/probes/probe_colmap \
		--out $(BUILD)/colmap_map

$(BUILD)/probe_colmap.sfc: vendor/probes/probe_colmap.asm \
		engine/features/col_map/col_map.asm \
		$(BUILD)/colmap_map/engine_state_probe.inc \
		$(BUILD)/colmap_map/symbol_map.json \
		$(BUILD)/assets/world_map.bin $(BUILD)/assets/col_flags.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc | $(BUILD)
	$(PY) allocator/no_literals.py --map $(BUILD)/colmap_map/symbol_map.json \
		vendor/probes/probe_colmap.asm
	$(CA65) -I $(BUILD)/colmap_map -I $(VROM) \
		-I engine/features/col_map \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/probe_colmap.o vendor/probes/probe_colmap.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/probe_colmap.o
	$(PY) tools/fix_checksum.py $@

probe-colmap: $(BUILD)/probe_colmap.sfc

# probe_pfs: the pfs_stream MECHANISM probe. Proves and
# measures the 2-axis normal-BG 64x64 ring streamer WITHOUT the
# platformer_stream rail, which is what let the two be built in parallel. Like
# probe_colmap it .includes the SHIPPED engine/features/pfs_stream/
# pfs_stream.asm rather than a copy, so what is tested is always the kernel
# that ships. Not wired into `probes` or `measure`: it moves no substrate pin.
#
# Its blobs go to a PROBE-PRIVATE asset dir rather than $(BUILD)/assets. The
# generator is shared with the rail and its outputs are byte-identical either
# way; a private dir just means this target owns one rule of its own and can
# never collide with the rail's assets rule.
PFS_PROBE_ASSETS := $(BUILD)/pfs_probe_assets

$(BUILD)/pfs_map/engine_state_probe.inc $(BUILD)/pfs_map/symbol_map.json: \
		allocator/substrate.toml vendor/probes/probe_pfs/game.toml \
		vendor/probes/probe_pfs/state.toml \
		vendor/probes/probe_pfs/probe_pfs/feature.toml | $(BUILD)
	$(PY) allocator/allocate.py --game vendor/probes/probe_pfs \
		--out $(BUILD)/pfs_map

$(PFS_PROBE_ASSETS)/pfs_flat.bin $(PFS_PROBE_ASSETS)/pfs_flat_row.bin: \
		tools/gen_platformer_stream_assets.py | $(BUILD)
	$(PY) tools/gen_platformer_stream_assets.py $(PFS_PROBE_ASSETS)

$(BUILD)/probe_pfs.sfc: vendor/probes/probe_pfs_stream.asm \
		engine/features/pfs_stream/pfs_stream.asm \
		$(BUILD)/pfs_map/engine_state_probe.inc \
		$(BUILD)/pfs_map/symbol_map.json \
		$(PFS_PROBE_ASSETS)/pfs_flat.bin \
		$(PFS_PROBE_ASSETS)/pfs_flat_row.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc | $(BUILD)
	$(PY) allocator/no_literals.py --map $(BUILD)/pfs_map/symbol_map.json \
		vendor/probes/probe_pfs_stream.asm \
		engine/features/pfs_stream/pfs_stream.asm
	$(CA65) -I $(BUILD)/pfs_map -I $(VROM) \
		-I engine/features/pfs_stream \
		--bin-include-dir $(PFS_PROBE_ASSETS) \
		-o $(BUILD)/probe_pfs.o vendor/probes/probe_pfs_stream.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/probe_pfs.o
	$(PY) tools/fix_checksum.py $@

probe-pfs: $(BUILD)/probe_pfs.sfc

# probe_objview: the OBJ viewer — a ladder of 32x32 4bpp OBJ frames rendered
# at true scale over a mid-gray backdrop, so sprite art can be judged in-ROM.
# Eight static frames plus one slot that cycles them (A advances it manually).
#
# CHR + palette are STAGED, not named in the .asm: the two variables below
# default to the committed placeholder blocks (numbered test frames,
# regenerated by `python3 tools/gen_objview_assets.py
# vendor/probes/probe_objview/assets`), and a build may swap in candidate art
# WITHOUT committing it:
#
#   make probe-objview PROBE_OBJVIEW_CHR=/path/candidate_chr.bin \
#                      PROBE_OBJVIEW_PAL=/path/candidate_pal.bin
#
# Layout contract for a candidate blob: 8 frames of 32x32 4bpp in the
# hardware's 16-tile-wide OBJ grid (frame i's top-left tile = (i/4)*64 +
# (i%4)*4; 4096 B), palette = 16 BGR555 words (index 0 transparent; 32 B) —
# the generator's docstring is the reference. In the `gates` run-list (unlike
# probe-colmap/probe-pfs) so the landing gate's derived census demands the
# image; it moves no pin and stays out of `probes`/`measure`.
PROBE_OBJVIEW_CHR ?= vendor/probes/probe_objview/assets/objview_chr.bin
PROBE_OBJVIEW_PAL ?= vendor/probes/probe_objview/assets/objview_pal.bin

$(BUILD)/objv_map/engine_state_probe.inc $(BUILD)/objv_map/symbol_map.json: \
		allocator/substrate.toml vendor/probes/probe_objview/game.toml \
		vendor/probes/probe_objview/state.toml \
		vendor/probes/probe_objview/probe_objview/feature.toml | $(BUILD)
	$(PY) allocator/allocate.py --game vendor/probes/probe_objview \
		--out $(BUILD)/objv_map

$(BUILD)/objview_assets/objview_chr.bin: $(PROBE_OBJVIEW_CHR) | $(BUILD)
	mkdir -p $(BUILD)/objview_assets
	cp $(PROBE_OBJVIEW_CHR) $@

$(BUILD)/objview_assets/objview_pal.bin: $(PROBE_OBJVIEW_PAL) | $(BUILD)
	mkdir -p $(BUILD)/objview_assets
	cp $(PROBE_OBJVIEW_PAL) $@

$(BUILD)/probe_objview.sfc: vendor/probes/probe_objview.asm \
		$(BUILD)/objv_map/engine_state_probe.inc \
		$(BUILD)/objv_map/symbol_map.json \
		$(BUILD)/objview_assets/objview_chr.bin \
		$(BUILD)/objview_assets/objview_pal.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc | $(BUILD)
	$(PY) allocator/no_literals.py --map $(BUILD)/objv_map/symbol_map.json \
		vendor/probes/probe_objview.asm
	$(CA65) -I $(BUILD)/objv_map -I $(VROM) \
		--bin-include-dir $(BUILD)/objview_assets \
		-o $(BUILD)/probe_objview.o vendor/probes/probe_objview.asm
	$(LD65) -C $(VROM)/lorom_64k.cfg -o $@ $(BUILD)/probe_objview.o
	$(PY) tools/fix_checksum.py $@

probe-objview: $(BUILD)/probe_objview.sfc

# probe_cpu: the DERIVED instrumented copy of the mini racing reference
# (see make_probe_cpu.py — measures the vendored reference scene).
#
# Its dependencies are VENDORED under vendor/probe_ref (frozen snapshot; see that
# directory's README): `inc/` is flat because ca65 resolves .include by
# basename off -I, while `assets/racing/` keeps its prefix because .incbin
# names that path literally and resolves it against --bin-include-dir.
# NOTE: vendor/probe_ref/lorom_512k.cfg is NOT vendor/rom/lorom_512k.cfg — the
# segment names and SRAM layout differ, and the probe needs this one.
PROBE_REF     := vendor/probe_ref
CPU_PROBE_INC := --bin-include-dir $(PROBE_REF) -I $(PROBE_REF)/inc
CPU_PROBE_CFG := $(PROBE_REF)/lorom_512k.cfg

vendor/probes/probe_cpu_ref.asm: vendor/probes/make_probe_cpu.py \
		$(PROBE_REF)/src/probe_scene_ref.asm
	$(PY) vendor/probes/make_probe_cpu.py

# probe_cpu: the plain instrumented reference — scenarios are driven live
# by the tests via MesenRunner input injection (there is no forced-input
# build variant; this target is the single source of truth for the recipe)
$(BUILD)/probe_cpu.sfc: vendor/probes/probe_cpu_ref.asm | $(BUILD)
	$(CA65) $(CPU_PROBE_INC) \
		-o $(BUILD)/probe_cpu.o vendor/probes/probe_cpu_ref.asm
	$(LD65) -C $(CPU_PROBE_CFG) -o $@ $(BUILD)/probe_cpu.o
	$(PY) -c "f=open('$@','r+b');f.seek(0x7FD7);f.write(b'\x09');f.close()"

$(BUILD)/probe_cpu_step.sfc: vendor/probes/probe_cpu_ref.asm | $(BUILD)
	$(CA65) $(CPU_PROBE_INC) -D CY_STEP=1 \
		-o $(BUILD)/probe_cpu_step.o vendor/probes/probe_cpu_ref.asm
	$(LD65) -C $(CPU_PROBE_CFG) -o $@ $(BUILD)/probe_cpu_step.o
	$(PY) -c "f=open('$@','r+b');f.seek(0x7FD7);f.write(b'\x09');f.close()"

probes: $(BUILD)/probe_vblank.sfc $(BUILD)/probe_cpu.sfc \
	$(BUILD)/probe_cpu_step.sfc

# ---- the collision toy: the ALLOCATOR must refuse this declaration --------
# (the gate's teeth deliverable 5)
#
# `make toy-bad` SUCCEEDS when the allocator refused for the right reason, and
# FAILS otherwise. That is the opposite of what this target did until 2026-07-29
# and the inversion is the point — read on before flipping it back.
#
# The refusal must be for the RIGHT REASON. A bare non-zero exit from the
# allocator is satisfied by any refusal at all — a SchemaError from a malformed
# declaration passes just as well as the collision this gate exists to prove.
# So the recipe greps the diagnostic, as tests/test_toy_boot.py has since
# the collision gate.
#
# WHY THE TARGET IS NOT ITSELF INVERTED ANY MORE. When it failed on every path,
# its exit status carried no information: with the collision DELETED from
# engine/toy_bad/pin_b, `make toy-bad` still exited 2, so `if make toy-bad;
# then error; fi` in CI, the documented `test $? -ne 0` check, and the `if make
# toy-bad; then fail; fi` in tools/setup.sh all reported "refused as designed"
# against an allocator with no teeth at all. Seven consumers, all blind.
#
# The obvious repair — keep failing, but exit 1 for the good case and 3 for the
# bad one, and have consumers check the code — CANNOT WORK: GNU make reports
# ANY recipe failure as its own exit 2 regardless of the code the recipe
# returned (verified: a recipe ending `exit 3` yields `make: *** Error 3` and
# `$? = 2`). Distinct recipe codes are invisible to every consumer of `make`.
#
# So the status has to be a plain success/failure verdict, which forces the
# polarity: success = "the allocator refused, correctly". The decisive property
# is what happens to a consumer nobody updates. Under the old polarity a missed
# consumer FAILS OPEN — it silently passes a toothless gate, which is exactly
# how this shipped. Under this one it FAILS LOUD: an un-updated `if make
# toy-bad; then error; fi` now reports the error on a healthy repo. Noisy beats
# silent for a gate whose entire job is to notice.
#
# TOY_BAD_SRC is overridable so tests can point the real recipe at a planted
# tree (a no-teeth copy, a malformed copy) without editing engine/toy_bad in
# the live working tree — see tests/test_make_gates.py.
TOY_BAD_SRC ?= engine/toy_bad

toy-bad:
	@mkdir -p $(BUILD)
	@$(PY) allocator/allocate.py --game $(TOY_BAD_SRC) --out $(BUILD)/bad \
	    2> $(BUILD)/toy_bad.err; st=$$?; \
	  cat $(BUILD)/toy_bad.err >&2; \
	  if [ $$st -eq 0 ]; then \
	    echo "toy-bad FAILED: the allocator ACCEPTED $(TOY_BAD_SRC) —"; \
	    echo "        the collision gate has no teeth"; exit 1; fi; \
	  grep -q "ALLOCATION FAILED" $(BUILD)/toy_bad.err || { \
	    echo "toy-bad FAILED: refused, but NOT with ALLOCATION FAILED — it"; \
	    echo "        fired for the wrong reason (see $(BUILD)/toy_bad.err)"; \
	    exit 1; }; \
	  grep -q "VRAM overlap" $(BUILD)/toy_bad.err || { \
	    echo "toy-bad FAILED: refused, but not on the VRAM overlap this toy"; \
	    echo "        declares (see $(BUILD)/toy_bad.err)"; exit 1; }; \
	  echo "toy-bad OK: allocator refused as designed (VRAM overlap) —"; \
	  echo "        collision gate intact"

# ---- split_v_fight: the seamless vertical split -----------
# The rail that debuts WINDOW DUAL-CAMERA. Its BG feature (split_v_bg) owns
# BG1+BG2+BG3 and points BOTH camera layers at ONE stage copy; its
# OBJ feature (split_v_obj) owns the two fighters and OBSEL.
SV      := game/split_v_fight
SV_MAP  := $(BUILD)/sv
SV_ASM  := $(SV)/main.asm $(wildcard $(SV)/scenes/*.asm) \
           $(wildcard engine/features/*/*.asm)

$(SV_MAP)/engine_state_globals.inc $(SV_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SV)/game.toml \
		$(SV)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SV) --features-dir engine/features \
		--out $(SV_MAP)

# The stage palette and the fighter CHR come from two art packs — under two
# DIFFERENT grants, only one of which is CC0; per-pack detail in NOTICE —
# vendored under vendor/art/split_v so a bare checkout builds; everything else
# the generator emits is authored. See its header for
# provenance and for why the vendored copies cannot drift silently.
SV_ASSETS := $(BUILD)/assets/sv_stage_chr.bin $(BUILD)/assets/sv_stage_map.bin \
             $(BUILD)/assets/sv_stage_pal.bin $(BUILD)/assets/sv_bevel_chr.bin \
             $(BUILD)/assets/sv_bevel_pal.bin $(BUILD)/assets/sv_knight_chr.bin \
             $(BUILD)/assets/sv_knight_pal_r.bin $(BUILD)/assets/sv_knight_pal_b.bin \
             $(BUILD)/assets/sv_hud_chr.bin $(BUILD)/assets/sv_anim.bin \
             $(BUILD)/assets/sv_anim_meta.bin

$(SV_ASSETS): tools/gen_split_v_assets.py $(wildcard vendor/art/split_v/*.bin) \
		vendor/art/camelot/arthurPendragon_.png vendor/fonts/unscii-8.hex \
		| $(BUILD)
	$(PY) tools/gen_split_v_assets.py $(BUILD)/assets

# ---- m7_dungeon assets ------------------------------------
# The rail's art, ahead of the rail. Everything is AUTHORED (a maze string, a
# palette, three procedural sprites) — nothing is read from a pack, so there is
# no reference fallback here and none is needed on a bare runner.
#
# What vendor/art/m7_dungeon holds instead is a committed reference OUTPUT, as
# an oracle: the generator shares no code with the program that produced those blobs and
# REFUSES to write anything that disagrees with them. It is therefore also a
# gate, not only a build step. See its header and that directory's README.
#
# No rail links these yet; the target exists so `make m7dg-assets` builds and
# checks them, and so the rail work item adds a prerequisite rather than a rule.
M7DG_ASSETS := $(BUILD)/assets/m7dg_map.bin $(BUILD)/assets/m7dg_pal.bin \
               $(BUILD)/assets/m7dg_tilemap.bin \
               $(BUILD)/assets/m7dg_flags.bin \
               $(BUILD)/assets/m7dg_hero_chr.bin \
               $(BUILD)/assets/m7dg_hero_pal.bin \
               $(BUILD)/assets/m7dg_enemy_chr.bin \
               $(BUILD)/assets/m7dg_enemy_pal.bin \
               $(BUILD)/assets/m7dg_win_chr.bin \
               $(BUILD)/assets/m7dg_win_pal.bin

$(M7DG_ASSETS): tools/gen_m7_dungeon_assets.py \
		$(wildcard vendor/art/m7_dungeon/ref_*) | $(BUILD)
	$(PY) tools/gen_m7_dungeon_assets.py $(BUILD)/assets

m7dg-assets: $(M7DG_ASSETS)

# --- TAD audio objects (split_v_fight) -------------------------------------
# Per-game for the same reason room's and shmup's are: the wrapper needs THIS
# game's emitted map for its allocator<->linker bridge asserts.
$(BUILD)/sv_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(SV_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(SV_MAP) -I vendor/tad -o $@ $<

$(BUILD)/sv_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

SV_INC := -I $(SV_MAP) -I $(VROM) -I $(SV) \
          -I engine/features/scene_mgr -I engine/features/input \
          -I engine/features/input2 -I engine/features/oam_sprites -I engine/features/fade \
          -I engine/features/split_v_bg -I engine/features/split_v_obj \
          -I vendor/tad -I assets/audio/export \
           -I engine/features/region -I engine/features/tick_scale

$(BUILD)/split_v_fight.sfc: $(SV_ASM) $(SV)/split_v.inc \
		$(SV_MAP)/engine_state_globals.inc $(SV_ASSETS) \
		$(BUILD)/sv_tad_wrapper.o $(BUILD)/sv_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_64k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SV_MAP)/symbol_map.json $(SV_ASM)
	$(CA65) $(SV_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/split_v_fight.o $(SV)/main.asm
	$(LD65) -C $(VROM)/lorom_64k.cfg -o $@ $(BUILD)/split_v_fight.o \
		$(BUILD)/sv_tad_wrapper.o $(BUILD)/sv_tad_data.o
	$(PY) tools/fix_checksum.py $@

split_v_fight: $(BUILD)/split_v_fight.sfc

# ---- m7_dungeon: the rotating Mode 7 floor ----------------
# The rail that debuts STATIC AFFINE Mode 7 (m7_affine, a global feature later
# rails reuse) over a one-DMA interleaved plane (m7dg_floor, scene-scoped).
# The floor renders and turns; sprites, physics and collision grow this same
# scene.
#
# No TAD objects here — `tad_rom` is not in this game's globals, so the link is
# one object.
M7DG      := game/m7_dungeon
M7DG_MAP  := $(BUILD)/m7dg
M7DG_ASM  := $(M7DG)/main.asm $(wildcard $(M7DG)/scenes/*.asm) \
             $(wildcard engine/features/*/*.asm)

$(M7DG_MAP)/engine_state_globals.inc $(M7DG_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(M7DG)/game.toml \
		$(M7DG)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(M7DG) --features-dir engine/features \
		--out $(M7DG_MAP)

# The 256-entry affine matrix table. m7_affine's asset, not the rail's, which is
# why it has its own generator and its own rule — waves 6 and 7 depend on this
# target, not on m7dg-assets.
$(BUILD)/assets/m7_affine_lut.bin: tools/gen_m7_affine_lut.py | $(BUILD)
	$(PY) tools/gen_m7_affine_lut.py $(BUILD)/assets

M7DG_INC := -I $(M7DG_MAP) -I $(VROM) -I $(M7DG) \
            -I engine/features/scene_mgr -I engine/features/input \
            -I engine/features/oam_sprites -I engine/features/fade \
            -I engine/features/m7_affine -I engine/features/m7_project \
            -I engine/features/m7dg_floor -I engine/features/m7dg_obj \
            -I engine/features/col_map \
            -I engine/features/region -I engine/features/tick_scale

$(BUILD)/m7dg_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(M7DG_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(M7DG_MAP) -I vendor/tad -o $@ $<

$(BUILD)/m7dg_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/m7_dungeon.sfc: $(M7DG_ASM) \
		$(M7DG_MAP)/engine_state_globals.inc \
		$(BUILD)/m7dg_tad_wrapper.o $(BUILD)/m7dg_tad_data.o \
		$(BUILD)/assets/m7dg_map.bin $(BUILD)/assets/m7dg_pal.bin \
		$(BUILD)/assets/m7dg_tilemap.bin $(BUILD)/assets/m7dg_flags.bin \
		$(BUILD)/assets/m7dg_hero_chr.bin $(BUILD)/assets/m7dg_hero_pal.bin \
		$(BUILD)/assets/m7dg_enemy_chr.bin $(BUILD)/assets/m7dg_enemy_pal.bin \
		$(BUILD)/assets/m7dg_win_chr.bin $(BUILD)/assets/m7dg_win_pal.bin \
		$(BUILD)/assets/m7_affine_lut.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(M7DG_MAP)/symbol_map.json $(M7DG_ASM)
	$(CA65) $(M7DG_INC) -I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/m7_dungeon.o $(M7DG)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/m7_dungeon.o \
		$(BUILD)/m7dg_tad_wrapper.o $(BUILD)/m7dg_tad_data.o
	$(PY) tools/fix_checksum.py $@

m7_dungeon: $(BUILD)/m7_dungeon.sfc

# --- the labelled twin: measurement scaffolding, never a shipping artifact ---
# Same sources, same linker config, `-g` on the assembler and `-Ln` on the
# linker. The `cmp` is the whole point: it proves the label file describes the
# binary that actually ships, so tools/measure_m7_project.py can put execution
# breakpoints on routines by NAME instead of on transcribed addresses. A twin
# that drifts from the shipped ROM fails here rather than measuring something
# else and reporting it as fact.
$(BUILD)/m7_dungeon.lbl: $(BUILD)/m7_dungeon.sfc
	$(CA65) $(M7DG_INC) --bin-include-dir $(BUILD)/assets -g \
		-o $(BUILD)/m7_dungeon_dbg.o $(M7DG)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -Ln $@ \
		-o $(BUILD)/m7_dungeon_dbg.sfc $(BUILD)/m7_dungeon_dbg.o
	$(PY) tools/fix_checksum.py $(BUILD)/m7_dungeon_dbg.sfc
	cmp $(BUILD)/m7_dungeon_dbg.sfc $(BUILD)/m7_dungeon.sfc

m7dg-labels: $(BUILD)/m7_dungeon.lbl

# The projection's measured per-frame cost (CLAUDE.md rule 1: measure, never
# estimate). Not part of `make measure`'s pinned budgets — it is a reported
# figure, and the pins it is compared against are read from substrate.toml.
m7dg-measure: $(BUILD)/m7_dungeon.lbl
	$(PY) tools/measure_m7_project.py

# The GAME's measured per-frame cost — collision, patrol, contact, and the rest
# of the tick's routines. Same discipline and the same label twin as above; the
# two together account for the whole tick.
m7dg-measure-logic: $(BUILD)/m7_dungeon.lbl
	$(PY) tools/measure_m7dg_logic.py

# ---- mode7_explore assets ---------------------------------
# The rail's world, ahead of the rail. Everything is AUTHORED — a height field,
# eleven hand-drawn 8x8 textures, a spawn clearing and a demo house — so there
# is no reference fallback here and none is needed on a bare runner. The generator
# was verified byte-identical to independently-produced committed blobs (a different
# program, on a different run) when it landed; it also emits m7x_world.inc, the
# EQUATES the rail's asm binds against, so the world's geometry has one author.
M7X_ASSETS := $(BUILD)/assets/m7x_map.bin $(BUILD)/assets/m7x_seed.bin \
              $(BUILD)/assets/m7x_pal.bin $(BUILD)/assets/m7x_terr.bin \
              $(BUILD)/assets/m7x_obj_chr.bin $(BUILD)/assets/m7x_obj_pal.bin \
              $(BUILD)/assets/m7x_town_chr.bin $(BUILD)/assets/m7x_town_pal.bin \
              $(BUILD)/assets/m7x_world.inc

$(M7X_ASSETS): tools/gen_mode7_explore_assets.py | $(BUILD)
	$(PY) tools/gen_mode7_explore_assets.py $(BUILD)/assets

m7x-assets: $(M7X_ASSETS)

# ---- mode7_explore: the streaming Mode 7 overworld --------
# 512x512 tiles — sixteen times what the Mode 7 window holds — walked on a tile
# grid by an avatar pinned at the affine pivot. The rail reuses m7_affine (at
# heading 0: the identity matrix, so it never rotates), mode7_stream (bound to
# THIS rail's blob through the streamer's binding contract) and col_map (bound to the same
# blob, so what you see and what blocks you are one table).
#
# No TAD objects — `tad_rom` is not in this game's globals, so the link is one
# object.
M7X      := game/mode7_explore
M7X_MAP  := $(BUILD)/m7x
M7X_ASM  := $(M7X)/main.asm $(wildcard $(M7X)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)

$(M7X_MAP)/engine_state_globals.inc $(M7X_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(M7X)/game.toml \
		$(M7X)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(M7X) --features-dir engine/features \
		--out $(M7X_MAP)

# -I every feature dir whose asm this composition includes, PLUS $(M7X_MAP) for
# the emitted maps, $(VROM) for the header/init/reset and $(M7X) for the scene.
# m7x_world.inc is emitted into $(BUILD)/assets, so that dir is on the include
# path too — it is the one generated .inc that is not a map.
M7X_INC := -I $(M7X_MAP) -I $(VROM) -I $(M7X) -I $(BUILD)/assets \
           -I engine/features/scene_mgr -I engine/features/input \
           -I engine/features/oam_sprites -I engine/features/fade \
           -I engine/features/m7_affine -I engine/features/mode7_stream \
           -I engine/features/col_map -I engine/features/m7x_floor \
           -I engine/features/m7x_obj -I engine/features/m7x_logic \
           -I engine/features/m7x_town -I engine/features/mosaic \
           -I engine/features/region -I engine/features/tick_scale

$(BUILD)/m7x_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(M7X_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(M7X_MAP) -I vendor/tad -o $@ $<

$(BUILD)/m7x_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/mode7_explore.sfc: $(M7X_ASM) \
		$(M7X_MAP)/engine_state_globals.inc \
		$(M7X_ASSETS) $(BUILD)/assets/m7_affine_lut.bin \
		$(BUILD)/m7x_tad_wrapper.o $(BUILD)/m7x_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(M7X_MAP)/symbol_map.json $(M7X_ASM)
	$(CA65) $(M7X_INC) -I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/mode7_explore.o $(M7X)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/mode7_explore.o \
		$(BUILD)/m7x_tad_wrapper.o $(BUILD)/m7x_tad_data.o
	$(PY) tools/fix_checksum.py $@

mode7_explore: $(BUILD)/mode7_explore.sfc

# ---- platformer_stream assets -----------------------------
# THREE SOURCES, one staging directory, and the split is deliberate.
#
#   GENERATED — the level, twice (column- and row-major), the world-space
#     collision blob, col_map's flag LUT, the dusk COLDATA ramp and the
#     geometry .inc the rail assembles against. Pure integer code, no image
#     input, byte-identical on every run. Its correctness is a byte
#     comparison against independently-produced committed fixtures
#     (tests/test_platformer_stream_assets.py, oracle-gated).
#
#   VENDORED — the 25-tile BG CHR and its 16-word palette. They are quantized
#     from a Four Seasons tileset image that is in neither reference, so there is
#     nothing to regenerate from; vendor/art/platformer_stream/README.md
#     carries the provenance. Staged under this rail's claim names so the
#     .incbin sites read like every other blob's.
#
# SHARED — the hero. The platformer rail already vendored the source PNGs at
#     vendor/art/dungeon_sprites/ and gen_platformer_assets.py already converts
#     them; this rail takes the hero HALF of that 64-tile OBJ sheet (tiles
#     0..31 = 1,024 B) rather than vendoring a second copy of the same art.
#     The slice is 1,024 B off the front because the sheet is laid out
#     hero-then-ghost, which that generator's header states and its
#     PLF_HERO_TILE = 0 / PLF_GHOST_TILE = 32 equates fix.
PFS_ASSETS := $(BUILD)/assets/pfs_flat.bin $(BUILD)/assets/pfs_flat_row.bin \
              $(BUILD)/assets/pfs_col.bin $(BUILD)/assets/pfs_flags.bin \
              $(BUILD)/assets/pfs_grad.bin $(BUILD)/assets/pfs_world.inc \
              $(BUILD)/assets/pfs_chr.bin $(BUILD)/assets/pfs_pal.bin \
              $(BUILD)/assets/pfs_hero_chr.bin $(BUILD)/assets/pfs_hero_pal.bin

# NAMED prerequisites, not $(wildcard ...) — the SH2 rule below records why:
# a wildcard prerequisite evaporates with the files it matches, so a deleted
# vendored blob would leave the staged copy looking up to date forever.
$(PFS_ASSETS): tools/gen_platformer_stream_assets.py \
		vendor/art/platformer_stream/ref_level_chr.bin \
		vendor/art/platformer_stream/ref_level_pal.bin \
		$(BUILD)/assets/plf_obj_chr.bin $(BUILD)/assets/plf_hero_pal.bin \
		| $(BUILD)
	$(PY) tools/gen_platformer_stream_assets.py $(BUILD)/assets
	cp vendor/art/platformer_stream/ref_level_chr.bin \
	   $(BUILD)/assets/pfs_chr.bin
	cp vendor/art/platformer_stream/ref_level_pal.bin \
	   $(BUILD)/assets/pfs_pal.bin
	head -c 1024 $(BUILD)/assets/plf_obj_chr.bin \
	   > $(BUILD)/assets/pfs_hero_chr.bin
	cp $(BUILD)/assets/plf_hero_pal.bin $(BUILD)/assets/pfs_hero_pal.bin

pfs-assets: $(PFS_ASSETS)

# ---- platformer_stream: the two-axis streaming platformer --
# A side-view level four screens wide AND tall, streamed over a 64x64 BG1 ring.
# ONE SCENE — the rail has no title screen by design, so it boots straight into
# gameplay — a title screen would add a scene edge this rail does not teach.
#
# COMPLETE: the ring is armed at scene enter and SLIDES on both axes as the
# follow camera pans, through `pfs_stream`'s staging kernel and its VBlank
# drain in `sm_nmi_hook`.
#
# No TAD objects — `tad_rom` is not in this game's globals, so the link is one
# object (mode7_explore's shape).
PFS      := game/platformer_stream
PFS_MAP  := $(BUILD)/pfs
PFS_ASM  := $(PFS)/main.asm $(wildcard $(PFS)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)

$(PFS_MAP)/engine_state_globals.inc $(PFS_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(PFS)/game.toml \
		$(PFS)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(PFS) --features-dir engine/features \
		--out $(PFS_MAP)

# -I every feature dir whose asm this composition includes, PLUS $(PFS_MAP) for
# the emitted maps, $(VROM) for the header/init/reset and $(PFS) for the scene.
# pfs_world.inc is emitted into $(BUILD)/assets, so that dir is on the include
# path too — it is the one generated .inc that is not a map.
PFS_INC := -I $(PFS_MAP) -I $(VROM) -I $(PFS) -I $(BUILD)/assets \
           -I engine/features/scene_mgr -I engine/features/input \
           -I engine/features/oam_sprites -I engine/features/fade \
           -I engine/features/pfs_bg -I engine/features/pfs_stream \
           -I engine/features/pfs_logic \
           -I engine/features/col_map -I engine/features/rgb_gradient \
           -I engine/features/region -I engine/features/tick_scale

$(BUILD)/pfs_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(PFS_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(PFS_MAP) -I vendor/tad -o $@ $<

$(BUILD)/pfs_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/platformer_stream.sfc: $(PFS_ASM) \
		$(PFS_MAP)/engine_state_globals.inc $(PFS_ASSETS) \
		$(BUILD)/pfs_tad_wrapper.o $(BUILD)/pfs_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(PFS_MAP)/symbol_map.json $(PFS_ASM)
	$(CA65) $(PFS_INC) -I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/platformer_stream.o $(PFS)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/platformer_stream.o \
		$(BUILD)/pfs_tad_wrapper.o $(BUILD)/pfs_tad_data.o
	$(PY) tools/fix_checksum.py $@

platformer_stream: $(BUILD)/platformer_stream.sfc

# ---- scroller: the BG pipeline alone --------------
# A green checkerboard on BG1, the d-pad scrolling it in all four directions,
# and a red sprite pinned at screen centre so the world appears to slide
# beneath it.
#
# ONE SCENE, no edges — this rail needs no scene machine at all. The
# smallest rail in the tree: four blobs totalling 160 B, two tiles, one sprite.
#
# NO TILEMAP BLOB, which is the point. The 32x32 map is BUILT at scene enter by
# scroller_bg's `(col ^ row) & 1` loop, because that loop is what the rail
# teaches (scroller_rom/feature.toml carries the argument).
#
# No TAD objects — `tad_rom` is not in this game's globals, so the link is one
# object (platformer_stream's shape).
SCR      := game/scroller
SCR_MAP  := $(BUILD)/scr
SCR_ASM  := $(SCR)/main.asm $(wildcard $(SCR)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)

SCR_ASSETS := $(BUILD)/assets/scr_bg_chr.bin $(BUILD)/assets/scr_bg_pal.bin \
              $(BUILD)/assets/scr_obj_chr.bin $(BUILD)/assets/scr_obj_pal.bin

$(SCR_ASSETS): tools/gen_scroller_assets.py | $(BUILD)
	$(PY) tools/gen_scroller_assets.py $(BUILD)/assets

$(SCR_MAP)/engine_state_globals.inc $(SCR_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SCR)/game.toml \
		$(SCR)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SCR) --features-dir engine/features \
		--out $(SCR_MAP)

# -I every feature dir whose asm this composition includes, PLUS $(SCR_MAP) for
# the emitted maps, $(VROM) for the header/init/reset and $(SCR) for the scene
# and scroller.inc.
SCR_INC := -I $(SCR_MAP) -I $(VROM) -I $(SCR) \
           -I engine/features/scene_mgr -I engine/features/input \
           -I engine/features/oam_sprites -I engine/features/fade \
           -I engine/features/region -I engine/features/tick_scale \
           -I engine/features/scroller_bg -I engine/features/scroller_obj

$(BUILD)/scroller.sfc: $(SCR_ASM) $(SCR)/scroller.inc \
		$(SCR_MAP)/engine_state_globals.inc $(SCR_ASSETS) \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SCR_MAP)/symbol_map.json $(SCR_ASM)
	$(CA65) $(SCR_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/scroller.o $(SCR)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/scroller.o
	$(PY) tools/fix_checksum.py $@

scroller: $(BUILD)/scroller.sfc

# ---- scroller-tb: the PROTOTYPE TIMEBASE variants (docs/96 §4) ------------
# Five `-D SF_TICK=n` builds of the SAME source, plus a control arm with no
# define that must come out byte-identical to `build/scroller.sfc`. The
# default rail is untouched: with no define the guards are absent and the
# image holds e45-era md5 f34ae672bc8b98e034172ba1e28acbbf.
#
# NOT a gate and not in `gates` — these are research images. What they are
# for is `tools/rate_oracle.py` (does the scheme reach parity),
# `tools/measure_tb_cost.py` (what it costs) and `tools/tb_picture_diff.py`
# (did the NTSC picture move — it must not).
scroller-tb: $(BUILD)/scroller.sfc
	@bash tools/build_scroller_tb.sh

# What each candidate COSTS, per region, on the shipping variant images.
tb-measure: scroller-tb
	$(PY) tools/measure_tb_cost.py

# Does the NTSC picture move? It must not. Rendered pixels, absolute frames.
tb-picture: scroller-tb
	$(PY) tools/tb_picture_diff.py $(BUILD)/scroller.sfc \
	    $(BUILD)/scroller_tb_lump.sfc $(BUILD)/scroller_tb_accum6_5.sfc \
	    $(BUILD)/scroller_tb_accum.sfc $(BUILD)/scroller_tb_intscale.sfc \
	    $(BUILD)/scroller_tb_intup.sfc

# The rate oracle on the four motion classes, both regions.
rate-oracle:
	$(PY) tools/rate_oracle.py scroller racer brawler platformer --halves

# ---- camera_follow: the camera/world-space split --
# A red player moved with the d-pad through a 512x448 world over a repeating
# checkerboard; the camera centres the player and CLAMPS at the world edges,
# where the player walks toward the screen edge instead.
#
# ONE SCENE, no edges — this rail needs no scene machine at all. The same
# blob set as scroller (four blobs, 160 B, no tilemap — the 32x32 map is
# BUILT at scene enter, and here the 256 px map repeating under a 512x448
# world is itself the rail's third lesson).
#
# No TAD objects — `tad_rom` is not in this game's globals, so the link is
# one object (scroller's shape).
CF       := game/camera_follow
CF_MAP   := $(BUILD)/cf
CF_ASM   := $(CF)/main.asm $(wildcard $(CF)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)

CF_ASSETS := $(BUILD)/assets/cf_bg_chr.bin $(BUILD)/assets/cf_bg_pal.bin \
             $(BUILD)/assets/cf_obj_chr.bin $(BUILD)/assets/cf_obj_pal.bin

$(CF_ASSETS): tools/gen_cf_assets.py | $(BUILD)
	$(PY) tools/gen_cf_assets.py $(BUILD)/assets

$(CF_MAP)/engine_state_globals.inc $(CF_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(CF)/game.toml \
		$(CF)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(CF) --features-dir engine/features \
		--out $(CF_MAP)

# -I every feature dir whose asm this composition includes, PLUS $(CF_MAP) for
# the emitted maps, $(VROM) for the header/init/reset and $(CF) for the scene
# and cf.inc.
CF_INC := -I $(CF_MAP) -I $(VROM) -I $(CF) \
          -I engine/features/scene_mgr -I engine/features/input \
          -I engine/features/oam_sprites -I engine/features/fade \
          -I engine/features/region -I engine/features/tick_scale \
          -I engine/features/cf_bg -I engine/features/cf_obj

$(BUILD)/cf_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(CF_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(CF_MAP) -I vendor/tad -o $@ $<

$(BUILD)/cf_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/camera_follow.sfc: $(CF_ASM) $(CF)/cf.inc \
		$(CF_MAP)/engine_state_globals.inc $(CF_ASSETS) \
		$(BUILD)/cf_tad_wrapper.o $(BUILD)/cf_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(CF_MAP)/symbol_map.json $(CF_ASM)
	$(CA65) $(CF_INC) -I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/camera_follow.o $(CF)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/camera_follow.o \
		$(BUILD)/cf_tad_wrapper.o $(BUILD)/cf_tad_data.o
	$(PY) tools/fix_checksum.py $@

camera_follow: $(BUILD)/camera_follow.sfc

# ---- lakeside: a sub-screen water layer, half-added ----
# BG1 carries a lakeshore world in tile art, BG2 a drifting water surface
# designated to the SUB screen, BG3 carries text. The blender adds the surface
# to the main screen at half intensity, so the lake bed shows THROUGH the
# water where the two overlap and at full intensity where the surface has no
# pixel.
#
# THE FIRST CONSUMER OF THE SCREEN/BLEND VOCABULARY (docs/99). Three features
# compose TM/TS/CGWSEL/CGADSUB without any of them claiming a port:
# `lake_bg` designates bg1 and bg3 to the main screen, `water` designates bg2
# to the sub screen and declares the blend, and `bg_text` composes untouched.
#
# TWO SCENES, and both compose the vocabulary — `title` carries `blend_off`,
# whose whole content is the blender's off state, so the return edge disarms
# what the lake armed and the allocator's per-edge hygiene check reports zero
# warnings.
#
# No TAD objects — `tad_rom` is not in this game's globals, so the link is
# one object (scroller's shape).
LKS      := game/lakeside
LKS_MAP  := $(BUILD)/lks
LKS_ASM  := $(LKS)/main.asm $(wildcard $(LKS)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)

LKS_ASSETS := $(BUILD)/assets/lk_chr.bin $(BUILD)/assets/lk_map.bin \
              $(BUILD)/assets/lk_pal.bin $(BUILD)/assets/wat_chr.bin \
              $(BUILD)/assets/wat_map.bin $(BUILD)/assets/wat_pal.bin \
              $(BUILD)/assets/surf_chr.bin $(BUILD)/assets/lk_art.inc

$(LKS_ASSETS): tools/gen_lakeside_assets.py | $(BUILD)
	$(PY) tools/gen_lakeside_assets.py $(BUILD)/assets

$(LKS_MAP)/engine_state_globals.inc $(LKS_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(LKS)/game.toml \
		$(LKS)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(LKS) --features-dir engine/features \
		--out $(LKS_MAP)

# -I every feature dir whose asm this composition includes, PLUS $(LKS_MAP)
# for the emitted maps, $(VROM) for the header/init/reset and $(LKS) for the
# scenes and lakeside.inc.
# ...and -I $(BUILD)/assets for lk_art.inc, the generated LAYOUT the surface's
# highlight loop indexes (the blobs themselves come in through
# --bin-include-dir, which .incbin uses and .include does not).
LKS_INC := -I $(LKS_MAP) -I $(VROM) -I $(LKS) -I $(BUILD)/assets \
           -I engine/features/scene_mgr -I engine/features/input \
           -I engine/features/fade -I engine/features/bg_text \
           -I engine/features/region -I engine/features/tick_scale \
           -I engine/features/lake_bg -I engine/features/water

$(BUILD)/lks_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(LKS_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(LKS_MAP) -I vendor/tad -o $@ $<

$(BUILD)/lks_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/lakeside.sfc: $(LKS_ASM) $(LKS)/lakeside.inc \
		$(LKS_MAP)/engine_state_globals.inc $(LKS_ASSETS) \
		$(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg \
		$(BUILD)/lks_tad_wrapper.o $(BUILD)/lks_tad_data.o | $(BUILD)
	$(PY) allocator/no_literals.py --map $(LKS_MAP)/symbol_map.json $(LKS_ASM)
	$(CA65) $(LKS_INC) -I vendor/tad -I assets/audio/export --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/lakeside.o $(LKS)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/lakeside.o \
		$(BUILD)/lks_tad_wrapper.o $(BUILD)/lks_tad_data.o
	$(PY) tools/fix_checksum.py $@

lakeside: $(BUILD)/lakeside.sfc
# ---- aurora: an end-credits sky, drawn WITHOUT A PALETTE ----------------
# BG1 is 8bpp read as DIRECT COLOUR, so its pixel IS its colour and it
# consults no CGRAM word at all; the tilemap entry's palette field supplies
# the low bit of each channel, which makes that field a live PER-TILE COLOUR
# CONTROL and is the whole animation. The FIRST mode-3 rail here — direct
# colour needs an 8bpp layer, mode 7 has no second one, and mode 4's 2bpp bg2
# cannot hold the hills, the cliff, the stars and a nine-step ink ramp.
AUR      := game/aurora
AUR_MAP  := $(BUILD)/aur
AUR_ASM  := $(AUR)/main.asm $(wildcard $(AUR)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)

# EVERY blob the generator emits, because a blob the recipe .incbin's and this
# list omits is a stale artifact waiting to happen.
AUR_ASSETS := $(BUILD)/assets/aur_chr1.bin $(BUILD)/assets/aur_chr2.bin \
              $(BUILD)/assets/aur_map1.bin $(BUILD)/assets/aur_map2.bin \
              $(BUILD)/assets/aur_pal.bin $(BUILD)/assets/aur_obj.bin \
              $(BUILD)/assets/aur_hue.bin $(BUILD)/assets/aur_write.bin \
              $(BUILD)/assets/aur_rate.bin \
              $(BUILD)/assets/aur_art.inc

$(AUR_ASSETS): tools/gen_aurora_assets.py tools/write_on.py \
		vendor/art/the_end/the_end_traced_strokes.svg | $(BUILD)
	$(PY) tools/gen_aurora_assets.py $(BUILD)/assets

$(AUR_MAP)/engine_state_globals.inc $(AUR_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(AUR)/game.toml \
		$(AUR)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(AUR) --features-dir engine/features \
		--out $(AUR_MAP)

AUR_INC := -I $(AUR_MAP) -I $(VROM) -I $(AUR) -I $(BUILD)/assets \
           -I engine/features/scene_mgr -I engine/features/input \
           -I engine/features/fade -I engine/features/region \
           -I engine/features/tick_scale -I engine/features/oam_sprites \
           -I engine/features/aur_bg -I engine/features/aur_obj \
           -I engine/features/aur_hue -I engine/features/aur_write \
           -I engine/features/aur_pres

$(BUILD)/aurora.sfc: $(AUR_ASM) $(AUR)/aurora.inc \
		$(AUR_MAP)/engine_state_globals.inc $(AUR_ASSETS) \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(AUR_MAP)/symbol_map.json $(AUR_ASM)
	$(CA65) $(AUR_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/aurora.o $(AUR)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/aurora.o
	$(PY) tools/fix_checksum.py $@

aurora: $(BUILD)/aurora.sfc

# ---- heathaze: heat shimmer as a per-scanline displacement ----
# BG1 carries a desert road under a mesa ridge; below the horizon an HDMA
# channel writes a different BG1HOFS on EVERY SCANLINE, so the lower layer
# bends while the sky above the band stays still. The warp is a TABLE, not
# artwork: hz_rom holds 32 complete HDMA tables at a 256 B stride, and the
# whole per-frame cost is one 8-bit store to the channel's A1T high byte.
#
# TWO SCENES, and the second is the hygiene lesson generalised off the
# blender: `desert` drives BG1HOFS per scanline, so `title` composes
# `hz_flat` — that port's `blend_off` — or it inherits the last scanline's
# displacement.
#
# No TAD objects — `tad_rom` is not in this game's globals, so the link is
# one object (scroller's shape).
HZS      := game/heathaze
HZS_MAP  := $(BUILD)/hz
HZS_ASM  := $(HZS)/main.asm $(wildcard $(HZS)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)

# EVERY blob the generator emits. Stage 2 added three and did not add them
# here; the recipe still .incbin'd them, so the ROM contained them but `make`
# did not know they were inputs — editing that art reported "Nothing to be
# done" while the binary kept the old layer. Stage 2 is gone and so are those
# three, but the lesson is the reason this comment stays: a blob the recipe
# reads and this list omits is a stale artifact waiting to happen.
HZS_ASSETS := $(BUILD)/assets/hz_chr.bin $(BUILD)/assets/hz_map.bin \
              $(BUILD)/assets/hz_pal.bin $(BUILD)/assets/hz_warp.bin \
              $(BUILD)/assets/hz_hwarp.bin \
              $(BUILD)/assets/hz_art.inc

$(HZS_ASSETS): tools/gen_haze_assets.py | $(BUILD)
	$(PY) tools/gen_haze_assets.py $(BUILD)/assets

$(HZS_MAP)/engine_state_globals.inc $(HZS_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(HZS)/game.toml \
		$(HZS)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(HZS) --features-dir engine/features \
		--out $(HZS_MAP)

HZS_INC := -I $(HZS_MAP) -I $(VROM) -I $(HZS) -I $(BUILD)/assets \
           -I engine/features/scene_mgr -I engine/features/input \
           -I engine/features/fade -I engine/features/bg_text \
           -I engine/features/region -I engine/features/tick_scale \
           -I engine/features/hz_bg -I engine/features/haze

$(BUILD)/hzs_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(HZS_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(HZS_MAP) -I vendor/tad -o $@ $<

$(BUILD)/hzs_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/heathaze.sfc: $(HZS_ASM) $(HZS)/heathaze.inc \
		$(HZS_MAP)/engine_state_globals.inc $(HZS_ASSETS) \
		$(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg \
		$(BUILD)/hzs_tad_wrapper.o $(BUILD)/hzs_tad_data.o | $(BUILD)
	$(PY) allocator/no_literals.py --map $(HZS_MAP)/symbol_map.json $(HZS_ASM)
	$(CA65) $(HZS_INC) -I vendor/tad -I assets/audio/export --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/heathaze.o $(HZS)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/heathaze.o \
		$(BUILD)/hzs_tad_wrapper.o $(BUILD)/hzs_tad_data.o
	$(PY) tools/fix_checksum.py $@

heathaze: $(BUILD)/heathaze.sfc
# ---- smelter: per-column scroll out of BG3's tilemap, for no channel ----
# Four steel plates over a cavern of molten metal, and every 8-pixel column
# scrolling on its own. In modes 2, 4 and 6 the PPU reads BG3's map entries as
# per-column scroll offsets instead of as tiles, so the displacement rides the
# tilemap fetch a layer already pays for: ZERO HDMA channels, zero cycles
# during active display, and one 64 B VBlank transfer a frame whatever the
# columns are doing.
#
# TWO SCENES, TWO DECLARED MODES, ONE SET OF ART. `title` is mode 1 with text
# on BG3; `works` is mode 2 with the offset table on BG3. BG1 and BG2 are 4bpp
# in both, so `smt_bg` is global and changes nothing across the edge — what
# changes is what BG3 MEANS, which is the rail's hygiene lesson.
#
# No TAD objects -- `tad_rom` is not in this game's globals, so the link is
# one object (scroller's shape).
SMT      := game/smelter
SMT_MAP  := $(BUILD)/smt
SMT_ASM  := $(SMT)/main.asm $(wildcard $(SMT)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)

# EVERY blob the generator emits, because a blob the recipe .incbin's and this
# list omits is a stale artifact waiting to happen: `make` would report
# "Nothing to be done" while the binary kept the old table.
SMT_ASSETS := $(BUILD)/assets/smt_chr.bin $(BUILD)/assets/smt_pmap.bin \
              $(BUILD)/assets/smt_mmap.bin $(BUILD)/assets/smt_pal.bin \
              $(BUILD)/assets/smt_hrow.bin $(BUILD)/assets/smt_col.bin \
              $(BUILD)/assets/smt_obj.bin $(BUILD)/assets/smt_obj_pal.bin \
              $(BUILD)/assets/smt_anim.bin \
              $(BUILD)/assets/smt_art.inc

$(SMT_ASSETS): tools/gen_smelter_assets.py \
		vendor/art/camelot/arthurPendragon_.png | $(BUILD)
	$(PY) tools/gen_smelter_assets.py $(BUILD)/assets

$(SMT_MAP)/engine_state_globals.inc $(SMT_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SMT)/game.toml \
		$(SMT)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SMT) --features-dir engine/features \
		--out $(SMT_MAP)

SMT_INC := -I $(SMT_MAP) -I $(VROM) -I $(SMT) -I $(BUILD)/assets \
           -I engine/features/scene_mgr -I engine/features/input \
           -I engine/features/fade -I engine/features/bg_text \
           -I engine/features/region -I engine/features/tick_scale \
           -I engine/features/smt_bg -I engine/features/smt_opt \
           -I engine/features/smt_obj -I engine/features/oam_sprites \
           -I engine/features/mosaic

$(BUILD)/smt_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(SMT_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(SMT_MAP) -I vendor/tad -o $@ $<

$(BUILD)/smt_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/smelter.sfc: $(SMT_ASM) $(SMT)/smelter.inc \
		$(SMT_MAP)/engine_state_globals.inc $(SMT_ASSETS) \
		$(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg \
		$(BUILD)/smt_tad_wrapper.o $(BUILD)/smt_tad_data.o | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SMT_MAP)/symbol_map.json $(SMT_ASM)
	$(CA65) $(SMT_INC) -I vendor/tad -I assets/audio/export --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/smelter.o $(SMT)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/smelter.o \
		$(BUILD)/smt_tad_wrapper.o $(BUILD)/smt_tad_data.o
	$(PY) tools/fix_checksum.py $@

smelter: $(BUILD)/smelter.sfc
# ---- mill: mode 4's ONE offset word a column, and bit 15 picks its axis --
# A machine hall: pistons pumping vertically and tread belts running sideways,
# every one of them driven by the SAME 32-word row. Modes 2 and 6 fetch a word
# for each axis inside a column's group, so the axis is not a choice; mode 4
# fetches one word and reads BIT 15. So this rail shows the half smelter
# cannot: one row, two axes, for the same zero HDMA channels and the same 64 B
# a frame.
#
# The two layers are also at DIFFERENT DEPTHS — mode 4 renders bg1 8bpp and
# bg2 2bpp — so the CHR is two claims at 64 and 16 bytes a tile and the
# allocator's O9 joins each to the mode.
#
# One scene, no TAD objects, so the link is one object (scroller's shape).
MIL      := game/mill
MIL_MAP  := $(BUILD)/mil
MIL_ASM  := $(MIL)/main.asm $(wildcard $(MIL)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)

# EVERY blob the generator emits, because a blob the recipe .incbin's and this
# list omits is a stale artifact waiting to happen.
MIL_ASSETS := $(BUILD)/assets/mil_chr1.bin $(BUILD)/assets/mil_chr2.bin \
              $(BUILD)/assets/mil_map1.bin $(BUILD)/assets/mil_map2.bin \
              $(BUILD)/assets/mil_pal.bin $(BUILD)/assets/mil_row.bin \
              $(BUILD)/assets/mil_ripple.bin $(BUILD)/assets/mil_art.inc

$(MIL_ASSETS): tools/gen_mill_assets.py | $(BUILD)
	$(PY) tools/gen_mill_assets.py $(BUILD)/assets

$(MIL_MAP)/engine_state_globals.inc $(MIL_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(MIL)/game.toml \
		$(MIL)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(MIL) --features-dir engine/features \
		--out $(MIL_MAP)

MIL_INC := -I $(MIL_MAP) -I $(VROM) -I $(MIL) -I $(BUILD)/assets \
           -I engine/features/scene_mgr -I engine/features/input \
           -I engine/features/fade -I engine/features/region \
           -I engine/features/tick_scale \
           -I engine/features/mil_bg -I engine/features/mil_opt \
           -I engine/features/mil_obj -I engine/features/oam_sprites \
           -I engine/features/mil_tint \
           -I engine/features/mil_band

$(BUILD)/mil_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(MIL_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(MIL_MAP) -I vendor/tad -o $@ $<

$(BUILD)/mil_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/mill.sfc: $(MIL_ASM) $(MIL)/mill.inc \
		$(MIL_MAP)/engine_state_globals.inc $(MIL_ASSETS) \
		$(BUILD)/mil_tad_wrapper.o $(BUILD)/mil_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(MIL_MAP)/symbol_map.json $(MIL_ASM)
	$(CA65) $(MIL_INC) -I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/mill.o $(MIL)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/mill.o \
		$(BUILD)/mil_tad_wrapper.o $(BUILD)/mil_tad_data.o
	$(PY) tools/fix_checksum.py $@

mill: $(BUILD)/mill.sfc

# ---- mill-direct: the same rail with BG1 read as DIRECT COLOUR ------------
# A VARIANT image, not a rail (no game/mill_direct/): same main.asm, same
# scenes, same features, same geometry. What differs is ONE DECLARATION —
# `direct_color = true` on the video claim, which composes CGWSEL bit 0 — and
# the BG1 art that declaration changes the meaning of.
#
# It needs its OWN allocator run, which is the one thing no other variant in
# this tree needs, so the script derives a manifest from game/mill/game.toml
# by a guarded one-token substitution rather than carrying a second copy of it.
# tools/build_mill_direct.sh is where all of that is written down.
mill-direct: $(BUILD)/mill.sfc $(MIL_ASSETS) \
		$(MIL_MAP)/engine_state_globals.inc \
		$(BUILD)/mil_tad_wrapper.o $(BUILD)/mil_tad_data.o
	bash tools/build_mill_direct.sh

# ---- maze: col_map against a hand-built map -------
# A red player walks a grey walled room (border + two interior walls) with
# the canonical per-axis move-check: tentative position, probe, keep the axis
# only if clear — slide, never stick, never tunnel.
#
# ONE SCENE, no edges. The load-bearing blob is mz_room: a 32x32 byte tile-id
# map that maze_bg RENDERS to the BG1 tilemap at enter AND col_map binds as
# its world, so the walls drawn and the walls probed are one byte
# (maze_rom/feature.toml carries the argument).
#
# No TAD objects — `tad_rom` is not in this game's globals, so the link is
# one object (scroller's shape).
MZE      := game/maze
MZE_MAP  := $(BUILD)/maze
MZE_ASM  := $(MZE)/main.asm $(wildcard $(MZE)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)

MZE_ASSETS := $(BUILD)/assets/mz_room.bin $(BUILD)/assets/mz_flags.bin \
              $(BUILD)/assets/mz_bg_chr.bin $(BUILD)/assets/mz_bg_pal.bin \
              $(BUILD)/assets/mz_obj_chr.bin $(BUILD)/assets/mz_obj_pal.bin

$(MZE_ASSETS): tools/gen_maze_assets.py | $(BUILD)
	$(PY) tools/gen_maze_assets.py $(BUILD)/assets

$(MZE_MAP)/engine_state_globals.inc $(MZE_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(MZE)/game.toml \
		$(MZE)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(MZE) --features-dir engine/features \
		--out $(MZE_MAP)

# -I every feature dir whose asm this composition includes, PLUS $(MZE_MAP)
# for the emitted maps, $(VROM) for the header/init/reset and $(MZE) for the
# scene and maze.inc.
MZE_INC := -I $(MZE_MAP) -I $(VROM) -I $(MZE) \
           -I engine/features/scene_mgr -I engine/features/input \
           -I engine/features/oam_sprites -I engine/features/fade \
           -I engine/features/region -I engine/features/tick_scale \
           -I engine/features/maze_bg -I engine/features/maze_obj \
           -I engine/features/col_map

$(BUILD)/mze_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(MZE_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(MZE_MAP) -I vendor/tad -o $@ $<

$(BUILD)/mze_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/maze.sfc: $(MZE_ASM) $(MZE)/maze.inc \
		$(MZE_MAP)/engine_state_globals.inc $(MZE_ASSETS) \
		$(BUILD)/mze_tad_wrapper.o $(BUILD)/mze_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(MZE_MAP)/symbol_map.json $(MZE_ASM)
	$(CA65) $(MZE_INC) -I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/maze.o $(MZE)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/maze.o \
		$(BUILD)/mze_tad_wrapper.o $(BUILD)/mze_tad_data.o
	$(PY) tools/fix_checksum.py $@

maze: $(BUILD)/maze.sfc
# ---- jumper: jump physics --------------------------------
# "SKY HOPPER": a red player with gravity over grey terrain — run with the
# d-pad, jump with A; ground, three platforms, an overhang to bonk on.
#
# ONE SCENE, no edges. The rail's one structural addition to the keystone
# pattern: the 32x32 world is ONE ROM blob (jr_world) — jumper_bg builds the
# display tilemap from it at enter, col_map probes it for collision — so the
# drawn terrain and the solid terrain agree by construction.
#
# No TAD objects — `tad_rom` is not in this game's globals (scroller's shape).
JR       := game/jumper
JR_MAP   := $(BUILD)/jr
JR_ASM   := $(JR)/main.asm $(wildcard $(JR)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)

JR_ASSETS := $(BUILD)/assets/jr_bg_chr.bin $(BUILD)/assets/jr_bg_pal.bin \
             $(BUILD)/assets/jr_obj_chr.bin $(BUILD)/assets/jr_obj_pal.bin \
             $(BUILD)/assets/jr_world.bin $(BUILD)/assets/jr_flags.bin

$(JR_ASSETS): tools/gen_jumper_assets.py | $(BUILD)
	$(PY) tools/gen_jumper_assets.py $(BUILD)/assets

$(JR_MAP)/engine_state_globals.inc $(JR_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(JR)/game.toml \
		$(JR)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(JR) --features-dir engine/features \
		--out $(JR_MAP)

# -I every feature dir whose asm this composition includes, PLUS $(JR_MAP) for
# the emitted maps, $(VROM) for the header/init/reset and $(JR) for the scene
# and jumper.inc.
JR_INC := -I $(JR_MAP) -I $(VROM) -I $(JR) \
          -I engine/features/scene_mgr -I engine/features/input \
          -I engine/features/oam_sprites -I engine/features/fade \
          -I engine/features/jumper_bg -I engine/features/jumper_obj \
          -I engine/features/col_map \
          -I engine/features/region -I engine/features/tick_scale \
          -I vendor/tad -I assets/audio/export

$(BUILD)/jr_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(JR_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(JR_MAP) -I vendor/tad -o $@ $<

$(BUILD)/jr_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/jumper.sfc: $(JR_ASM) $(JR)/jumper.inc \
		$(JR_MAP)/engine_state_globals.inc $(JR_ASSETS) \
		$(BUILD)/jr_tad_wrapper.o $(BUILD)/jr_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(JR_MAP)/symbol_map.json $(JR_ASM)
	$(CA65) $(JR_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/jumper.o $(JR)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/jumper.o \
		$(BUILD)/jr_tad_wrapper.o $(BUILD)/jr_tad_data.o
	$(PY) tools/fix_checksum.py $@

jumper: $(BUILD)/jumper.sfc
# ---- patrol: the composition reference ----
# Two magenta enemies pace their beats — one on the ground between two low
# walls, one on a floating platform turning at its ledges — while a red
# player runs and jumps through. Contact knocks the player back to the spawn
# and ticks a "HITS" counter on BG3.
#
# THE LEVEL IS ONE BLOB WITH TWO CONSUMERS, maze's shape: pat_map.bin is
# rendered to the BG1 tilemap by patrol_bg at enter AND bound as col_map's
# CM_WORLD_BLOB by the play scene — the picture and the collision cannot
# drift. The four level-build loops live in tools/gen_patrol_assets.py.
#
# No TAD objects — no audio in this game's globals, so the link is one object.
PAT      := game/patrol
PAT_MAP  := $(BUILD)/pat
PAT_ASM  := $(PAT)/main.asm $(wildcard $(PAT)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)

PAT_ASSETS := $(BUILD)/assets/pat_bg_chr.bin $(BUILD)/assets/pat_bg_pal.bin \
              $(BUILD)/assets/pat_obj_chr.bin $(BUILD)/assets/pat_obj_pal.bin \
              $(BUILD)/assets/pat_map.bin $(BUILD)/assets/pat_flags.bin

$(PAT_ASSETS): tools/gen_patrol_assets.py | $(BUILD)
	$(PY) tools/gen_patrol_assets.py $(BUILD)/assets

$(PAT_MAP)/engine_state_globals.inc $(PAT_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(PAT)/game.toml \
		$(PAT)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(PAT) --features-dir engine/features \
		--out $(PAT_MAP)

# -I every feature dir whose asm this composition includes, PLUS $(PAT_MAP)
# for the emitted maps, $(VROM) for the header/init/reset and $(PAT) for the
# scene and patrol.inc.
PAT_INC := -I $(PAT_MAP) -I $(VROM) -I $(PAT) \
           -I engine/features/scene_mgr -I engine/features/input \
           -I engine/features/fade -I engine/features/bg_text \
           -I engine/features/oam_sprites -I engine/features/col_map \
           -I engine/features/region -I engine/features/tick_scale \
           -I engine/features/patrol_bg -I engine/features/patrol_obj

$(BUILD)/pat_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(PAT_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(PAT_MAP) -I vendor/tad -o $@ $<

$(BUILD)/pat_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/patrol.sfc: $(PAT_ASM) $(PAT)/patrol.inc \
		$(PAT_MAP)/engine_state_globals.inc $(PAT_ASSETS) \
		$(BUILD)/assets/font_2bpp.bin \
		$(BUILD)/pat_tad_wrapper.o $(BUILD)/pat_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(PAT_MAP)/symbol_map.json $(PAT_ASM)
	$(CA65) $(PAT_INC) -I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/patrol.o $(PAT)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/patrol.o \
		$(BUILD)/pat_tad_wrapper.o $(BUILD)/pat_tad_data.o
	$(PY) tools/fix_checksum.py $@

patrol: $(BUILD)/patrol.sfc
# ---- stomper: enemy resolution on jumper physics ---
# Two magenta patrollers over a grey arena; land on one to defeat it (culled
# sprite, ~17 px bounce), any other contact knocks back to spawn; "FOES"
# ticks down per stomp and CLEAR prints when both are gone.
#
# THE WORLD IS ONE BLOB, twice consumed: stomper_bg renders st_world.bin to
# the BG1 tilemap at enter and the scene's col_map binding probes the same
# bytes — display and collision cannot disagree.
ST      := game/stomper
ST_MAP  := $(BUILD)/st
ST_ASM  := $(ST)/main.asm $(wildcard $(ST)/scenes/*.asm) \
           $(wildcard engine/features/*/*.asm)

ST_ASSETS := $(BUILD)/assets/st_world.bin $(BUILD)/assets/st_flags.bin \
             $(BUILD)/assets/st_bg_chr.bin $(BUILD)/assets/st_bg_pal.bin \
             $(BUILD)/assets/st_obj_chr.bin $(BUILD)/assets/st_obj_pal.bin

$(ST_ASSETS): tools/gen_stomper_assets.py | $(BUILD)
	$(PY) tools/gen_stomper_assets.py $(BUILD)/assets

$(ST_MAP)/engine_state_globals.inc $(ST_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(ST)/game.toml \
		$(ST)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(ST) --features-dir engine/features \
		--out $(ST_MAP)

$(BUILD)/st_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(ST_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(ST_MAP) -I vendor/tad -o $@ $<

$(BUILD)/st_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/stomper.sfc: $(ST_ASM) $(ST)/stomper.inc \
		$(ST_MAP)/engine_state_globals.inc \
		$(BUILD)/assets/font_2bpp.bin $(ST_ASSETS) \
		$(BUILD)/st_tad_wrapper.o $(BUILD)/st_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(ST_MAP)/symbol_map.json $(ST_ASM)
	$(CA65) -I $(ST_MAP) -I $(VROM) -I $(ST) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/oam_sprites -I engine/features/col_map \
		-I engine/features/stomper_bg -I engine/features/stomper_obj \
		-I engine/features/region -I engine/features/tick_scale \
		-I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/stomper.o $(ST)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/stomper.o \
		$(BUILD)/st_tad_wrapper.o $(BUILD)/st_tad_data.o
	$(PY) tools/fix_checksum.py $@

stomper: $(BUILD)/stomper.sfc
# ---- scroll_run: the page-seam world --------------------
# 512px world = two 256px BG pages on the hardware 64x32 tilemap. The level,
# the flag table and all four art blobs come from tools/gen_sr_assets.py; the
# display tilemap is BUILT from the sr_world blob at scene enter (both pages),
# so what col_map probes and what BG1 shows derive from one source.
#
# No TAD objects — `tad_rom` is not in this game's globals, so the link is
# one object (scroller's shape).
SR       := game/scroll_run
SR_MAP   := $(BUILD)/sr
SR_ASM   := $(SR)/main.asm $(wildcard $(SR)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)

SR_ASSETS := $(BUILD)/assets/sr_bg_chr.bin $(BUILD)/assets/sr_bg_pal.bin \
             $(BUILD)/assets/sr_obj_chr.bin $(BUILD)/assets/sr_obj_pal.bin \
             $(BUILD)/assets/sr_world.bin $(BUILD)/assets/sr_flags.bin

$(SR_ASSETS): tools/gen_sr_assets.py | $(BUILD)
	$(PY) tools/gen_sr_assets.py $(BUILD)/assets

$(SR_MAP)/engine_state_globals.inc $(SR_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SR)/game.toml \
		$(SR)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SR) --features-dir engine/features \
		--out $(SR_MAP)

# -I every feature dir whose asm this composition includes, PLUS $(SR_MAP)
# for the emitted maps, $(VROM) for the header/init/reset and $(SR) for the
# scene and scroll_run.inc. bg_text + col_map are scene features; the font
# blob comes from vendor/font (font_rom's claim, hud_game's shape).
SR_INC := -I $(SR_MAP) -I $(VROM) -I $(SR) \
          -I engine/features/scene_mgr -I engine/features/input \
          -I engine/features/oam_sprites -I engine/features/fade \
          -I engine/features/bg_text -I engine/features/col_map \
          -I engine/features/sr_bg -I engine/features/sr_obj \
          -I engine/features/region -I engine/features/tick_scale

$(BUILD)/sr_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(SR_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(SR_MAP) -I vendor/tad -o $@ $<

$(BUILD)/sr_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/scroll_run.sfc: $(SR_ASM) $(SR)/scroll_run.inc \
		$(SR_MAP)/engine_state_globals.inc $(SR_ASSETS) \
		$(BUILD)/assets/font_2bpp.bin \
		$(BUILD)/sr_tad_wrapper.o $(BUILD)/sr_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SR_MAP)/symbol_map.json $(SR_ASM)
	$(CA65) $(SR_INC) -I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/scroll_run.o $(SR)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/scroll_run.o \
		$(BUILD)/sr_tad_wrapper.o $(BUILD)/sr_tad_data.o
	$(PY) tools/fix_checksum.py $@

scroll_run: $(BUILD)/scroll_run.sfc

# ---- brawler: the SECOND OBJ NAME TABLE -----------
# Arthur Pendragon versus Mordred: two animated multi-frame 32x32 knights on a
# terrain floor, HP / FOE / WINS text HUD, four-way lane movement with H-flip
# facing, and a timed swing hitbox.
#
# THE ONE RAIL THAT TOUCHES AN ALLOCATOR `partial`.
# §4.5b): Arthur fills OBJ name table 0 (tiles 0..255) exactly, so Mordred has
# to live at the second base, reached through OBSEL's name-select gap and the
# OAM attribute's 9th tile bit. Two obj vram claims; the gap between the two
# emitted bases is re-derived and ASSERTED in brawler_obj.asm.
#
# The art is the ORIGINAL PACK PNGs (vendor/art/camelot, CC0;
# vendor/art/four_seasons_tileset, a permissive non-CC0 grant) converted by
# tools/gen_brawler_assets.py — not a derived .inc blob.
BR      := game/brawler
BR_MAP  := $(BUILD)/br
BR_ASM  := $(BR)/main.asm $(wildcard $(BR)/scenes/*.asm) \
           $(wildcard engine/features/*/*.asm)

BR_ASSETS := $(BUILD)/assets/br_art_chr.bin $(BUILD)/assets/br_art_pal.bin \
             $(BUILD)/assets/br_mor_chr.bin $(BUILD)/assets/br_mor_pal.bin \
             $(BUILD)/assets/br_bg_chr.bin $(BUILD)/assets/br_bg_pal.bin \
             $(BUILD)/assets/br_bg_map.bin $(BUILD)/assets/br_anim.bin \
             $(BUILD)/assets/br_anim_meta.bin

$(BR_ASSETS): tools/gen_brawler_assets.py \
		vendor/art/camelot/arthurPendragon_.png \
		vendor/art/camelot/mordred_.png \
		vendor/art/four_seasons_tileset/four-seasons-tileset.png | $(BUILD)
	$(PY) tools/gen_brawler_assets.py $(BUILD)/assets

$(BR_MAP)/engine_state_globals.inc $(BR_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(BR)/game.toml \
		$(BR)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(BR) --features-dir engine/features \
		--out $(BR_MAP)

$(BUILD)/br_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(BR_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(BR_MAP) -I vendor/tad -o $@ $<

$(BUILD)/br_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/brawler.sfc: $(BR_ASM) $(BR)/brawler.inc \
		$(BR_MAP)/engine_state_globals.inc \
		$(BUILD)/assets/font_2bpp.bin $(BR_ASSETS) \
		$(BUILD)/br_tad_wrapper.o $(BUILD)/br_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(BR_MAP)/symbol_map.json $(BR_ASM)
	$(CA65) -I $(BR_MAP) -I $(VROM) -I $(BR) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/oam_sprites \
		-I engine/features/region -I engine/features/tick_scale \
		-I engine/features/brawler_bg -I engine/features/brawler_obj \
		-I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/brawler.o $(BR)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/brawler.o \
		$(BUILD)/br_tad_wrapper.o $(BUILD)/br_tad_data.o
	$(PY) tools/fix_checksum.py $@

brawler: $(BUILD)/brawler.sfc

# ---- split_v_seamtrial: THE SEAM IN ISOLATION -----------
# One stage, two cameras at mid +- spread, an always-on centre window, and a
# bevelled BG3 bar whose band ramps from zero width. `spread` sweeps a
# 128-frame triangle with no input, so every proof frame is a determined state
# that `Machine(rom).advance(N)` lands on exactly.
#
# ZERO NEW ENGINE FEATURES: the mechanism is split_v_bg, shipped for
# split_v_fight. This rail supplies a different DIRECTOR and nothing
# else. Its art is AUTHORED from the source's own equates by
# tools/gen_seamtrial_assets.py -- no pack, no trace, no external read, so the
# rail has no oracle-gated test and builds identically on a bare runner.
#
# NO -D VARIANTS, deliberately: split_v_fight needs five of them to freeze a
# swept variable for a race-free proof; a frame-driven triangle is already
# frozen at every absolute frame.
SVS      := game/split_v_seamtrial
SVS_MAP  := $(BUILD)/svs
SVS_ASM  := $(SVS)/main.asm $(wildcard $(SVS)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)

SVS_ASSETS := $(BUILD)/assets/svs_stage_chr.bin \
              $(BUILD)/assets/svs_stage_map.bin \
              $(BUILD)/assets/svs_stage_pal.bin \
              $(BUILD)/assets/svs_bevel_chr.bin \
              $(BUILD)/assets/svs_bevel_pal.bin \
              $(BUILD)/assets/svs_pad8192.bin \
              $(BUILD)/assets/svs_pad2048.bin \
              $(BUILD)/assets/svs_pad32.bin \
              $(BUILD)/assets/svs_pad24.bin \
              $(BUILD)/assets/svs_pad12.bin

$(SVS_ASSETS): tools/gen_seamtrial_assets.py | $(BUILD)
	$(PY) tools/gen_seamtrial_assets.py $(BUILD)/assets

$(SVS_MAP)/engine_state_globals.inc $(SVS_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SVS)/game.toml \
		$(SVS)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SVS) --features-dir engine/features \
		--out $(SVS_MAP)

$(BUILD)/split_v_seamtrial.sfc: $(SVS_ASM) $(SVS)/seamtrial.inc \
		$(SVS_MAP)/engine_state_globals.inc $(SVS_ASSETS) \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SVS_MAP)/symbol_map.json $(SVS_ASM)
	$(CA65) -I $(SVS_MAP) -I $(VROM) -I $(SVS) \
		-I engine/features/scene_mgr -I engine/features/fade \
		-I engine/features/split_v_bg \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/split_v_seamtrial.o $(SVS)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/split_v_seamtrial.o
	$(PY) tools/fix_checksum.py $@

split_v_seamtrial: $(BUILD)/split_v_seamtrial.sfc
# ---- split_h_persp assets -------------------------------
# The rail's art. Everything is AUTHORED (a checker algebra, two hyperbolic
# perspective ramps, five colours) — nothing is read from a pack, so there is
# no reference fallback here and none is needed on a bare runner.
#
# What vendor/art holds instead is a committed reference OUTPUT, as an oracle: the generator
# shares no code with the programs that produced those artefacts and REFUSES to
# write anything that disagrees with them. It is therefore a gate, not only a
# build step. The MAP oracle is the neighbouring rail's file on purpose — the
# reference ships byte-identical checker_map.bin under split_h_2p_demo and
# split_h_persp_demo — and vendor/art/split_h_persp/README.md records why it is
# named rather than copied.
SHP_ASSETS := $(BUILD)/assets/shp_map.bin $(BUILD)/assets/shp_pal.bin \
              $(BUILD)/assets/shp_poseA_ab.bin $(BUILD)/assets/shp_poseA_cd.bin \
              $(BUILD)/assets/shp_poseB_ab.bin $(BUILD)/assets/shp_poseB_cd.bin

# NAMED, not $(wildcard ...), as on the sh2 generator. A wildcard
# prerequisite EVAPORATES with the files it matches: delete the oracle and make
# stops depending on it, so already-built blobs stay "up to date" and the gate
# never runs again. Named explicitly, a missing reference is "No rule to make
# target ..." and the build stops. (The generator refuses an absent oracle too
# — that covers the case where it does run; this covers the case where make
# decides it need not.)
SHP_ORACLE := vendor/art/split_h_2p/ref_checker_map.bin \
              vendor/art/split_h_persp/ref_palette.inc

$(SHP_ASSETS): tools/gen_split_h_persp_assets.py $(SHP_ORACLE) | $(BUILD)
	$(PY) tools/gen_split_h_persp_assets.py $(BUILD)/assets

shp-assets: $(SHP_ASSETS)

# ---- split_h_persp_demo: two PERSPECTIVE cameras --------
# SIX active HDMA channels over one scene: a per-band INDIRECT matrix pair
# streaming that band's own ROM pose set through M7A-M7D in REPEAT mode (which
# is what makes each band a per-scanline trapezoid), and a per-band DIRECT
# origin pair giving each band its own M7X/M7Y + M7HOFS/M7VOFS. The FLOOR
# drives itself off the PPU; the per-frame CPU is four stores in VBlank.
SHP       := game/split_h_persp_demo
SHP_MAP   := $(BUILD)/shp
SHP_ASM   := $(SHP)/main.asm $(wildcard $(SHP)/scenes/*.asm) \
             $(wildcard engine/features/*/*.asm)

$(SHP_MAP)/engine_state_globals.inc $(SHP_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SHP)/game.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SHP) --features-dir engine/features \
		--out $(SHP_MAP)

SHP_INC := -I $(SHP_MAP) -I $(VROM) -I $(SHP) \
           -I engine/features/scene_mgr -I engine/features/fade \
           -I engine/features/input \
           -I engine/features/shp_floor -I engine/features/shp_cam

$(BUILD)/split_h_persp_demo.sfc: $(SHP_ASM) \
		$(SHP_MAP)/engine_state_globals.inc $(SHP_ASSETS) \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SHP_MAP)/symbol_map.json $(SHP_ASM)
	$(CA65) $(SHP_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/split_h_persp_demo.o $(SHP)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/split_h_persp_demo.o
	$(PY) tools/fix_checksum.py $@

split_h_persp_demo: $(BUILD)/split_h_persp_demo.sfc

# The CONTROLLER-FREE PILOT ROM. This one RESTORES the reference
# DEFAULT rather than porting a `-D`: that template ships eleven variants and
# no autodemo because it reads no pad at all — camera A auto-rotates and
# camera B zoom-loops off its frame counter. The shipping ROM makes both
# pad-driven so the two axes can be stopped and walked back; this gives the
# autonomous pair back for
# piloting. `sh2_autocam`'s shape exactly. Inside `.ifdef SHP_AUTODEMO`, no
# new state, so the shipping ROM above is byte-identical either way.
shp-autodemo: $(BUILD)/split_h_persp_demo.sfc
	bash tools/build_shp_autodemo.sh

# ---- racer: THE CHANNEL-PRESSURE RAIL --
# SEVEN of the eight channels over one scene: split_band's BGMODE + indirect
# TM, mode7_persp's two indirect matrix channels, and rc_grad's three indirect
# COLDATA planes — with oam_sprites and mode7_stream time-sharing two of those
# numbers in the VBlank phase. is the ledger, including the
# synthetic probe that measures where the wall actually is.
RC        := game/racer
RC_MAP    := $(BUILD)/rc
RC_ASM    := $(RC)/main.asm $(wildcard $(RC)/scenes/*.asm) \
             $(wildcard engine/features/*/*.asm)
RC_ASSETS := $(BUILD)/assets/racer_world_map.bin \
             $(BUILD)/assets/racer_kart_chr.bin \
             $(BUILD)/assets/racer_kart_pal.bin \
             $(BUILD)/assets/racer_sky_keys.bin \
             $(RC_MAP)/racer_move.inc

$(RC_ASSETS): tools/gen_racer_assets.py tools/gen_move_lut.py \
		tools/gen_m7_assets.py | $(BUILD)
	$(PY) tools/gen_racer_assets.py $(BUILD)/assets $(RC_MAP)

$(RC_MAP)/engine_state_globals.inc $(RC_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(RC)/game.toml \
		$(RC)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(RC) --features-dir engine/features \
		--out $(RC_MAP)

# TAD audio objects (racer): separate compilation units, per the room rule —
# tad-audio.s owns its own .bss/.zeropage layout and the generated export owns
# AUDIO_DATA0. Neither is in RC_ASM: the no_literals scope covers hand-authored
# engine ASM only, and these are vendored + generated.
$(BUILD)/rc_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(RC_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(RC_MAP) -I vendor/tad -o $@ $<

$(BUILD)/rc_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

RC_INC := -I $(RC_MAP) -I $(VROM) -I $(RC) \
          -I engine/features/scene_mgr -I engine/features/input \
          -I engine/features/fade -I engine/features/mode7_floor \
          -I engine/features/split_band -I engine/features/mode7_persp \
          -I engine/features/mode7_stream -I engine/features/oam_sprites \
          -I engine/features/rc_grad -I engine/features/rc_kart \
          -I engine/features/rc_logic -I engine/features/sky_band \
          -I engine/features/col_map \
          -I engine/features/region -I engine/features/tick_scale \
          -I vendor/tad -I assets/audio/export

# $(RC)/world.inc: NAMED here for the reason microzero names its own at :115 —
# it is an assembly INPUT that is not an .asm, so nothing else in this rule's
# prerequisites covers it. It was MISSING, and racer was the tree's only
# instance (a census of all 20 rails: 18 NAMED, 1 wildcard, this one
# absent). Measured before the fix: `touch $(RC)/world.inc && make -q racer`
# exited 0 — make believed a stale racer.sfc was up to date.
$(BUILD)/racer.sfc: $(RC_ASM) $(RC)/world.inc \
		$(RC_MAP)/engine_state_globals.inc $(RC_ASSETS) \
		$(BUILD)/assets/poses_ab.bin \
		$(BUILD)/assets/col_flags.bin $(BUILD)/assets/floor_tiles.bin \
		$(BUILD)/assets/sky_chr.bin \
		$(BUILD)/rc_tad_wrapper.o $(BUILD)/rc_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(RC_MAP)/symbol_map.json $(RC_ASM)
	$(CA65) $(RC_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/racer.o $(RC)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/racer.o \
		$(BUILD)/rc_tad_wrapper.o $(BUILD)/rc_tad_data.o
	$(PY) tools/fix_checksum.py $@

racer: $(BUILD)/racer.sfc

# ---- mode7_chamber assets: the four-effect rail ----------------------------
# The rail's art and its two matrix columns. The floor is AUTHORED from the
# design rule (a two-tone ashlar checker with mortar relief and full-width
# brass ribs) rather than converted from a PNG, and the generator REFUSES to
# emit anything that disagrees with the vendored reference oracles — so it is a
# gate, not only a build step. See its header and vendor/art/mode7_chamber's
# README.
#
# NAMED, not $(wildcard ...), as on the sh2 generator. A wildcard
# prerequisite EVAPORATES with the files it matches: delete the oracle and make
# stops depending on it, so already-built blobs stay "up to date" and the gate
# never runs again. Named explicitly, a missing reference is "No rule to make
# target ..." and the build stops.
M7C_ASSETS := $(BUILD)/assets/m7c_map.bin $(BUILD)/assets/m7c_pal.bin \
              $(BUILD)/assets/bow_a.bin $(BUILD)/assets/persp_d.bin \
              $(BUILD)/assets/m7c_vign.bin

M7C_ORACLE := vendor/art/mode7_chamber/ref_chamber_map.bin \
              vendor/art/mode7_chamber/ref_chamber_palette.inc \
              vendor/art/mode7_chamber/ref_chamber_tables.inc

$(M7C_ASSETS): tools/gen_chamber_assets.py $(M7C_ORACLE) | $(BUILD)
	$(PY) tools/gen_chamber_assets.py $(BUILD)/assets

m7c-assets: $(M7C_ASSETS)

# ---- mode7_chamber: FOUR EFFECTS ON ONE PLANE -------
# SEVEN of the eight channels over one scene: m7_barrel's two INDIRECT mode-2
# matrix columns (M7A carries a raised-cosine BOW, M7D the perspective
# hyperbola), split_band's BGMODE + indirect TM at scanline 32, and
# rgb_gradient's three indirect COLDATA planes. One spare. The per-frame CPU is
# one roll kernel on the main thread and two commits in VBlank; nothing rebuilds
# a matrix, because there is no solve to rebuild.
M7C       := game/mode7_chamber
M7C_MAP   := $(BUILD)/m7c
M7C_ASM   := $(M7C)/main.asm $(wildcard $(M7C)/scenes/*.asm) \
             $(wildcard engine/features/*/*.asm)
# world.inc is an INPUT to the assembly and not an .asm, so it is a
# prerequisite here and NOT in the no_literals file list (which is the reg
# ownership pass's scope — a file of equates has no write sites). Without this
# line, editing the seam or a band byte leaves `make` a no-op and the ROM
# stale: found by tools/plants/mode7_chamber.py, whose seam plants both
# reported PLANT-DID-NOT-REACH-ARTIFACT until it was added.
#
# NAMED, not $(wildcard $(M7C)/*.inc). A wildcard prerequisite
# EVAPORATES with the files it matches, which is the same argument the
# SH2_ORACLE block makes 40 lines up; 18 of the tree's 20 rails name theirs and
# this one was the only wildcard.

$(M7C_MAP)/engine_state_globals.inc $(M7C_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(M7C)/game.toml \
		$(M7C)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(M7C) --features-dir engine/features \
		--out $(M7C_MAP)

M7C_INC := -I $(M7C_MAP) -I $(VROM) -I $(M7C) \
           -I engine/features/scene_mgr -I engine/features/fade \
           -I engine/features/input \
           -I engine/features/region -I engine/features/tick_scale \
           -I engine/features/m7c_floor -I engine/features/m7_barrel \
           -I engine/features/split_band -I engine/features/rgb_gradient \
           -I engine/features/m7c_roll

$(BUILD)/mode7_chamber.sfc: $(M7C_ASM) $(M7C)/world.inc \
		$(M7C_MAP)/engine_state_globals.inc $(M7C_ASSETS) \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(M7C_MAP)/symbol_map.json $(M7C_ASM)
	$(CA65) $(M7C_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/mode7_chamber.o $(M7C)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/mode7_chamber.o
	$(PY) tools/fix_checksum.py $@

mode7_chamber: $(BUILD)/mode7_chamber.sfc
# ---- railshooter: THE POOL DEBUT --
# An on-rails forward shooter on the Mode-7 perspective floor: the grid rushes
# at a constant speed, six pooled hazards approach out of the horizon through
# four pre-drawn size tiers, four pooled bullets recede toward it, and the
# obstacle OAM order is re-derived from DEPTH every frame.
#
# The rail debuts `pool` — the mechanism four templates share (this one,
# m7_oshoot, boss, boss_saucer). Its plane is its OWN 32 KB blob rather than
# microzero's 256 KB circuit, so the whole image is a third of
# the window.
#
# The POSES are microzero's shared pair: this rail's seam is 44, the same
# 224 - HUD_LINES the pose blob is generated at, so there is nothing to
# regenerate and nothing to move aside.
RS        := game/railshooter
RS_MAP    := $(BUILD)/rs
RS_ASM    := $(RS)/main.asm $(wildcard $(RS)/scenes/*.asm) \
             $(wildcard engine/features/*/*.asm)
RS_ASSETS := $(BUILD)/assets/rs_map.bin $(BUILD)/assets/rs_floor_pal.bin \
             $(BUILD)/assets/rs_obj_chr.bin $(BUILD)/assets/rs_obj_pal.bin \
             $(BUILD)/assets/rs_proj_scan.bin $(BUILD)/assets/rs_proj_scale.bin \
             $(BUILD)/assets/rs_path.bin

$(RS_ASSETS): tools/gen_railshooter_assets.py | $(BUILD)
	$(PY) tools/gen_railshooter_assets.py $(BUILD)/assets

$(RS_MAP)/engine_state_globals.inc $(RS_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(RS)/game.toml \
		$(RS)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(RS) --features-dir engine/features \
		--out $(RS_MAP)

RS_INC := -I $(RS_MAP) -I $(VROM) -I $(RS) \
          -I engine/features/scene_mgr -I engine/features/input \
          -I engine/features/fade -I engine/features/pool \
          -I engine/features/split_band -I engine/features/oam_sprites \
          -I engine/features/mode7_persp -I engine/features/rs_floor \
          -I engine/features/sky_band -I engine/features/rs_obj \
          -I engine/features/rs_logic \
          -I engine/features/region -I engine/features/tick_scale

$(BUILD)/rs_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(RS_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(RS_MAP) -I vendor/tad -o $@ $<

$(BUILD)/rs_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/railshooter.sfc: $(RS_ASM) $(RS)/railshooter.inc \
		$(RS_MAP)/engine_state_globals.inc $(RS_ASSETS) \
		$(BUILD)/assets/poses_ab.bin $(BUILD)/assets/poses_cd.bin \
		$(BUILD)/assets/sky_chr.bin $(BUILD)/assets/sky_map.bin \
		$(BUILD)/assets/sky_pal.bin \
		$(BUILD)/rs_tad_wrapper.o $(BUILD)/rs_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(RS_MAP)/symbol_map.json $(RS_ASM)
	$(CA65) $(RS_INC) -I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/railshooter.o $(RS)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/railshooter.o \
		$(BUILD)/rs_tad_wrapper.o $(BUILD)/rs_tad_data.o
	$(PY) tools/fix_checksum.py $@

railshooter: $(BUILD)/railshooter.sfc

rs-assets: $(RS_ASSETS)

# The MEASUREMENT ROM (-DRS_PROBE_MARKER). The generic rule cannot pass -D, so
# it lives in the variants script — the sit-origin / shg-origin shape. It is
# not a control: it is the SUBJECT of the ground-lock case, which reads the
# SURFACE's screen px/frame off its marker pixels and the PYLON's off the same
# run's OAM, on the same rows, and refuses a divergence. The shipping ROM never
# contains the marker plane and is byte-identical with or without this target.
rs-probe: $(RS_ASSETS) $(RS_MAP)/engine_state_globals.inc
	bash tools/build_rs_probe.sh marker

# ---- m7_oshoot: the rotating Mode-7 arena shooter ----------
# A top-down run-and-gun on a spinning Mode 7 plane: eight-way aim/move, a
# pivot re-pinned to the walking player EVERY FRAME, timed waves of chasers and
# a bullet pool, everything but the hero projected onto the floor through the
# render matrix's transpose, and all of the gameplay in world space.
#
# NO NEW ENGINE FEATURE. The rail's SCALE_VIEW is the
# constant $0100 that m7_affine's 256-entry LUT already tabulates, so this is
# the one static-affine rail the feature supplies AS BUILT; `pool` arrives from
# railshooter and this is its first external consumption.
MO        := game/m7_oshoot
MO_MAP    := $(BUILD)/mo
MO_ASM    := $(MO)/main.asm $(wildcard $(MO)/scenes/*.asm) \
             $(wildcard engine/features/*/*.asm)
MO_ASSETS := $(BUILD)/assets/mo_map.bin $(BUILD)/assets/mo_tilemap.bin \
             $(BUILD)/assets/mo_flags.bin $(BUILD)/assets/mo_pal.bin \
             $(BUILD)/assets/mo_hero_chr.bin $(BUILD)/assets/mo_hero_pal.bin \
             $(BUILD)/assets/mo_enemy_chr.bin $(BUILD)/assets/mo_enemy_pal.bin \
             $(BUILD)/assets/mo_bullet_pal.bin $(BUILD)/assets/mo_score_pal.bin

$(MO_ASSETS): tools/gen_m7_oshoot_assets.py | $(BUILD)
	$(PY) tools/gen_m7_oshoot_assets.py $(BUILD)/assets

$(MO_MAP)/engine_state_globals.inc $(MO_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(MO)/game.toml \
		$(MO)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(MO) --features-dir engine/features \
		--out $(MO_MAP)

MO_INC := -I $(MO_MAP) -I $(VROM) -I $(MO) \
          -I engine/features/scene_mgr -I engine/features/input \
          -I engine/features/fade -I engine/features/oam_sprites \
          -I engine/features/pool -I engine/features/m7_affine \
          -I engine/features/m7_project -I engine/features/mo_floor \
          -I engine/features/mo_obj -I engine/features/col_map \
          -I engine/features/region -I engine/features/tick_scale

$(BUILD)/mo_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(MO_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(MO_MAP) -I vendor/tad -o $@ $<

$(BUILD)/mo_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/m7_oshoot.sfc: $(MO_ASM) $(MO)/m7_oshoot.inc \
		$(MO_MAP)/engine_state_globals.inc $(MO_ASSETS) \
		$(BUILD)/assets/m7_affine_lut.bin \
		$(BUILD)/mo_tad_wrapper.o $(BUILD)/mo_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(MO_MAP)/symbol_map.json $(MO_ASM)
	$(CA65) $(MO_INC) -I vendor/tad -I assets/audio/export \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/m7_oshoot.o $(MO)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/m7_oshoot.o \
		$(BUILD)/mo_tad_wrapper.o $(BUILD)/mo_tad_data.o
	$(PY) tools/fix_checksum.py $@

m7_oshoot: $(BUILD)/m7_oshoot.sfc

mo-assets: $(MO_ASSETS)

# ---- mode7_flight: the altitude axis --------------------------------------
# Free flight over a Mode 7 perspective floor with INPUT-CONTROLLED ALTITUDE
# driving the perspective scale. The settled mechanism (project decision
# 2026-08-15) is the SEPARABLE HYBRID: the pose factors as
# S_a(k) * R(h), both factors are baked (~28 KB, exact on both axes), and
# m7f_cam joins them per frame through the hardware multiplier into a
# double-buffered WRAM band table that two DIRECT HDMA channels stream. The
# product table the factoring replaces would be 12.7 MB.
#
# TWO GENERATORS, deliberately kept apart: gen_m7f_factors.py emits the rail's
# distinctive LUTs and carries their provenance and their build-time identity
# checks; gen_m7f_assets.py draws the overworld and the cast. A change to the
# join's arithmetic touches one file and a change to the art touches the other.
M7F        := game/mode7_flight
M7F_MAP    := $(BUILD)/m7f
M7F_ASM    := $(M7F)/main.asm $(wildcard $(M7F)/scenes/*.asm) \
              $(wildcard engine/features/*/*.asm)
M7F_ASSETS := $(BUILD)/assets/m7f_ground.bin $(BUILD)/assets/m7f_pal.bin \
              $(BUILD)/assets/m7f_obj_chr.bin $(BUILD)/assets/m7f_ship_pal.bin \
              $(BUILD)/assets/m7f_shadow_pal.bin
M7F_FACTORS := $(BUILD)/assets/m7f_prof.bin $(BUILD)/assets/m7f_trig.bin \
               $(BUILD)/assets/m7f_factors.inc
# The COLDATA sky ramp + horizon fog: rgb_gradient's `grad_tabs` claim, backed
# by THIS rail's blob. A third generator, kept apart from the other two for the
# reason already recorded above — it answers a different question (the look)
# and a change to it must not force the factor tables to rebuild.
M7F_GRAD   := $(BUILD)/assets/m7f_grad.bin $(BUILD)/assets/m7f_tod.bin \
              $(BUILD)/assets/m7f_todpal.bin

$(M7F_ASSETS): tools/gen_m7f_assets.py | $(BUILD)
	$(PY) tools/gen_m7f_assets.py $(BUILD)/assets

$(M7F_GRAD): tools/gen_m7f_gradient.py tools/gen_m7f_assets.py | $(BUILD)
	$(PY) tools/gen_m7f_gradient.py $(BUILD)/assets

$(M7F_FACTORS): tools/gen_m7f_factors.py | $(BUILD)
	$(PY) tools/gen_m7f_factors.py $(BUILD)/assets

$(M7F_MAP)/m7f_join.inc: tools/gen_m7f_join.py | $(BUILD)
	$(PY) tools/gen_m7f_join.py $(M7F_MAP)

$(M7F_MAP)/engine_state_globals.inc $(M7F_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(M7F)/game.toml \
		$(M7F)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(M7F) --features-dir engine/features \
		--out $(M7F_MAP)

M7F_INC := -I $(M7F_MAP) -I $(VROM) -I $(M7F) -I $(BUILD)/assets \
           -I engine/features/scene_mgr -I engine/features/input \
           -I engine/features/fade -I engine/features/oam_sprites \
           -I engine/features/m7f_cam -I engine/features/m7f_floor \
           -I engine/features/m7f_obj -I engine/features/m7f_logic \
           -I engine/features/rgb_gradient \
           -I engine/features/region -I engine/features/tick_scale

$(BUILD)/m7f_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(M7F_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(M7F_MAP) -I vendor/tad -o $@ $<

$(BUILD)/m7f_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/mode7_flight.sfc: $(M7F_ASM) $(M7F)/mode7_flight.inc \
		$(M7F_MAP)/engine_state_globals.inc $(M7F_MAP)/m7f_join.inc \
		$(M7F_ASSETS) $(M7F_FACTORS) $(M7F_GRAD) \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg \
		$(BUILD)/m7f_tad_wrapper.o $(BUILD)/m7f_tad_data.o | $(BUILD)
	$(PY) allocator/no_literals.py --map $(M7F_MAP)/symbol_map.json $(M7F_ASM)
	$(CA65) $(M7F_INC) -I vendor/tad -I assets/audio/export --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/mode7_flight.o $(M7F)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/mode7_flight.o \
		$(BUILD)/m7f_tad_wrapper.o $(BUILD)/m7f_tad_data.o
	$(PY) tools/fix_checksum.py $@

mode7_flight: $(BUILD)/mode7_flight.sfc

m7f-assets: $(M7F_ASSETS) $(M7F_FACTORS) $(M7F_GRAD)

# ---- boss: the scale-ramping static-affine debut -----
# "The boss IS the screen": the boss face is the Mode 7 BG, scaled + rotated
# by one uniform matrix per frame; the ship, the rain and the HP HUD are
# sprites over it. Every animated state's matrix comes from a BAKED track
# (ring / reveal / death) through the shared m7_track player — no runtime
# trig, no multiply, no HDMA channel. `boss_saucer` and `meteor_event`
# inherit the player unchanged (m7_track/feature.toml is the contract).
BS        := game/boss
BS_MAP    := $(BUILD)/bs
BS_ASM    := $(BS)/main.asm $(wildcard $(BS)/scenes/*.asm) \
             $(wildcard engine/features/*/*.asm)
BS_ASSETS := $(BUILD)/assets/bs_map.bin $(BUILD)/assets/bs_pal.bin \
             $(BUILD)/assets/bs_sprite_chr.bin \
             $(BUILD)/assets/bs_sprite_pal.bin \
             $(BUILD)/assets/bs_ring.bin $(BUILD)/assets/bs_reveal.bin \
             $(BUILD)/assets/bs_death.bin

$(BUILD)/assets/bs_map.bin $(BUILD)/assets/bs_pal.bin \
$(BUILD)/assets/bs_sprite_chr.bin $(BUILD)/assets/bs_sprite_pal.bin: \
		tools/gen_boss_assets.py | $(BUILD)
	$(PY) tools/gen_boss_assets.py $(BUILD)/assets

$(BUILD)/assets/bs_ring.bin $(BUILD)/assets/bs_reveal.bin \
$(BUILD)/assets/bs_death.bin: tools/gen_boss_tracks.py | $(BUILD)
	$(PY) tools/gen_boss_tracks.py $(BUILD)/assets

$(BS_MAP)/engine_state_globals.inc $(BS_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(BS)/game.toml \
		$(BS)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(BS) --features-dir engine/features \
		--out $(BS_MAP)

BS_INC := -I $(BS_MAP) -I $(VROM) -I $(BS) \
          -I engine/features/scene_mgr -I engine/features/input \
          -I engine/features/fade -I engine/features/oam_sprites \
          -I engine/features/pool -I engine/features/m7_affine \
          -I engine/features/m7_track -I engine/features/bs_floor \
          -I engine/features/bs_obj \
          -I engine/features/region -I engine/features/tick_scale

$(BUILD)/boss.sfc: $(BS_ASM) $(BS)/boss.inc \
		$(BS_MAP)/engine_state_globals.inc $(BS_ASSETS) \
		$(BUILD)/assets/m7_affine_lut.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(BS_MAP)/symbol_map.json $(BS_ASM)
	$(CA65) $(BS_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/boss.o $(BS)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/boss.o
	$(PY) tools/fix_checksum.py $@

boss: $(BUILD)/boss.sfc

bs-assets: $(BS_ASSETS)

# ---- boss_saucer: the second m7_track consumer, and an audio rail ---------
# The static-affine boss shape with SCALING as the headline: the saucer IS the
# Mode 7 BG, it LUNGES at the camera (a scale ramp DOWN, so the plane grows to
# fill the view) and at the apex fires a BEAM down a column locked to the
# player. FIVE baked matrix tracks through the shared m7_track player — the
# reveal, both halves of the lunge, the hold's ring, the death recede — plus
# TAD music and SFX through the `audio` occupant.
SAU        := game/boss_saucer
SAU_MAP    := $(BUILD)/sau
SAU_ASM    := $(SAU)/main.asm $(wildcard $(SAU)/scenes/*.asm) \
              $(wildcard engine/features/*/*.asm)
SAU_ASSETS := $(BUILD)/assets/sau_map.bin $(BUILD)/assets/sau_pal.bin \
              $(BUILD)/assets/sau_sprite_chr.bin \
              $(BUILD)/assets/sau_sprite_pal.bin \
              $(BUILD)/assets/sau_ring.bin $(BUILD)/assets/sau_reveal.bin \
              $(BUILD)/assets/sau_appr.bin $(BUILD)/assets/sau_retr.bin \
              $(BUILD)/assets/sau_death.bin

$(BUILD)/assets/sau_map.bin $(BUILD)/assets/sau_pal.bin \
$(BUILD)/assets/sau_sprite_chr.bin $(BUILD)/assets/sau_sprite_pal.bin: \
		tools/gen_saucer_assets.py | $(BUILD)
	$(PY) tools/gen_saucer_assets.py $(BUILD)/assets

$(BUILD)/assets/sau_ring.bin $(BUILD)/assets/sau_reveal.bin \
$(BUILD)/assets/sau_appr.bin $(BUILD)/assets/sau_retr.bin \
$(BUILD)/assets/sau_death.bin: tools/gen_saucer_tracks.py | $(BUILD)
	$(PY) tools/gen_saucer_tracks.py $(BUILD)/assets

$(SAU_MAP)/engine_state_globals.inc $(SAU_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SAU)/game.toml \
		$(SAU)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SAU) --features-dir engine/features \
		--out $(SAU_MAP)

# TAD audio objects (boss_saucer): separate compilation units, per the room
# rule — tad-audio.s owns its own .bss/.zeropage layout and the generated
# export owns AUDIO_DATA0. Neither is in SAU_ASM: the no_literals scope covers
# hand-authored engine ASM only, and these are vendored + generated.
$(BUILD)/sau_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(SAU_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(SAU_MAP) -I vendor/tad -o $@ $<

$(BUILD)/sau_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

SAU_INC := -I $(SAU_MAP) -I $(VROM) -I $(SAU) \
           -I engine/features/scene_mgr -I engine/features/input \
           -I engine/features/fade -I engine/features/oam_sprites \
           -I engine/features/pool -I engine/features/m7_affine \
           -I engine/features/m7_track -I engine/features/sau_floor \
           -I engine/features/sau_obj \
           -I vendor/tad -I assets/audio/export \
           -I engine/features/region -I engine/features/tick_scale

$(BUILD)/boss_saucer.sfc: $(SAU_ASM) $(SAU)/saucer.inc \
		$(SAU_MAP)/engine_state_globals.inc $(SAU_ASSETS) \
		$(BUILD)/assets/m7_affine_lut.bin \
		$(BUILD)/sau_tad_wrapper.o $(BUILD)/sau_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SAU_MAP)/symbol_map.json $(SAU_ASM)
	$(CA65) $(SAU_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/boss_saucer.o $(SAU)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/boss_saucer.o \
		$(BUILD)/sau_tad_wrapper.o $(BUILD)/sau_tad_data.o
	$(PY) tools/fix_checksum.py $@

boss_saucer: $(BUILD)/boss_saucer.sfc

sau-assets: $(SAU_ASSETS)

# ---- meteor_event: the Mode-1 <-> Mode-7 cutscene ---------------
# A tiny platformer slice becomes a set-piece and returns: the walk, the
# freeze, the BG->OBJ capture, the swap, the far-approach meteor sprite, the
# crossover, the Mode-7 grow/slide/tumble, the red glow, the swap back. The
# scale-ramping affine trio's third rail — it inherits `m7_track` unchanged
# and brings its own baked ramp (MET_SCALE_STEP $0030) and its own capture.
MET        := game/meteor_event
MET_MAP    := $(BUILD)/met
MET_ASM    := $(MET)/main.asm $(wildcard $(MET)/scenes/*.asm) \
              $(wildcard engine/features/*/*.asm)
MET_ASSETS := $(BUILD)/assets/met_map.bin $(BUILD)/assets/met_pal.bin \
              $(BUILD)/assets/met_obj_chr.bin $(BUILD)/assets/met_obj_pal.bin \
              $(BUILD)/assets/met_bg_chr.bin $(BUILD)/assets/met_bg_pal.bin \
              $(BUILD)/assets/met_grow.bin

$(BUILD)/assets/met_map.bin $(BUILD)/assets/met_pal.bin \
$(BUILD)/assets/met_obj_chr.bin $(BUILD)/assets/met_obj_pal.bin \
$(BUILD)/assets/met_bg_chr.bin $(BUILD)/assets/met_bg_pal.bin: \
		tools/gen_meteor_assets.py | $(BUILD)
	$(PY) tools/gen_meteor_assets.py $(BUILD)/assets

$(BUILD)/assets/met_grow.bin: tools/gen_meteor_tracks.py | $(BUILD)
	$(PY) tools/gen_meteor_tracks.py $(BUILD)/assets

$(MET_MAP)/engine_state_globals.inc $(MET_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(MET)/game.toml \
		$(MET)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(MET) --features-dir engine/features \
		--out $(MET_MAP)

MET_INC := -I $(MET_MAP) -I $(VROM) -I $(MET) \
           -I engine/features/scene_mgr -I engine/features/input \
           -I engine/features/fade -I engine/features/oam_sprites \
           -I engine/features/m7_affine -I engine/features/m7_track \
           -I engine/features/met_obj -I engine/features/met_bg \
           -I engine/features/met_floor -I engine/features/met_glow \
           -I engine/features/region -I engine/features/tick_scale

$(BUILD)/meteor_event.sfc: $(MET_ASM) $(MET)/meteor.inc \
		$(MET_MAP)/engine_state_globals.inc $(MET_ASSETS) \
		$(BUILD)/assets/m7_affine_lut.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(MET_MAP)/symbol_map.json $(MET_ASM)
	$(CA65) $(MET_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/meteor_event.o $(MET)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/meteor_event.o
	$(PY) tools/fix_checksum.py $@

meteor_event: $(BUILD)/meteor_event.sfc

met-assets: $(MET_ASSETS)

# ---- split_h_2p assets ------------------------------------
# The rail's art. Everything is AUTHORED (a checker algebra, a hyperbolic
# perspective ramp, five colours) — nothing is read from a pack, so there is no
# reference fallback here and none is needed on a bare runner.
#
# What vendor/art/split_h_2p holds instead is a committed reference OUTPUT, as
# an oracle: the generator shares no code with the program that produced those blobs and
# REFUSES to write anything that disagrees with them. It is therefore also a
# gate, not only a build step. See its header and that directory's README.
SH2_SLICES := 0 1 2 3
SH2_ASSETS := $(BUILD)/assets/sh2_map.bin $(BUILD)/assets/sh2_pal.bin \
              $(BUILD)/assets/sh2_pose1_ab.bin $(BUILD)/assets/sh2_pose1_cd.bin \
              $(BUILD)/assets/sh2_move256.bin \
              $(BUILD)/assets/sh2_move256_pal.bin \
              $(foreach k,$(SH2_SLICES),$(BUILD)/assets/sh2_pose256_ab_s$(k).bin) \
              $(foreach k,$(SH2_SLICES),$(BUILD)/assets/sh2_pose256_cd_s$(k).bin) \
              $(BUILD)/assets/sh2_sp_sincos.bin $(BUILD)/assets/sh2_sp_vk.bin \
              $(BUILD)/assets/sh2_sp_recip_lo.bin \
              $(BUILD)/assets/sh2_sp_recip_hi.bin \
              $(BUILD)/assets/sh2_sp_tier.bin $(BUILD)/assets/sh2_sp_chr.bin \
              $(BUILD)/assets/sh2_ents.bin $(BUILD)/assets/sh2_way.bin

# NAMED, not $(wildcard ...). A wildcard prerequisite EVAPORATES
# with the files it matches: delete the oracle and make stops depending on it,
# so already-built blobs stay "up to date" and the gate never runs again. Named
# explicitly, a missing reference is "No rule to make target ..." and the build
# stops. (The generator refuses an absent oracle too — that covers the case
# where it does run; this covers the case where make decides it need not.)
SH2_ORACLE := vendor/art/split_h_2p/ref_checker_map.bin \
              vendor/art/split_h_2p/ref_poses1_ab.bin \
              vendor/art/split_h_2p/ref_poses1_cd.bin \
              vendor/art/split_h_2p/ref_poses256_ab.bin \
              vendor/art/split_h_2p/ref_poses256_cd.bin \
              vendor/art/split_h_2p/ref_move256.bin \
              vendor/art/split_h_2p/ref_palette.inc \
              vendor/art/split_h_2p/ref_sp_sincos.bin \
              vendor/art/split_h_2p/ref_sp_vk.bin \
              vendor/art/split_h_2p/ref_sp_recip_lo.bin \
              vendor/art/split_h_2p/ref_sp_recip_hi.bin \
              vendor/art/split_h_2p/ref_sp_tier_nocull.bin \
              vendor/art/split_h_2p/ref_sp_chr.bin

# --oam-slots is sh2_obj's OWN claim, passed through rather than restated in
# the generator: the swarm's peak concurrent sprite count is gated against the
# number of slots that actually exist, and the feature.toml is the authority on
# that. A peak the claim cannot hold fails at ASSET time, before a sprite is
# ever dropped on hardware.
SH2_OAM_SLOTS := 32
$(SH2_ASSETS): tools/gen_split_h_2p_assets.py $(SH2_ORACLE) | $(BUILD)
	$(PY) tools/gen_split_h_2p_assets.py $(BUILD)/assets \
		--oam-slots $(SH2_OAM_SLOTS)

sh2-assets: $(SH2_ASSETS)

# ---- split_h_demo: the horizontal split ---------------
# The cockpit horizontal raster-band split: a BG3 tile instrument panel in the
# top 40 scanlines over a receding Mode-7 perspective floor, with `split_band`
# rewriting BGMODE and TM at the seam while mode7_persp's two INDIRECT matrix
# channels are re-pointed every VBlank the camera turns.
#
# THE SECOND BINDING of the generalised split_band table (microzero is the
# first) — same claims, different seam and different band bytes.
#
# The world map, floor art and font are microzero's blobs, reused: the plane is
# not this rail's subject and a second 256 KB map would be ROM spent on nothing
# the tests read. The POSES are this rail's own, because PERSP_LINES is
# 224 - HUD_LINES and this seam is 40, not 44 — 184 rows, not 180.
SHD      := game/split_h_demo
SHD_MAP  := $(BUILD)/shd
SHD_ASM  := $(SHD)/main.asm $(wildcard $(SHD)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)

# Generated into a SCRATCH DIR, not into $(BUILD)/assets, and this is
# load-bearing rather than tidy. `gen_pose_tables.py` always writes
# `poses_ab.bin` / `poses_cd.bin` under the directory it is given — the same
# names `racer` and `microzero` consume at DIFFERENT parameters (`--lines 180`
# here vs 184 there; 224 minus this rail's 40-line HUD, not the 44 the others
# use). This recipe used to generate into $(BUILD)/assets and `mv` the two
# files aside, which CLOBBERED the shared pair inside a single make
# invocation:
#
#   $ rm -f build/assets/*poses_*.bin build/{microzero,split_h_demo,racer}.sfc
#   $ make microzero split_h_demo racer
#   game/racer/main.asm(66): Error: Cannot open include file 'poses_ab.bin'
#
# microzero builds the pair, make records it as up to date FOR THIS
# INVOCATION, split_h_demo's `mv` takes it away, and racer — which declares it
# as a prerequisite — is never given it back, because make will not remake a
# target it already made in the same run. That is exactly the order the
# `test:` prerequisite list is site 12, which exists so
# `make test` pre-builds the tree), so on a cold tree `make test` could not
# build the tree it exists to build. Found and fixed 2026-08-07, a DX
# work item; both ROMs are byte-identical across the change — same
# generator, same arguments, only the path differs.
$(BUILD)/assets/shd_poses_ab.bin $(BUILD)/assets/shd_poses_cd.bin: \
		tools/gen_pose_tables.py | $(BUILD)
	@mkdir -p $(BUILD)/assets/shd_poses
	$(PY) tools/gen_pose_tables.py --lines 184 --scale-far 436 \
		--scale-near 77 $(BUILD)/assets/shd_poses
	mv $(BUILD)/assets/shd_poses/poses_ab.bin $(BUILD)/assets/shd_poses_ab.bin
	mv $(BUILD)/assets/shd_poses/poses_cd.bin $(BUILD)/assets/shd_poses_cd.bin
	@rmdir $(BUILD)/assets/shd_poses 2>/dev/null || true

SHD_INC := -I $(SHD_MAP) -I $(VROM) -I $(SHD) \
           -I engine/features/scene_mgr -I engine/features/input \
           -I engine/features/fade -I engine/features/bg_text \
           -I engine/features/mode7_floor -I engine/features/split_band \
           -I engine/features/mode7_persp

$(SHD_MAP)/engine_state_globals.inc $(SHD_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SHD)/game.toml \
		$(SHD)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SHD) --features-dir engine/features \
		--out $(SHD_MAP)

$(BUILD)/split_h_demo.sfc: $(SHD_ASM) $(SHD)/split_h_demo.inc \
		$(SHD_MAP)/engine_state_globals.inc \
		$(BUILD)/assets/shd_poses_ab.bin $(BUILD)/assets/shd_poses_cd.bin \
		$(BUILD)/assets/world_map.bin $(BUILD)/assets/floor_tiles.bin \
		$(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SHD_MAP)/symbol_map.json $(SHD_ASM)
	$(CA65) $(SHD_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/split_h_demo.o $(SHD)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/split_h_demo.o
	$(PY) tools/fix_checksum.py $@

split_h_demo: $(BUILD)/split_h_demo.sfc

# The CONTROLLER-FREE PILOT ROM, in the shape build_svd_nowin.sh
# established. Not a non-vacuity control — a PILOT build, whose job is to let
# the rail be watched with no pad attached. The pad axes compile out and the
# heading steps itself; the panel readout follows because it IS the heading.
# Every line is inside `.ifdef SHD_AUTODEMO` and it declares no state, so the
# shipping ROM above is byte-identical with or without this target.
shd-autodemo: $(BUILD)/split_h_demo.sfc
	bash tools/build_shd_autodemo.sh

# ---- split_h_2p_demo: two Mode 7 cameras on one plane -----
# SIX active HDMA channels over one scene (the per-band shape, not the
# four-channel one): a per-band INDIRECT matrix pair streaming that band's heading's ROM
# pose through M7A-M7D, and a per-band DIRECT origin pair giving each band its
# own M7X/M7Y + M7HOFS/M7VOFS. The FLOOR drives itself off the PPU; the swarm,
# the AI and the projection run in the scene tick during active display and are
# MEASURED (`make sh2-measure`) rather than counted.
#
# No TAD objects — see the block below; this rail is silent.
SH2       := game/split_h_2p_demo
SH2_MAP   := $(BUILD)/sh2
SH2_ASM   := $(SH2)/main.asm $(wildcard $(SH2)/scenes/*.asm) \
             $(wildcard engine/features/*/*.asm)

$(SH2_MAP)/engine_state_globals.inc $(SH2_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SH2)/game.toml \
		$(SH2)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SH2) --features-dir engine/features \
		--out $(SH2_MAP)

# NO TAD OBJECTS. A music-playing build would link the wrapper + the export;
# this is the ROTATE build, and it is SILENT on purpose — its per-frame cadence
# is MEASURED, and an audio driver's own tick would land inside the number.
# `audio`/`tad_rom` are off game.toml, so the
# objects, the include paths and the vendor/tad prerequisites all go with them.
SH2_INC := -I $(SH2_MAP) -I $(VROM) -I $(SH2) \
           -I engine/features/scene_mgr -I engine/features/fade \
           -I engine/features/input -I engine/features/input2 \
           -I engine/features/sh2_floor -I engine/features/sh2_cam \
           -I engine/features/oam_sprites -I engine/features/m7_persp_project \
           -I engine/features/sh2_swarm -I engine/features/sh2_obj \
           -I engine/features/region -I engine/features/tick_scale

$(BUILD)/split_h_2p_demo.sfc: $(SH2_ASM) \
		$(SH2_MAP)/engine_state_globals.inc $(SH2_ASSETS) \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SH2_MAP)/symbol_map.json $(SH2_ASM)
	$(CA65) $(SH2_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/split_h_2p_demo.o $(SH2)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/split_h_2p_demo.o
	$(PY) tools/fix_checksum.py $@

split_h_2p_demo: $(BUILD)/split_h_2p_demo.sfc

# ---- seam_irq_trial: the sweep tail's SCANLINE-IRQ DEBUT --------
# Band 2's Mode 7 origin by a seam-scanline V-IRQ firing a pre-armed GP-DMA
# pair (ch ES_H_SITXY/SITHV, OUT of the HDMAEN mask), vs the classic
# HDMA-origin control. TWO whole-frame INDIRECT matrix channels stream ONE
# fixed-angle pose to both bands. The four asset blobs are the sh2
# generator's oracle-gated output — this trial `.incbin`s exactly those bytes —
# so SIT_ASSETS names files the $(SH2_ASSETS) rule already makes.
SIT       := game/seam_irq_trial
SIT_MAP   := $(BUILD)/sit
SIT_ASM   := $(SIT)/main.asm $(wildcard $(SIT)/scenes/*.asm) \
             $(wildcard engine/features/*/*.asm)
SIT_ASSETS := $(BUILD)/assets/sh2_map.bin $(BUILD)/assets/sh2_pal.bin \
              $(BUILD)/assets/sh2_pose1_ab.bin $(BUILD)/assets/sh2_pose1_cd.bin

$(SIT_MAP)/engine_state_globals.inc $(SIT_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SIT)/game.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SIT) --features-dir engine/features \
		--out $(SIT_MAP)

SIT_INC := -I $(SIT_MAP) -I $(VROM) -I $(SIT) \
           -I engine/features/scene_mgr -I engine/features/fade \
           -I engine/features/irq -I engine/features/sit_floor \
           -I engine/features/sit_cam

$(BUILD)/seam_irq_trial.sfc: $(SIT_ASM) \
		$(SIT_MAP)/engine_state_globals.inc $(SIT_ASSETS) \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SIT_MAP)/symbol_map.json $(SIT_ASM)
	$(CA65) $(SIT_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/seam_irq_trial.o $(SIT)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/seam_irq_trial.o
	$(PY) tools/fix_checksum.py $@

seam_irq_trial: $(BUILD)/seam_irq_trial.sfc

# The two CONTROL ROMs (-DSIT_HDMA_ORIGIN gold / -DSIT_MISTIME non-vacuity).
# The generic rule cannot pass -D, so they live in the variants script — the
# svd-nowin shape. Controls, not pilots: the shipping ROM is the subject.
sit-origin sit-mistime: $(SIT_ASSETS) $(SIT_MAP)/engine_state_globals.inc
	bash tools/build_seam_irq_variants.sh $(subst sit-,,$@)

# ---- split_h_irq_grad_demo: the sweep tail's APPLIED IRQ case ----
# `seam_irq_trial` freed the origin channel pair; this rail SPENDS it. Two
# MOVING Mode 7 cameras over one plane, band 2's origin by the same seam V-IRQ
# (ch ES_H_SHGXY/SHGHV, out of the HDMAEN mask), and one freed channel
# (ES_H_SHGGR) driving a per-scanline COLDATA gradient — 5 channels claimed of
# 8, 3 in the mask, 3 free. Its three asset blobs are the sh2 generator's
# oracle-gated output, byte-identical to the files the reference rail .incbins
# across the template boundary — so SHG_ASSETS names files the $(SH2_ASSETS)
# rule already makes. There is no palette blob: the rail's five colours are
# CPU-written and blue-zero, which is its gradient metric (shg_floor.asm).
SHG       := game/split_h_irq_grad_demo
SHG_MAP   := $(BUILD)/shg
SHG_ASM   := $(SHG)/main.asm $(wildcard $(SHG)/scenes/*.asm) \
             $(wildcard engine/features/*/*.asm)
SHG_ASSETS := $(BUILD)/assets/sh2_map.bin \
              $(BUILD)/assets/sh2_pose1_ab.bin $(BUILD)/assets/sh2_pose1_cd.bin

$(SHG_MAP)/engine_state_globals.inc $(SHG_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SHG)/game.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SHG) --features-dir engine/features \
		--out $(SHG_MAP)

SHG_INC := -I $(SHG_MAP) -I $(VROM) -I $(SHG) \
           -I engine/features/scene_mgr -I engine/features/fade \
           -I engine/features/irq -I engine/features/shg_floor \
           -I engine/features/shg_cam -I engine/features/shg_grad

$(BUILD)/split_h_irq_grad_demo.sfc: $(SHG_ASM) \
		$(SHG_MAP)/engine_state_globals.inc $(SHG_ASSETS) \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SHG_MAP)/symbol_map.json $(SHG_ASM)
	$(CA65) $(SHG_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/split_h_irq_grad_demo.o $(SHG)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/split_h_irq_grad_demo.o
	$(PY) tools/fix_checksum.py $@

split_h_irq_grad_demo: $(BUILD)/split_h_irq_grad_demo.sfc

# The two CONTROL ROMs (-DSHG_NO_GRAD gradient flip / -DSHG_HDMA_ORIGIN gold).
# The generic rule cannot pass -D, so they live in the variants script — the
# sit-origin / svd-nowin shape. Controls, not pilots: the shipping ROM is the
# subject.
shg-nograd shg-origin: $(SHG_ASSETS) $(SHG_MAP)/engine_state_globals.inc
	bash tools/build_shg_variants.sh $(subst shg-,,$@)

# ---- split_v_demo: the vertical window dual-view -------
# ONE stage, TWO cameras, clipped to opposite screen halves by PPU window 1,
# with a backdrop seam bar cut by window 2. The per-half OBJ clip and the
# diagonal seam would each need their own `-D` VARIANT ROM if the composition
# were not declared; here they are runtime
# MODES over one composition, so this rule builds the whole rail and there is
# no variants target for them. `-DSVD_NOWIN` is the exception and it IS a
# variant — the non-vacuity control, built by svd-nowin below.
#
# No TAD objects — `tad_rom` is not in this game's globals, so the link is one
# object (scroller's / scroll_run's shape).
SVD       := game/split_v_demo
SVD_MAP   := $(BUILD)/svd
SVD_ASM   := $(SVD)/main.asm $(wildcard $(SVD)/scenes/*.asm) \
             $(wildcard engine/features/*/*.asm)

SVD_ASSETS := $(BUILD)/assets/svd_stage_chr.bin \
              $(BUILD)/assets/svd_stage_map.bin \
              $(BUILD)/assets/svd_stage_pal.bin \
              $(BUILD)/assets/svd_obj_chr.bin \
              $(BUILD)/assets/svd_obj_pal.bin \
              $(BUILD)/assets/svd_diag_tab.bin

$(SVD_ASSETS): tools/gen_svd_assets.py | $(BUILD)
	$(PY) tools/gen_svd_assets.py $(BUILD)/assets

svd-assets: $(SVD_ASSETS)

$(SVD_MAP)/engine_state_globals.inc $(SVD_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SVD)/game.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SVD) --features-dir engine/features \
		--out $(SVD_MAP)

SVD_INC := -I $(SVD_MAP) -I $(VROM) -I $(SVD) \
           -I engine/features/scene_mgr -I engine/features/fade \
           -I engine/features/input -I engine/features/input2 \
           -I engine/features/oam_sprites \
           -I engine/features/svd_bg -I engine/features/svd_obj \
           -I engine/features/region -I engine/features/tick_scale

$(BUILD)/split_v_demo.sfc: $(SVD_ASM) $(SVD)/split_v_demo.inc \
		$(SVD_MAP)/engine_state_globals.inc $(SVD_ASSETS) \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SVD_MAP)/symbol_map.json $(SVD_ASM)
	$(CA65) $(SVD_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/split_v_demo.o $(SVD)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/split_v_demo.o
	$(PY) tools/fix_checksum.py $@

split_v_demo: $(BUILD)/split_v_demo.sfc

# The NON-VACUITY CONTROL, in the shape tools/build_split_v_variants.sh and
# sh2-variants established: the window recipe compiled OUT, so BG1 (camera A)
# fills the whole screen and the split COLLAPSES. The two-region assertion
# must FAIL on this ROM — which is what proves it is not vacuous. It has to be
# a separate BINARY rather than a mode: a control the code under test can
# write is not a control.
svd-nowin: $(SVD_ASSETS) $(SVD_MAP)/engine_state_globals.inc
	bash tools/build_svd_nowin.sh


# ---- the label twin, and the measurement it makes possible ----------------
# Same sources, same linker config, `-g` on the assembler and `-Ln` on the
# linker; the `cmp` is the whole point. It proves the label file describes the
# binary that actually SHIPS, so tools/measure_sh2_swarm.py can put execution
# breakpoints on routines by NAME instead of on transcribed addresses — a twin
# that drifts fails here rather than measuring something else and reporting it
# as fact. The pattern is m7dg-labels', unchanged.
$(BUILD)/split_h_2p_demo.lbl: $(BUILD)/split_h_2p_demo.sfc
	$(CA65) $(SH2_INC) --bin-include-dir $(BUILD)/assets -g \
		-o $(BUILD)/split_h_2p_demo_dbg.o $(SH2)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -Ln $@ \
		-o $(BUILD)/split_h_2p_demo_dbg.sfc $(BUILD)/split_h_2p_demo_dbg.o
	$(PY) tools/fix_checksum.py $(BUILD)/split_h_2p_demo_dbg.sfc
	cmp $(BUILD)/split_h_2p_demo_dbg.sfc $(BUILD)/split_h_2p_demo.sfc

sh2-labels: $(BUILD)/split_h_2p_demo.lbl

# DESIGN REVIEW G10, and the reason this rail exists: it is the MEASURED
# sprite-stress rail, so `SPRITES=24` has to be a number rather than a
# preference. Not part of `make measure`'s pinned budgets — it is a reported
# figure, and the frame it is a fraction of is read from substrate.toml.
sh2-measure: $(BUILD)/split_h_2p_demo.lbl
	$(PY) tools/measure_sh2_swarm.py


# The NON-VACUITY CONTROL, in the shape tools/build_split_v_variants.sh
# established: camera 2 folded onto camera 1, so band 2 leaves the warm stripe
# and the red position signal must DIE. A variant, not a second rail — the
# generic rule above cannot pass -D.
sh2-variants: $(SH2_ASSETS) $(SH2_MAP)/engine_state_globals.inc
	bash tools/build_split_h_2p_variants.sh

# ---- the matrix-band PAIR --
# TWO rails, ONE feature set. `split_h_matrix_demo` stacks two Mode 7 cameras
# over one plane and `split_h_persp3_demo` stacks three, both on the SAME two
# DIRECT HDMA channels and the same 32 KB checker world — the band count lives
# in `shm_cam`'s WRAM table, not in its declaration — one feature plus a
# band-count variant, literally.
#
# ONE generator and ONE oracle for both, because the two rails want
# byte-identical checker maps. The oracle is NAMED rather
# than wildcarded so its absence cannot make the dependency evaporate, and the
# generator refuses to emit without it.
SHM_ORACLE := vendor/art/split_h_matrix/ref_checker_map.bin
SHM_ASSETS := $(BUILD)/assets/shm_map.bin $(BUILD)/assets/shm_pal.bin

$(SHM_ASSETS): tools/gen_split_h_matrix_assets.py $(SHM_ORACLE) | $(BUILD)
	$(PY) tools/gen_split_h_matrix_assets.py $(BUILD)/assets

# -I every feature dir whose asm each composition includes, PLUS the emitted
# map, $(VROM) for the header/init/reset and the rail dir for its scene. The
# two lists are identical because the two compositions are.
SHM_INC_COMMON := -I $(VROM) \
                  -I engine/features/scene_mgr -I engine/features/fade \
                  -I engine/features/input \
                  -I engine/features/shm_floor -I engine/features/shm_cam

# ---- rail 1: split_h_matrix_demo (two bands) ------------------------------
SHM      := game/split_h_matrix_demo
SHM_MAP  := $(BUILD)/shm
SHM_ASM  := $(SHM)/main.asm $(wildcard $(SHM)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)

$(SHM_MAP)/engine_state_globals.inc $(SHM_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SHM)/game.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SHM) --features-dir engine/features \
		--out $(SHM_MAP)

$(BUILD)/split_h_matrix_demo.sfc: $(SHM_ASM) \
		$(SHM_MAP)/engine_state_globals.inc $(SHM_ASSETS) \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SHM_MAP)/symbol_map.json $(SHM_ASM)
	$(CA65) -I $(SHM_MAP) -I $(SHM) $(SHM_INC_COMMON) \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/split_h_matrix_demo.o $(SHM)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/split_h_matrix_demo.o
	$(PY) tools/fix_checksum.py $@

split_h_matrix_demo: $(BUILD)/split_h_matrix_demo.sfc

# ---- rail 2: split_h_persp3_demo (three bands) ----------------------------
SHP3      := game/split_h_persp3_demo
SHP3_MAP  := $(BUILD)/shp3
SHP3_ASM  := $(SHP3)/main.asm $(wildcard $(SHP3)/scenes/*.asm) \
             $(wildcard engine/features/*/*.asm)

$(SHP3_MAP)/engine_state_globals.inc $(SHP3_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SHP3)/game.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SHP3) --features-dir engine/features \
		--out $(SHP3_MAP)

$(BUILD)/split_h_persp3_demo.sfc: $(SHP3_ASM) \
		$(SHP3_MAP)/engine_state_globals.inc $(SHM_ASSETS) \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SHP3_MAP)/symbol_map.json $(SHP3_ASM)
	$(CA65) -I $(SHP3_MAP) -I $(SHP3) $(SHM_INC_COMMON) \
		--bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/split_h_persp3_demo.o $(SHP3)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/split_h_persp3_demo.o
	$(PY) tools/fix_checksum.py $@

split_h_persp3_demo: $(BUILD)/split_h_persp3_demo.sfc

# ---- rom-unbacked: the rom-claim BACKING gate (docs/37) -------------------
# The presence-side twin of toy-bad, and the same polarity for the same reason
# (see toy-bad's block above): SUCCESS MEANS THE GATE REFUSED. A consumer
# nobody updates then fails LOUD on a healthy repo rather than passing a
# toothless check in silence.
#
# TWO ARMS over ONE allocation, because a gate that refuses everything is not a
# gate either:
#
#   control   main_backed.asm    -> must be ACCEPTED (exit 0)
#   violation main_unbacked.asm  -> must be REFUSED with ROM CLAIM UNBACKED,
#                                   naming BOTH missing claims and NOT the
#                                   `backed_by`-declared one
#
# The two mains differ in exactly one thing — whether the claim sites exist —
# so the only variable is the one the gate reads.
#
# ROM_UNBACKED_SRC is overridable on toy-bad's precedent, so a test can point
# the real recipe at a planted tree without editing the live fixture.
ROM_UNBACKED_SRC ?= tests/fixtures/rom_backing

rom-unbacked:
	@mkdir -p $(BUILD)
	@$(PY) allocator/allocate.py --game $(ROM_UNBACKED_SRC) \
	    --out $(BUILD)/romgate > $(BUILD)/romgate_alloc.out 2>&1 || { \
	    echo "rom-unbacked FAILED: the allocator could not place the fixture —"; \
	    echo "        the gate never ran (see $(BUILD)/romgate_alloc.out)"; \
	    cat $(BUILD)/romgate_alloc.out; exit 1; }
	@$(PY) allocator/no_literals.py --map $(BUILD)/romgate/symbol_map.json \
	    $(ROM_UNBACKED_SRC)/main_backed.asm > $(BUILD)/romgate_ok.out 2>&1; \
	  if [ $$? -ne 0 ]; then \
	    cat $(BUILD)/romgate_ok.out >&2; \
	    echo "rom-unbacked FAILED: the gate REFUSED the backed control arm — it"; \
	    echo "        fires on claim sites that are present, so a green"; \
	    echo "        violation arm would prove nothing"; exit 1; fi
	@$(PY) allocator/no_literals.py --map $(BUILD)/romgate/symbol_map.json \
	    $(ROM_UNBACKED_SRC)/main_unbacked.asm > $(BUILD)/romgate_bad.out 2>&1; \
	  st=$$?; \
	  if [ $$st -eq 0 ]; then \
	    echo "rom-unbacked FAILED: the gate ACCEPTED $(ROM_UNBACKED_SRC)/main_unbacked.asm —"; \
	    echo "        a rom claim with no .incbin anywhere; the backing gate has"; \
	    echo "        no teeth (this is the grad_tabs shape, docs/37 §1)"; exit 1; fi; \
	  grep -q "ROM CLAIM UNBACKED" $(BUILD)/romgate_bad.out || { \
	    echo "rom-unbacked FAILED: refused, but NOT with ROM CLAIM UNBACKED — it"; \
	    echo "        fired for the wrong reason (see $(BUILD)/romgate_bad.out)"; \
	    exit 1; }; \
	  grep -q "ES_R_FIXTURE_BLOB'" $(BUILD)/romgate_bad.out || { \
	    echo "rom-unbacked FAILED: the plain (literal-assert) claim was not"; \
	    echo "        reported (see $(BUILD)/romgate_bad.out)"; exit 1; }; \
	  grep -q "ES_R_FIXTURE_TILES_T0'" $(BUILD)/romgate_bad.out || { \
	    echo "rom-unbacked FAILED: the bank_tiled (templated) chunk was not"; \
	    echo "        reported (see $(BUILD)/romgate_bad.out)"; exit 1; }; \
	  if grep -q "ES_R_FIXTURE_EXTERN" $(BUILD)/romgate_bad.out; then \
	    echo "rom-unbacked FAILED: the backed_by-declared claim was reported as"; \
	    echo "        unbacked — the escape hatch is not being honoured"; exit 1; fi; \
	  echo "rom-unbacked OK: backed arm accepted, unbacked arm refused (plain +"; \
	  echo "        templated claims named, declared backed_by honoured) —"; \
	  echo "        rom-claim backing gate intact"

# ---- the feature register: generate the supply half from the tree ---------
# docs/08 acceptance 5, closed by the work item. `register` CHECKS and
# prints the diff; `register-write` regenerates. That split follows
# `make measure`, which runs pin_budgets --check rather than re-pinning: every
# target in the gate list is a check, so none of them can quietly rewrite the
# thing it is supposed to be proving.
#
# The checker also reads the prose that cites the census — never rewriting a
# word of it. Three of the four recorded register-drift instances lived in that
# prose, so a census-only generator would have caught one of four.
#
# What that check actually covers, stated narrowly because it was documented
# far wider than it reached (measured at 5 of 30 demand rows): in
# docs/09, a TABLE ROW that resolves to an existing dir — via
# its subject cell or its `supplied by` column — may not also say not built /
# not started / unimplemented / TODO / pending / ❌; no live row in §5 may
# resolve to an existing dir at all; and a `engine/features/X` citation must
# name a real dir. It does NOT read paragraphs, and it cannot resolve a row
# that names no dir in either place. The target prints its reach
# ("demand lint reached N/M demand rows") so that residual stays visible.
register:
	$(PY) tools/gen_register.py --check

register-write:
	$(PY) tools/gen_register.py --write

# ---- rail-registered: a game/ rail is TWELVE edits, not one ---------------
# Adding a rail under game/ has to be registered in twelve places, and four
# of the first six have each been missed at least once across successive waves
# 1-5 . One of the six is
# silent AND points the wrong way: a map in conftest.MAPS but not in
# conftest._SUBDIR_MAP leaves `_map_of()` falling back to the TOY map, so the
# rail's freshness goes unchecked while its module demands `make toy` -- which
# reads as a missing prerequisite rather than an unregistered rail.
#
# `` §5 documented two of the lists; a later brief said four; the
# gate shipped checking six; a later review measured ELEVEN — two rails went
# green on the six sites the gate knew and still tripped over
# bare_check.sh's two lists, the freshness guard's reviewed dict, AGENTS.md's
# build-first block, and this file's own `determinism:` prereqs), so the gate
# checked all eleven. A TWELFTH landed with the prerequisite
# change: the `test:` prerequisite list, which is what now
# makes "the tree must be pre-built" a fact of the build rather than a
# sentence in a comment. The count then came DOWN twice by decision: to
# eleven on 2026-08-22 with the retired hosted workflow, and to TEN on
# 2026-08-23 when bare_check.sh's two hand-maintained ROM lists were replaced
# by derivation and the two sites that read them collapsed into one (docs/44
# §7). Same shape as `register`: derived from
# the tree (rails are the game.toml dirs; a rail's map comes from the
# Makefile's own allocate.py invocation), read-only, seconds-scale, it names
# WHICH site is missing for WHICH rail, and its summary prints the count of
# site checks that ran so a disarmed pass reads as disarmed.
rail-registered:
	@$(PY) tools/rail_registered.py

# ---- push: the documented front door for shipping a commit ----------------
# Runs the SECONDS-scale gate set (register + width-check + toy-bad +
# rom-unbacked, ~0.1-0.3 s each) as ordinary prerequisites, then delegates to
# `git push`. `rom-unbacked` is toy-bad's presence-side twin and was missing
# from this set, from the pre-push hook and from CI's own step when it landed —
# covered only indirectly through `make test`. It measures ~0.3 s,
# well inside this target's SECONDS-scale bar, and nothing argued for excluding
# it. The same
# gates also run in tools/git-hooks/pre-push (installed by tools/setup.sh via
# `git config core.hooksPath tools/git-hooks`), so on a hook-installed clone
# they run twice — a deliberate choice: prerequisites here mean this target
# FAILS CLOSED on a clone where setup.sh has not run and the hook is absent,
# instead of silently degrading to a bare push (the fails-open pattern the
# toy-bad history above exists to warn about). The double run costs under a
# second on a green tree.
#
# `-u origin HEAD` rather than a bare `git push`, so the FIRST push of a new
# branch works too. A bare push exits 128 ("no upstream configured") the moment
# a branch was created without -u or was renamed — which is every worktree-
# isolated work item branch, so the documented front door failed on its own first
# use and each session hand-rolled `git push -u origin HEAD` past the gates
# `HEAD` resolves to the current branch, so this stays a
# push of what you are on; on a branch that already has an upstream it is the
# same push with the tracking ref reasserted. Emergency bypass, for a
# deliberately-red WIP push: `git push --no-verify` (guardrail, not a prison).
# Nothing downstream will catch what you skipped: since 2026-08-22 there is no
# hosted workflow (docs/44 §6), so `make bare-check` on the tip is the only
# thing that reports the red you chose to ship, and only if you run it.
push: register width-check time-check toy-bad rom-unbacked
	git push -u origin HEAD

# ---- gates: the whole documented gate block as one target -----------------
# Runs every gate in AGENTS.md's documented order — toy, toy-bad, width-check, register,
# measure, microzero, room, test — each PLAINLY (no pipes anywhere: a
# pipeline returns tail's status, which has pushed a red suite here; this
# target exists so nobody hand-rolls the sequence and reinvents that bug),
# each exit code captured individually, one summary table at the end, plus
# both game ROMs' md5s so verifying the render against a known binary is one
# glance.
#
# Failure policy: a red gate does NOT stop the run — the remaining gates
# still execute so one pass reports the whole tree's state — EXCEPT
# `make test` (~8 min), which is skipped once an earlier gate has failed:
# a broken tree means a fix-and-rerun anyway, and the suite would mostly
# re-report what the summary already names. Overall exit = the FIRST
# failure's captured code (make itself then reports 2, as it does for any
# recipe failure — see the toy-bad block above).
#
# ONE GATE IS EXEMPT FROM THE SKIP DECISION: `measure`. It still runs, it
# still marks the summary FAILED, and it still sets the overall exit — its
# POLARITY IS UNCHANGED, it is a gate in every sense. What it no longer does
# is suppress the suite. The reason is measured and pre-existing:
# `measure` drives the LEGACY free-running MesenRunner, which
# wedges intermittently — measured 4 pass / 1 fail over 5 invocations on an
# idle box, with a `TimeoutError: the emulated frame counter has not advanced
# for 30.0s`. Because `measure` runs BEFORE `test` in this sequence, one flake
# skipped the ~8-minute suite, and the audit lost its suite run to exactly
# that; it then had to run `make test` separately to learn anything about the
# tree it was auditing. A gate that is red 1 run in 5 for reasons unrelated to
# the tree must not be able to decide whether the tree gets tested.
#
# So: `test` runs unless a gate OTHER THAN measure failed. A measure-only red
# leaves the summary reading `measure FAILED` and `test ok` side by side,
# which is the honest picture — one flaky legacy-runner gate red, the suite
# green — and the final line still says FIRST FAILURE = measure, still
# non-zero. Nothing is being waved through: what changes is only WHICH
# failures are allowed to cost you the other eight minutes.
#
# The proper fix is a later stage of the docs/53 lockstep migration, which removes
# the free-running runner from `measure` altogether. Until then this keeps
# the flake's blast radius to one summary line. If `measure` ever becomes
# deterministic, delete the exemption — it exists for a measured flake rate,
# not for a permanent belief about the gate.
gates: | $(BUILD)
	@rm -f $(BUILD)/gates_summary.txt; overall=0; first=""; blocking=""; \
	run() { \
	  printf '\n=== gates: make %s ===\n' "$$1"; \
	  $(MAKE) "$$1"; rc=$$?; \
	  res=ok; if [ $$rc -ne 0 ]; then res=FAILED; fi; \
	  printf '  %-12s %-8s exit %s\n' "$$1" "$$res" "$$rc" \
	    >> $(BUILD)/gates_summary.txt; \
	  if [ $$rc -ne 0 ] && [ -z "$$first" ]; then first="$$1"; overall=$$rc; fi; \
	  if [ $$rc -ne 0 ] && [ "$$1" != measure ] && [ -z "$$blocking" ]; then \
	    blocking="$$1"; fi; \
	}; \
	run cleanroom; \
	run map-check; \
	run import-check; \
	run toy; run toy-bad; run rom-unbacked; run width-check; run time-check; \
	run register; \
	run rail-registered; run measure; \
	run microzero; run room; run breaker; run shmup; run platformer; \
	run hud_game; \
	run split_v_fight; run m7_dungeon; run split_h_2p_demo; \
	run sh2-variants; \
	run mode7_explore; run platformer_stream; run scroller; \
	run lakeside; run heathaze; run smelter; run mill; run mill-direct; \
	run aurora; \
	run camera_follow; run maze; run jumper; run patrol; \
	run sprite_game; \
	run four_pads; \
	run sa1_demo; run sa1_boost_demo; run nightwheel; \
	run gsu_msu_proof; \
	run msu1_demo; \
	run msu1_fmv_demo; run last_light; \
	run gsu_demo; run gsu_m7_demo; run alpenglow; run gsu_copytest; \
	run sffx_room; run sffx_hall; run sffx_first; run ironworks; run ironworks_tour; run warden; \
	run stomper; \
	run scroll_run; run split_h_demo; run shd-autodemo; \
	run brawler; \
	run split_h_matrix_demo; run split_h_persp3_demo; \
	run split_v_demo; run svd-nowin; \
	run split_v_seamtrial; \
	run split_h_persp_demo; run shp-autodemo; run racer; \
	run mode7_chamber; run railshooter; run rs-probe; \
	run m7_oshoot; run rpg; run boss; run boss_saucer; run meteor_event; \
	run mode7_flight; \
	run seam_irq_trial; run sit-origin; run sit-mistime; \
	run split_h_irq_grad_demo; run shg-nograd; run shg-origin; \
	run probe-objview; \
	run sffx-core; \
	if [ -f vendor/sffx_chip/build.sh ]; then export SF_SFFX_REQUIRED=1; fi; \
	if [ -z "$$blocking" ]; then run test; else \
	  printf '  %-12s %-8s (earlier gate failed: %s)\n' test skipped "$$blocking" \
	    >> $(BUILD)/gates_summary.txt; fi; \
	if [ -z "$$first" ] && ! grep -q '^  test  *ok ' $(BUILD)/gates_summary.txt; then \
	  first="test, which never ran"; overall=1; fi; \
	printf '\n---- make gates summary (the documented gate block) ----\n'; \
	cat $(BUILD)/gates_summary.txt; \
	for rom in microzero room breaker shmup platformer split_v_fight m7_dungeon \
	           split_h_2p_demo mode7_explore platformer_stream hud_game \
	           scroller lakeside heathaze smelter mill aurora camera_follow maze jumper patrol sprite_game \
	           four_pads sa1_demo sa1_boost_demo nightwheel gsu_demo gsu_m7_demo alpenglow gsu_copytest msu1_demo msu1_fmv_demo last_light gsu_msu_proof sffx_room sffx_hall sffx_first ironworks ironworks_tour warden \
	           stomper scroll_run brawler \
	           split_h_matrix_demo split_h_persp3_demo split_v_demo \
	           split_v_seamtrial split_h_demo split_h_persp_demo \
	           racer mode7_chamber railshooter m7_oshoot mode7_flight rpg boss \
	           boss_saucer meteor_event seam_irq_trial \
	           split_h_irq_grad_demo; do \
	  if [ -f $(BUILD)/$$rom.sfc ]; then \
	    m=$$(md5sum $(BUILD)/$$rom.sfc); \
	    printf '  %s.sfc md5 = %s\n' "$$rom" "$${m%% *}"; \
	  else \
	    printf '  %s.sfc md5 = (not built)\n' "$$rom"; \
	  fi; \
	done; \
	if [ -z "$$first" ]; then printf 'gates: ALL GREEN\n'; else \
	  printf 'gates: FIRST FAILURE = %s (exit %s)\n' "$$first" "$$overall"; fi; \
	exit $$overall

# ---- bare-check: the landing gate (replaces the CI push trigger) ----------
# `make gates` runs in THIS tree, which is exactly what it cannot vouch for:
# your uncommitted files are on the build path, and last run's build/ artifacts
# can make a target a no-op (the documented probe_vblank defect, missed locally
# three times). bare-check clones HEAD into a scratch dir and runs the gate
# block there — so it sees only committed content, no stale artifacts, and
# nothing outside the clone.
#
# It writes build/bare_check.json: the SHA, the per-gate verdicts, the suite
# summary and the ROM CENSUS — every build/*.sfc the block left behind, each
# sized against its own $FFD7 header byte and md5'd (recorded, not pinned),
# plus the derived set it demanded be present. That file is the citable result
# the landing rule now asks for, in place of a CI run id.
#
# THE MD5 LOOP IN `gates:` ABOVE IS DELIBERATELY STILL RAIL-SCOPED. It is a
# DISPLAY — the two-game glance the summary offers — not the artifact of
# record, and widening it would only duplicate the census bare-check writes.
#
# XDIST is passed through to the suite inside the clone (default 2). It runs a
# suite of its own: do not run `make test` at the same time.
bare-check:
	@bash tools/bare_check.sh

# ---- tests ----------------------------------------------------------------
# Runs the suite WITHOUT masking its exit code, and keeps the full log.
# `pytest -q | tail` reports TAIL's status, not pytest's — that masked a red
# suite once and cost a review the diagnostic of the one
# flake it caught. Redirect first, tail after: the summary stays readable and
# the status stays true. (Deliberately no `set -o pipefail`: the Makefile
# sets no SHELL, so recipes run under /bin/sh where it is not portable and
# silently does nothing.)
#
# XDIST=N runs the suite on N pytest-xdist workers: `make test XDIST=3`.
# UNSET IS THE DEFAULT and stays single-threaded, so a local `make test` is
# the command it has always been — the landing gate opts in explicitly, in one
# place (`tools/bare_check.sh` passes XDIST into the gate block it runs in its
# clone), where the choice is reviewable next to the number that justified it.
#
# Two things make the suite safe to parallelise, and both are load-bearing:
# each worker gets its own Mesen home (tests/conftest.py, so no two workers
# share a Screenshots/ or a Saves/*.srm), and the modules that plant into this
# repo's working tree hold an exclusive lock (also tests/conftest.py). The
# tree must also be PRE-BUILT — several fixtures shell out to `make`, and on a
# cold tree two workers race the same object file. That is what the `test:`
# prerequisite list below is for, and it is why the hosted workflow built toy,
# microzero, room and probes in earlier steps while it existed; locally,
# `make toy microzero room` first.
#
# A MODULE'S TESTS RUN SEQUENTIALLY, ON ONE WORKER — that is what
# `--dist loadfile` buys, and it is not optional here. xdist's default under
# a bare `-n N` is `--dist load`, which distributes INDIVIDUAL TESTS, and
# nothing in this suite is written for that:
#
#   * MODULE-SCOPE STATE IS PER-PROCESS. `tests/test_measure_cpu.py` fills a
#     module-level dict across three tests and writes it out in a fourth;
#     `tests/test_measure_vblank.py`'s second test reads the JSON its first
#     test wrote. Split across workers, the reader sees an empty dict or no
#     file at all — while the test that FILLS it passes, on the other worker.
#   * THE MODULE-BOUNDARY GUARD ASSUMES MODULE ADJACENCY PER WORKER
#     (tests/conftest.py, the parked-core guard). Test-level distribution
#     violates the harness's own model of where a module begins and ends.
#   * MODULE-SCOPED FIXTURES RUN TWICE. Nearly every module boots a ROM in
#     one; a split runs it on both workers, doubling the boot and putting two
#     concurrent `make` invocations in one `build/`, which nothing serialises.
#
# None of that is visible in a failure message: the victim names ITSELF, its
# inputs are byte-identical to the last green run's, and it passes in
# isolation because a serial run cannot split anything. Measured on this tree:
# a `-n 2` suite run under `load` split three modules and went red in
# `test_measure_multi_queue_arm_cost` with `FileNotFoundError:
# build/measurements_vblank.json`.
#
# THIS LIVES ON THE COMMAND LINE, not in a conftest, because a conftest fixup
# of the dist mode has a recorded dead end beside it: tests/conftest.py's
# repo-tree-lock block explains that `--dist loadgroup` could not be set from
# a conftest, since workers re-parse the ORIGINAL command line before any
# conftest configures. `loadfile` is chosen entirely in the controller and a
# conftest fixup does reach it (measured) — but the flag belongs where the
# rest of the run's shape is stated and reviewed. `-n` and `--dist` are
# independent flags and combine: verified against the installed pytest-xdist,
# whose own `--help` documents loadfile as "Load balance by sending test
# grouped by file to any available environment."
#
# Parallelism does not suffer — it IMPROVES. It now comes from the ~140 FILES
# rather than from ~2,100 tests, and the suite has far more files than
# workers. MEASURED at XDIST=2 on a 4-core box, same tree, both runs on an
# otherwise idle machine: `load` 31:04 (1864.96 s, and RED), `loadfile` 26:41
# (1601.40 s, green) — 14% FASTER. That is the duplicated work coming back:
# under `load` a split module runs its module-scoped fixture on BOTH workers,
# so the ROM boots twice and two `make` invocations can land in one `build/`.
# `make test` checks the property afterwards rather than trusting the flag —
# see the recipe below.
XDIST ?=
PYTEST_DIST := $(if $(strip $(XDIST)),-n $(strip $(XDIST)) --dist loadfile,)

# `-rs` prints the REASON for every skip in the short summary. AGENTS.md says
# "read the skip count as a defect signal" — but the surface everyone actually
# reads (`-q`'s last line, and a captured run's tail) prints a bare NUMBER, and
# a number cannot be read as a signal. A run on a bare clone once reported
# "3 skipped" against a tree that reports 0 locally, and answering "which
# three?" took a git unshallow, a decorator census and a trawl of the logs.
# With `-rs` the run answers it itself. Costs three lines on a green run.
#
# THE PREREQUISITE LIST IS THE DEFUSAL OF THE MISATTRIBUTING xdist CRASH
# (pre-existing). The "PRE-BUILT" precondition
# above used to be prose only, and breaking it produced the worst diagnostic
# in the repo: EIGHT modules read their rail's symbol_map.json at MODULE
# SCOPE, so the freshness guard refuses at COLLECTION time; under `-n` a
# worker-side collection failure surfaces as
#
#     INTERNALERROR> AssertionError: ('tests/test_allocator.py::test_good_toy_
#     allocates_non_overlapping', <WorkerController gw3>)
#     no tests ran in 0.73s
#
# — an INTERNALERROR naming an INNOCENT module (test_allocator.py is pure
# Python and passes alone, and alone under -n 2 and -n 4). Serially the same
# tree names the real cause in one line ("build/bk/symbol_map.json is
# MISSING ... Minimal fix for this module: make breaker"). The audit spent
# real time on this and then reproduced it identically on the pre-batch-2
# base 564574e, so it is neither new nor anyone's port.
#
# Making the list a PREREQUISITE means `make test` cannot be run against an
# unbuilt rail at all — the tree is warm before pytest is invoked, which also
# removes the second race the prose warns about (fixtures that shell out to
# `make` while two workers share build/*.o). This mirrors `determinism:`'s
# prerequisite list, which exists for the same reason one module at a time.
#
# The list is AGENTS.md's BUILD-FIRST block, verbatim: every rail, plus
# `probes` and the `sh2-variants` fixture ROMs. `tools/rail_registered.py`
# site 12 keeps it equal to the set of rails under game/ — a rail added
# without landing here would restore exactly the failure above.
#
# RESIDUAL, stated rather than papered over: this defuses `make test`, not
# `pytest`. A direct `python3 -m pytest tests/ -n 4` on a cold tree still
# produces the misattributing INTERNALERROR, because the refusal happens
# inside pytest's collection and nothing outside `make` runs first. Fixing
# THAT means changing how the guard reports under xdist, which is a different
# work item.
#
# AFTER the suite, the recipe CHECKS what the scheduler actually did rather
# than trusting the flag it was given. `tests/conftest.py` records one row per
# module — which worker ran it, and where in that worker's order — and
# `tools/schedule_summary.py --check` fails if any module's tests landed on
# two workers. A flag is a claim; this is the measurement. It prints what it
# examined even when it passes, so a run where the record was absent or the
# suite was serial reads as "nothing to check" rather than as a silent ok.
# pytest's own exit code wins whenever it is non-zero — a split is a finding
# about the RUN, and must never hide the suite's own failure.
# `-rsfE`, not `-rs`: an explicit -r REPLACES pytest's default set (fE), so
# `-rs` reported the skips and silently dropped the short-summary line for
# every failure and every error. The 2026-08-26 landing runs' teardown
# MachineError therefore appeared in the log ONLY as an ERRORS block far above
# the tail and a bare `1 error` in the count -- the 20 lines this recipe
# prints named nothing. f and E are restored alongside s, and
# tools/harness_faults.py then says which KIND of red it is (docs/44 section 8).
test: toy microzero room probes breaker shmup platformer split_v_fight \
	m7_dungeon split_h_2p_demo sh2-variants mode7_explore platformer_stream \
	hud_game scroller lakeside heathaze smelter mill mill-direct aurora camera_follow maze jumper patrol sprite_game \
	four_pads fp-labels mtap-probe sa1_demo sa1_boost_demo nightwheel gsu_demo gsu_m7_demo alpenglow gsu_copytest msu1_demo msu1-busysim \
	msu1_fmv_demo msu1-fmv-busysim last_light gsu_msu_proof sffx_room sffx_hall sffx_first ironworks ironworks_tour warden \
	stomper \
	scroll_run brawler split_h_matrix_demo split_h_persp3_demo \
	split_v_demo svd-nowin split_v_seamtrial split_h_demo shd-autodemo \
	split_h_persp_demo shp-autodemo racer mode7_chamber railshooter rs-probe \
	m7_oshoot rpg boss boss_saucer meteor_event mode7_flight seam_irq_trial \
	sit-origin sit-mistime \
	split_h_irq_grad_demo shg-nograd shg-origin | $(BUILD)
	@$(PY) -m pytest tests/ -q -rsfE $(PYTEST_DIST) > $(BUILD)/pytest.log 2>&1; rc=$$?; \
	  tail -n 20 $(BUILD)/pytest.log; \
	  $(PY) tools/harness_faults.py $(BUILD)/pytest.log; \
	  echo "--- full log: $(BUILD)/pytest.log (exit $$rc) ---"; \
	  $(PY) tools/schedule_summary.py $(BUILD)/worker_schedule.jsonl --check; \
	  src=$$?; \
	  if [ $$rc -eq 0 ] && [ $$src -ne 0 ]; then rc=$$src; fi; \
	  exit $$rc

# ---- measurement + write-back -------------
# pin-or-check: pin_budgets.py writes the pins while the substrate still
# carries MEASURE placeholders, and thereafter CHECKS fresh measurements
# against the pinned values (vblank exact, cpu within 5%) — so this target
# stays green on an agreeing re-measure and goes red on real drift.
measure: probes
	$(PY) -m pytest tests/test_measure_vblank.py tests/test_measure_cpu.py \
		tests/test_measure_rebuild.py -q
	$(PY) allocator/pin_budgets.py

# ---- the clean-room name tripwire ----------------------------------------
# A denylist scan of committed text (and of committed zips' text members) for
# retail game, company and hardware brand names, plus a filename-class and an
# oversize check. It is a FLOOR, not a guarantee — a wordlist cannot be
# complete, and the high-risk artifacts (copied assets, broken attribution) are
# guarded by NOTICE and by the per-pack provenance READMEs under vendor/art/,
# not by grep. Cheapest of the three, so it runs first: a name that should not
# be in the tree is worth catching before eight minutes of ROM builds.
#
# Two normalisations, both because the naive form certifies nothing: the
# patterns are anchored on "not an alphanumeric" rather than on `\b`, so a name
# embedded in a snake_case identifier or a filename is a hit too (`\b` treats
# `_` as a word character and is blind to exactly that); and the multiword
# titles are swept again over a comment-JOIN view, because a line grep cannot
# see a title a comment reflow broke across a wrap.
#
# Exemptions live in tools/cleanroom_allow.txt as `path<TAB>substring`, and
# adding one is a conscious act — see that file's header. The gate prints how
# much it swept and how many hits the allowlist absorbed, so a disarmed pass
# does not read as a clean one.
cleanroom:
	@bash tools/cleanroom_check.sh

# ---- width-tracking lint (CLAUDE.md critical rule 6) ----------------------
# STRICT: no baseline file, zero findings tolerated. Measured clean at
# extraction (0 findings across 19 files), so there is nothing to grandfather
# — and no baseline file that can quietly grow to hide a regression.
#
# Scope is this repo's OWN assembly. vendor/ is frozen and stays out
# — with one correction: the probes under vendor/probes/ are
# NOT all frozen. probe_vblank.asm and probe_vb2reg.asm are first-party superforge code,
# allocator-mapped and no-literals-gated (see the probe recipes below), so they
# were on the wrong side of the line and the gate simply was not watching them.
# Both measure clean, so bringing them in costs nothing and keeps the zero
# baseline honest.
#
# The exclusion is now BY NAME rather than by directory, so a probe added later
# is covered by default instead of silently escaping. probe_cpu_ref.asm is
# the vendored reference scene, instrumented (vendor/probe_ref/README.md) — 7
# findings in frozen code nobody here is going to fix, which is what the
# whole-directory exclusion existed for.
#
# vendor/rom/ is the third exception, and for the same reason as the probes:
# it is FIRST-PARTY (docs/92 §, "authored here") rather than frozen, it is the
# include directory every one of the rails assembles against, and it now holds
# sf_asm.inc — the shared macro header. A macro is the one place a width
# mistake is written ONCE and assembled into every ROM that expands it, which
# is precisely the file the strict lint should be watching. All four files
# there measure clean, so the zero baseline is unchanged.
#
# The same gate is asserted from pytest (tests/test_width_lint.py::
# test_repo_width_lint_is_clean) so a violation fails the suite too, not only
# this target. That list no longer MIRRORS this one — the pytest side reads
# this variable back through `make -s print-width-targets` and expands it with
# the CLI's own `expand_paths`, so neither the target set nor the extension
# set can drift between the two. (It could before: the CLI expanded a
# directory over `.asm` AND `.inc` while the mirror globbed `.asm` only, so
# every `.inc` under engine/ and game/ was in the gate and out of the suite.)
WIDTH_LINT          = $(PY) tools/width_lint.py
WIDTH_LINT_SALVAGE  = vendor/probes/probe_cpu_ref.asm
WIDTH_LINT_TARGETS  = engine game vendor/rom \
                      $(filter-out $(WIDTH_LINT_SALVAGE),$(wildcard vendor/probes/*.asm))

width-check:
	@$(WIDTH_LINT) $(WIDTH_LINT_TARGETS) --summary

# The one source of truth for WHAT the width gate reads, echoed for the pytest
# mirror. Not a gate — a query.
print-width-targets:
	@echo $(WIDTH_LINT_TARGETS)

# ---- time-check: the TIME-COUPLING gate (docs/45) -------------------------
# The sibling of width-check, for the class that has cost this repo the most
# per hour: a test whose result is a function of HOST LOAD. AGENTS.md has
# carried the rule as prose since and the tree carried 22 violating
# call sites anyway; prose is not a gate.
#
# Scope is tests/ + tools/ — the two places emulator-driving Python lives.
# vendor/ is deliberately OUT: mesen_runner.py IMPLEMENTS the wall-clock
# primitives, and a gate that flags its own subject is noise.
#
# THE BASELINE IS CURRENTLY EMPTY, and that is the shipped state — the
# work item drove all 56 findings to zero rather than grandfathering them.
# Adding an entry needs a reason in the PR; the override
# (`# WALL-CLOCK: ok — <reason>`) is the in-tree way to express a
# legitimate exception, and it keeps the reason NEXT TO THE CODE, where a
# reviewer sees it. A baseline entry does not.
TIME_LINT          = $(PY) tools/no_wallclock.py
TIME_LINT_BASELINE = reports/time_lint_baseline.json
TIME_LINT_TARGETS  = tests tools

time-check:
	@$(TIME_LINT) $(TIME_LINT_TARGETS) --baseline $(TIME_LINT_BASELINE) --summary

# ---- map-check: the MAP-DERIVATION gate ----------------------------------
# The fourth sibling. `no_literals` refuses a raw address in the ROM's own
# source; nothing said the same thing about the PYTHON that reads the machine
# back, and that is the same problem pointed the other way. A test addressed
# with a literal does not corrupt the console, it corrupts the MEASUREMENT:
# when the allocator repacks, the literal keeps pointing where the thing used
# to be and the module goes RED on a correct ROM.
#
# Measured instance (2026-09-04): BG2's tilemap moved $3C00 -> $5000 when a
# tile count grew, and a script holding the old base reported 1,230 wrong
# pixels in a ROM whose CHR was byte-identical to the blob that built it.
#
# THE BASELINE IS EMPTY, and `tests/test_map_lint.py::test_the_baseline_is_empty`
# is the ratchet that keeps it so. A baselined finding is neither derived nor
# approved — it is a third thing, passing only because it was already there
# when the gate landed. The seven this shipped with were closed rather than
# carried:
#
#   * FOUR in tests/test_boss.py and tests/test_racer.py were OAM slot bases
#     retyped as `9 * 4` / `17 * 4` / `7 * 4 + 1`. The Makefile comment here
#     used to say they were "real exposure in rails that do not declare their
#     OAM slots at all"; that was WRONG, and reading the two feature.toml
#     files is what showed it. bs_obj and rc_kart both declare `[[claims.oam]]`
#     properly and the allocator emits ES_O_HUD / ES_O_SHOTS / ES_O_HI_PAD
#     with an _SPRITES companion for each. The declarations were fine; only
#     the tests were hand-written against them. They now read the placement's
#     `start` (the SPRITE SLOT) and `size` out of symbol_map.json — both
#     halves, because a test that derives its base and retypes its length
#     still goes red when a repack RESIZES the claim.
#
#   * THREE in tests/test_measure_cpu.py address build/probe_cpu_step.sfc,
#     which ca65 assembles straight from vendor/probes/probe_cpu_ref.asm with
#     no allocator in the path — so there is no symbol_map.json for it. That
#     is a reason to reach for a different oracle, NOT a reason for an
#     override: the probe's own equates (`DEBUG_BASE = $E000`,
#     `CY_STEP_ITERS = DEBUG_BASE + $7F4`) are the primary source, and the
#     module now resolves them the way test_mill.py's `_rail` resolves a
#     hand-written .inc. An override saying "cannot be derived" would have
#     been a false reason, which is the rubber-stamping this gate names as
#     its own regression.
#
# Five sites remain triaged out with reasoned overrides elsewhere in the tree
# (the OAM low/high boundary at 512 is a PPU fact, not an allocated base).
MAP_LINT          := $(PY) tools/map_lint.py
MAP_LINT_TARGETS  := tests tools
MAP_LINT_BASELINE := reports/map_lint_baseline.json

map-check:
	@$(MAP_LINT) $(MAP_LINT_TARGETS) --baseline $(MAP_LINT_BASELINE) --summary

# ---- import-check: every Python import is one setup.sh installs -----------
# A new dependency passes every other gate on a machine that already has it:
# bare-check clones the tree, not the Python. So this reads the imports, and
# tools/python_deps.txt is the one list both it and tools/setup.sh use.
import-check:
	@$(PY) tools/import_check.py

# ---- tick-check: the FRAME-ASSUMPTION gate (docs/96) ----------------------
# The third sibling of width-check and time-check, for the class the
# ALLOCATOR cannot see. The allocator proves two features do not collide in
# SPACE; nothing proved anything about their unit of TIME, and docs/95 §5.5
# put a number on that: 185 named sites that assume one logic tick is one
# hardware frame. That number lived in prose, which means the next countdown
# anybody writes is site 186 and no gate notices.
#
# A FINDING IS NOT A DEFECT. Every one of these sites is correct today —
# every rail ships one tick per frame on purpose. What the gate keeps is the
# POPULATION: bounded, counted, and only able to go down.
#
# DELIBERATELY NOT IN `gates` AND NOT IN `bare-check`. A gate whose baseline
# holds 356 entries has to earn its place before it is allowed to fail a
# landing; it is run on demand and by tests/test_tick_lint.py. Promote it
# when the baseline has been driven down and the rule set has stopped
# moving — the same path time-check took, which shipped with an EMPTY
# baseline precisely because its work item drove all 56 findings to zero
# first. This one cannot: 135 of its findings are game-design decisions.
#
# Scope is the first-party tree. vendor/ is OUT (frozen), and that costs one
# real site — vendor/mesen_runner.py carries one of docs/95 §5.4's `357368`
# literals. docs/96 §3 records the reconciliation against the 185.
TICK_LINT          = $(PY) tools/tick_lint.py
TICK_LINT_BASELINE = reports/tick_lint_baseline.json
TICK_LINT_TARGETS  = engine game tools allocator tests

tick-check:
	@$(TICK_LINT) $(TICK_LINT_TARGETS) --baseline $(TICK_LINT_BASELINE) --summary

# The census that reconciles against docs/95 §5.5 — per rule, per file. Not a
# gate: it prints the whole population, baseline and all.
tick-census:
	@$(TICK_LINT) $(TICK_LINT_TARGETS) --by-class || true

# ---- falsify: prove the gates still have teeth (docs/46) ------------------
# NOT part of `make gates` and deliberately not in the push set: it plants
# defects into the working tree and rebuilds ROMs, so it costs minutes and
# must not run beside a suite. Run it when you add a gate, when you change
# an assertion a plant targets, and at a phase boundary.
#
#   make falsify                 every plant set under tools/plants/
#   make falsify SET=col_map_kernel
#   make falsify ONLY=binding-CM_FLAGS
#
# Exit 0 iff every selected plant FIRED and the tree restored EXACTLY (the
# artifact md5 came back). A plant that did not reach the artifact is
# reported as a failure of the PLANT, separately from a test that could not
# see a defect that did reach it — the two call for opposite responses.
SET  ?=
ONLY ?=

falsify:
	@$(PY) tools/falsify.py $(SET) $(if $(ONLY),--only $(ONLY))

# The D-DH5 determinism gate (docs/53): run MODULE twice in
# fresh processes and require every recorded Machine read and every PNG
# hash BIT-IDENTICAL — not merely green twice. Exit 0 = the property held
# (toy-bad's non-inverted polarity; a deterministically-RED module with
# identical manifests still passes, and the summary says so — a
# reproducible red is a finding, not a gate failure). Needs the lockstep
# core (vendor/mesen_patches/apply.sh; setup.sh step 3a builds it).
# `make determinism FALSIFY=1` runs the planted sensitivity+liveness
# control instead. NOT in `make gates` — it runs a pytest module of its
# own, twice, and must not race a live suite (same reason as falsify).
# THE MODULE LIST GROWS WITH THE SWEEP. The gate compares ONE module's two
# manifests per invocation, so "the list" is this target's rail prerequisites
# plus whatever `MODULE=` names — every lockstep-native module a landed rail
# ships is expected to be green here, and its rail belongs in the prerequisites
# so the ROM exists when someone runs it:
#     make determinism MODULE=tests/test_scroller.py
MODULE  ?= tests/test_split_h_2p_sprites.py
FALSIFY ?=
determinism: split_h_2p_demo sh2-variants microzero hud_game scroller \
	lakeside heathaze smelter mill mill-direct aurora \
	camera_follow maze jumper patrol sprite_game four_pads nightwheel gsu_demo gsu_m7_demo alpenglow gsu_copytest msu1_demo stomper \
	msu1_fmv_demo last_light gsu_msu_proof \
	scroll_run brawler split_v_fight split_h_matrix_demo split_h_persp3_demo \
	split_v_demo svd-nowin split_v_seamtrial split_h_demo shd-autodemo \
	split_h_persp_demo shp-autodemo racer mode7_chamber railshooter rs-probe \
	platformer_stream \
	m7_oshoot rpg boss boss_saucer meteor_event mode7_flight seam_irq_trial \
	sit-origin sit-mistime \
	split_h_irq_grad_demo shg-nograd shg-origin
	@$(PY) tools/determinism_gate.py --module $(MODULE) $(if $(FALSIFY),--falsify)

clean:
	rm -rf $(BUILD)

# ---- rpg: the top-down RPG -------------------
# A Mode 7 perspective overworld walked on a tile grid, a MOSAIC WIPE into a
# Mode 1 town, an OPAQUE BG3 dialog box with paged text, a battery save, and
# music across every swap. It debuts ONE engine feature: `dialog`.
#
# TAD objects are linked, like `room`'s: tad_rom is in this game's globals, so
# the link is three objects and the wrapper needs THIS game's emitted map for
# its allocator<->linker bridge asserts.
RPG      := game/rpg
RPG_MAP  := $(BUILD)/rpg
RPG_ASM  := $(RPG)/main.asm $(wildcard $(RPG)/scenes/*.asm) \
            $(wildcard engine/features/*/*.asm)
RPG_ASSETS := $(BUILD)/assets/rpg_m7.bin $(BUILD)/assets/rpg_col.bin \
              $(BUILD)/assets/rpg_flags.bin $(BUILD)/assets/rpg_m7_pal.bin \
              $(BUILD)/assets/rpg_town_chr.bin $(BUILD)/assets/rpg_town_map.bin \
              $(BUILD)/assets/rpg_town_pal.bin $(BUILD)/assets/rpg_obj_chr.bin \
              $(BUILD)/assets/rpg_obj_pal.bin
DLG_ASSETS := $(BUILD)/assets/dlg_chr.bin $(BUILD)/assets/dlg_pal.bin

$(RPG_ASSETS): tools/gen_rpg_assets.py | $(BUILD)
	$(PY) tools/gen_rpg_assets.py $(BUILD)/assets

$(DLG_ASSETS): tools/gen_dialog_assets.py | $(BUILD)
	$(PY) tools/gen_dialog_assets.py $(BUILD)/assets

rpg-assets: $(RPG_ASSETS) $(DLG_ASSETS)

$(RPG_MAP)/engine_state_globals.inc $(RPG_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(RPG)/game.toml \
		$(RPG)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(RPG) --features-dir engine/features \
		--out $(RPG_MAP)

# -I every feature dir whose asm this composition includes, PLUS $(RPG_MAP) for
# the emitted maps, $(VROM) for the header/init/reset and $(RPG) for the scenes.
RPG_INC := -I $(RPG_MAP) -I $(VROM) -I $(RPG) \
           -I engine/features/scene_mgr -I engine/features/input \
           -I engine/features/oam_sprites -I engine/features/fade \
           -I engine/features/mosaic -I engine/features/save \
           -I engine/features/bg_text -I engine/features/split_band \
           -I engine/features/mode7_persp -I engine/features/col_map \
           -I engine/features/dialog -I engine/features/rpg_floor \
           -I engine/features/rpg_town -I engine/features/rpg_obj \
           -I engine/features/rpg_logic -I engine/features/region \
           -I engine/features/tick_scale \
           -I vendor/tad -I assets/audio/export

$(BUILD)/rpg_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(RPG_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(RPG_MAP) -I vendor/tad -o $@ $<

$(BUILD)/rpg_tad_data.o: assets/audio/export/tad_audio_data.asm \
		assets/audio/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio/export -o $@ $<

$(BUILD)/rpg.sfc: $(RPG_ASM) $(RPG_MAP)/engine_state_globals.inc \
		$(RPG_ASSETS) $(DLG_ASSETS) \
		$(BUILD)/assets/font_2bpp.bin $(BUILD)/assets/crc16_lut.bin \
		$(BUILD)/assets/poses_ab.bin $(BUILD)/assets/poses_cd.bin \
		$(BUILD)/rpg_tad_wrapper.o $(BUILD)/rpg_tad_data.o \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/lorom_512k.cfg | $(BUILD)
	$(PY) allocator/no_literals.py --map $(RPG_MAP)/symbol_map.json $(RPG_ASM)
	$(CA65) $(RPG_INC) --bin-include-dir $(BUILD)/assets \
		-o $(BUILD)/rpg.o $(RPG)/main.asm
	$(LD65) -C $(VROM)/lorom_512k.cfg -o $@ $(BUILD)/rpg.o \
		$(BUILD)/rpg_tad_wrapper.o $(BUILD)/rpg_tad_data.o
	$(PY) tools/fix_checksum.py $@

rpg: $(BUILD)/rpg.sfc

.PHONY: ironworks_tour
ironworks_tour: $(BUILD)/ironworks_tour.sfc
SFXI      := game/ironworks_tour
SFXI_MAP  := $(BUILD)/iron
SFXI_GEN  := $(BUILD)/iron_gen
SFXI_ASM  := $(SFXI)/main.asm $(wildcard $(SFXI)/scenes/*.asm) \
             $(wildcard engine/features/*/*.asm)
SFXI_INC  := -I $(SFXI_MAP) -I $(SFXI_GEN) -I $(VROM) -I $(SFXI) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/irq -I engine/features/tap_check \
		-I engine/features/sffx -I engine/features/sffx_view

$(SFXI_MAP)/engine_state_globals.inc $(SFXI_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SFXI)/game.toml \
		$(SFXI)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SFXI) --features-dir engine/features \
		--out $(SFXI_MAP)

$(SFXI_GEN)/ironworks_tour.bin $(SFXI_GEN)/ironworks_tour.inc $(SFXI_GEN)/sffx_sin.inc: \
		tools/gen_ironworks_tour.py tools/gen_sffx_hall.py tools/sffx/dl.py tools/sffx/colour.py | $(BUILD)
	$(PY) tools/gen_ironworks_tour.py $(SFXI_GEN)
	$(PY) tools/sffx/dl.py sin $(SFXI_GEN)/sffx_sin.inc

$(BUILD)/ironworks_tour.sfc: $(SFXI_ASM) $(SFXI)/hall.inc \
		$(SFXI_MAP)/engine_state_globals.inc \
		$(SFXI_GEN)/ironworks_tour.bin $(SFXI_GEN)/ironworks_tour.inc \
		$(SFXI_GEN)/sffx_sin.inc $(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/sffx.cfg tools/sffx/finish.py | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SFXI_MAP)/symbol_map.json $(SFXI_ASM)
	$(CA65) $(SFXI_INC) --bin-include-dir $(BUILD)/assets \
		--bin-include-dir $(SFXI_GEN) \
		-o $(BUILD)/ironworks_tour.o $(SFXI)/main.asm
	$(LD65) -C $(VROM)/sffx.cfg -Ln $(BUILD)/ironworks_tour.lbl -o $@ $(BUILD)/ironworks_tour.o
	$(PY) tools/sffx/finish.py $@
	$(PY) tools/fix_checksum.py $@

.PHONY: warden
warden: $(BUILD)/warden.sfc
SFXW      := game/warden
SFXW_MAP  := $(BUILD)/ward
SFXW_GEN  := $(BUILD)/ward_gen
SFXW_ASM  := $(SFXW)/main.asm $(wildcard $(SFXW)/scenes/*.asm) \
             $(wildcard engine/features/*/*.asm)
SFXW_INC  := -I $(SFXW_MAP) -I $(SFXW_GEN) -I $(VROM) -I $(SFXW) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/irq -I engine/features/tap_check \
		-I engine/features/sffx -I engine/features/sffx_view \
		-I engine/features/sffx_cockpit

$(SFXW_MAP)/engine_state_globals.inc $(SFXW_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(SFXW)/game.toml \
		$(SFXW)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(SFXW) --features-dir engine/features \
		--out $(SFXW_MAP)

$(SFXW_GEN)/warden.bin $(SFXW_GEN)/warden.inc $(SFXW_GEN)/sffx_sin.inc: \
		tools/gen_warden.py tools/gen_warden_frame.py tools/sffx/cockpit.py tools/gen_ironworks_tour.py tools/gen_sffx_hall.py tools/sffx/dl.py tools/sffx/colour.py | $(BUILD)
	$(PY) tools/gen_warden.py $(SFXW_GEN)
	$(PY) tools/sffx/dl.py sin $(SFXW_GEN)/sffx_sin.inc

$(BUILD)/warden.sfc: $(SFXW_ASM) $(SFXW)/hall.inc $(SFXW)/combat.inc \
		$(SFXW_MAP)/engine_state_globals.inc \
		$(SFXW_GEN)/warden.bin $(SFXW_GEN)/warden.inc \
		$(SFXW_GEN)/sffx_sin.inc $(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/sffx.cfg tools/sffx/finish.py | $(BUILD)
	$(PY) allocator/no_literals.py --map $(SFXW_MAP)/symbol_map.json $(SFXW_ASM)
	$(CA65) $(SFXW_INC) --bin-include-dir $(BUILD)/assets \
		--bin-include-dir $(SFXW_GEN) \
		-o $(BUILD)/warden.o $(SFXW)/main.asm
	$(LD65) -C $(VROM)/sffx.cfg -Ln $(BUILD)/warden.lbl -o $@ $(BUILD)/warden.o
	$(PY) tools/sffx/finish.py $@
	$(PY) tools/fix_checksum.py $@

# ---- ironworks: a first-person shooter in two zones (docs/notes/sffx.md, section 9)
.PHONY: ironworks
ironworks: $(BUILD)/ironworks.sfc
IWF       := game/ironworks
IWF_MAP   := $(BUILD)/iwf
IWF_GEN   := $(BUILD)/iwf_gen
# (only the features it composes: the literals of others would be held against this map)
IWF_FEAT  := scene_mgr input fade bg_text irq tap_check sffx \
             sffx_view sffx_cockpit fpw_world fpw_body fpw_ray
IWF_ASM   := $(IWF)/main.asm $(wildcard $(IWF)/scenes/*.asm) \
             $(foreach f,$(IWF_FEAT),engine/features/$(f)/$(f).asm)
IWF_PARTS := $(wildcard $(IWF)/*.asm) $(IWF)/game.inc
IWF_INC   := -I $(IWF_MAP) -I $(IWF_GEN) -I $(VROM) -I $(IWF) \
		-I engine/features/scene_mgr -I engine/features/input \
		-I engine/features/fade -I engine/features/bg_text \
		-I engine/features/irq -I engine/features/tap_check \
		-I engine/features/sffx -I engine/features/sffx_view \
		-I engine/features/sffx_cockpit -I engine/features/fpw_world \
		-I engine/features/fpw_body -I engine/features/fpw_ray \
		-I vendor/tad -I assets/audio_iwf/export
IWF_SOUND := $(BUILD)/iwf_tad_wrapper.o $(BUILD)/iwf_tad_data.o

$(IWF_MAP)/engine_state_globals.inc $(IWF_MAP)/symbol_map.json: \
		allocator/substrate.toml allocator/allocate.py allocator/schemas.py allocator/rom_maps.py \
		$(wildcard engine/features/*/feature.toml) $(IWF)/game.toml \
		$(IWF)/state.toml | $(BUILD)
	$(PY) allocator/allocate.py --game $(IWF) --features-dir engine/features \
		--out $(IWF_MAP)

$(IWF_GEN)/iwf.bin $(IWF_GEN)/iwf_tab.bin $(IWF_GEN)/iwf.inc $(IWF_GEN)/sffx_sin.inc: \
		tools/gen_iwf.py tools/iwf_art.py tools/iwf_standin.py tools/iwf_level.py tools/iwf_frame.py \
		tools/gen_warden_frame.py tools/gen_ironworks_tour.py tools/sffx/fpw.py \
		tools/sffx/cockpit.py tools/sffx/dl.py tools/sffx/colour.py | $(BUILD)
	$(PY) tools/gen_iwf.py $(IWF_GEN)
	$(PY) tools/sffx/dl.py sin $(IWF_GEN)/sffx_sin.inc

$(BUILD)/iwf_tad_wrapper.o: engine/features/audio/tad_wrapper.asm \
		vendor/tad/tad-audio.s vendor/tad/tad-audio.inc \
		$(IWF_MAP)/engine_state_globals.inc | $(BUILD)
	$(CA65) -I $(IWF_MAP) -I vendor/tad -o $@ $<

$(BUILD)/iwf_tad_data.o: assets/audio_iwf/export/tad_audio_data.asm \
		assets/audio_iwf/export/tad_audio_data.bin | $(BUILD)
	$(CA65) --bin-include-dir assets/audio_iwf/export -o $@ $<

$(BUILD)/ironworks.sfc: $(IWF_ASM) $(IWF_PARTS) $(IWF_SOUND) \
		$(IWF_MAP)/engine_state_globals.inc \
		$(IWF_GEN)/iwf.bin $(IWF_GEN)/iwf.inc \
		$(IWF_GEN)/sffx_sin.inc $(BUILD)/assets/font_2bpp.bin \
		$(VROM)/header.inc $(VROM)/init.inc $(VROM)/ppu_reset.inc \
		$(VROM)/sffx.cfg tools/sffx/finish.py | $(BUILD)
	$(PY) allocator/no_literals.py --map $(IWF_MAP)/symbol_map.json $(IWF_ASM) $(wildcard $(IWF)/*.asm)
	$(CA65) $(IWF_INC) --bin-include-dir $(BUILD)/assets \
		--bin-include-dir $(IWF_GEN) \
		-o $(BUILD)/ironworks.o $(IWF)/main.asm
	$(LD65) -C $(VROM)/sffx.cfg -Ln $(BUILD)/ironworks.lbl -o $@ $(BUILD)/ironworks.o $(IWF_SOUND)
	$(PY) tools/sffx/finish.py $@
	$(PY) tools/fix_checksum.py $@

# Two twins for tests/test_ironworks.py (it builds them): the sound driver is called on every line of the
# screen in turn; in _simold the band interrupt forgets the direct page, as it once did.
.PHONY: ironworks_twins
ironworks_twins: $(BUILD)/ironworks_sim.sfc $(BUILD)/ironworks_simold.sfc
$(BUILD)/ironworks_sim.sfc $(BUILD)/ironworks_simold.sfc: \
		$(BUILD)/ironworks_%.sfc: $(BUILD)/ironworks.sfc
	$(CA65) $(IWF_INC) --bin-include-dir $(BUILD)/assets \
		--bin-include-dir $(IWF_GEN) -D IWF_LOAD_SIM=1 \
		$(if $(filter simold,$*),-D IWF_OLD_D=1) \
		-o $(BUILD)/ironworks_$*.o $(IWF)/main.asm
	$(LD65) -C $(VROM)/sffx.cfg -Ln $(BUILD)/ironworks_$*.lbl -o $@ $(BUILD)/ironworks_$*.o $(IWF_SOUND)
	$(PY) tools/sffx/finish.py $@
	$(PY) tools/fix_checksum.py $@
