; =============================================================================
; gsu_demo — SuperFX (GSU-2) polygons. ROM skeleton.
; =============================================================================
; A SuperFX cart: the allocator derived the header ($FFD5 $20, $FFD6 $14,
; $FFBD = the Game Pak RAM size) from the gsu_ram claims, and the linker
; config (vendor/rom/lorom_gsu_512k.cfg) carries the extended header area.
; ONE SCENE, NO AUDIO.
.p816
.smart

.define SF_HDR_TITLE "SUPERFX POLYGONS"
SF_HDR_TITLE_SET = 1
.include "engine_state_globals.inc" ; GENERATED — system + game-lifetime map
.include "gd.inc"                   ; the rail's geometry + input vocabulary
.include "header.inc"
.include "init.inc"                 ; RESET: native, A16/I16, forced blank
.include "sf_asm.inc"               ; shared macros (vendor/rom)

.segment "CODE"

NMI_STUB:
    rti
NMI:
    jmp sm_nmi_core

; --- engine feature runtimes (global) ---------------------------------------
.include "scene_mgr.asm"
.include "input.asm"
.include "input2.asm"
.include "mtap.asm"
.include "fade.asm"
.include "bg_text.asm"

; --- text_dp boot init (the text engine's global DP block) ------------------
text_dp_init:
    .a16
    .i16
    stz z:ES_TXT_PTR
    stz z:ES_TXT_TMP
    sep #$20
    .a8
    stz z:ES_TXT_PTR+2          ; the 3rd byte alone: the claim is 3 B
    rep #$20
    .a16
    stz z:ES_TXT_Q + 0
    stz z:ES_TXT_Q + 2
    stz z:ES_TXT_Q + 4
    stz z:ES_TXT_Q + 6
    stz z:ES_TXT_Q + 8
    stz z:ES_TXT_Q + 10
    rts

; --- global ROM blobs (order = the allocator's packing; each site asserts) --
.segment "BANK1"
gpoly_bin:
    .incbin "gsu_poly.bin"
    .res ES_R_GPOLY_BIN_SIZE - (* - gpoly_bin), 0
.assert ^gpoly_bin = ES_R_GPOLY_BIN_BANK, error, "gpoly_bin bank drifted from allocator claim"
.assert .loword(gpoly_bin) = ES_R_GPOLY_BIN_ADDR, error, "gpoly_bin addr drifted from allocator claim"
font_bin:
    .incbin "font_2bpp.bin"
.assert ^font_bin = ES_R_FONT_BIN_BANK, error, "font_bin bank drifted from allocator claim"
.assert .loword(font_bin) = ES_R_FONT_BIN_ADDR, error, "font_bin addr drifted from allocator claim"
gpoly_pal_bin:
    .incbin "gsu_poly_pal.bin"
.assert ^gpoly_pal_bin = ES_R_GPOLY_PAL_ROM_BANK, error, "gpoly_pal bank drifted from allocator claim"
.assert .loword(gpoly_pal_bin) = ES_R_GPOLY_PAL_ROM_ADDR, error, "gpoly_pal addr drifted from allocator claim"
.segment "CODE"

; --- the scene ------------------------------------------------------------------
.include "scenes/play.asm"

; --- sm_nmi_hook: per-frame VBlank work ---------------------------------------
; In: A8/I16, DB=0 (from sm_nmi_core). May clobber A/X/Y.
;
; ORDER IS THE BAND. gsu_nmi_collect runs FIRST so the forced-blank band and
; its 16 KB copy start inside VBlank; the HUD cells go while still blanked;
; sm_blank_release ends the band (a no-op re-commit of the shadow on frames
; that copied nothing); and only then is the next job started — after the
; copy, because a GSU started with RAN = 1 owns the RAM the copy reads.
sm_nmi_hook:
    .a8
    .i16
    jsr play::gsu_nmi_collect
    jsr text_vblank_commit
    jsr sm_blank_release
    jsr play::gpoly_nmi_start
    rts

sm_enter_tab:   .word play::enter
sm_tick_tab:    .word play::tick
sm_exit_tab:    .word play::exit

; --- MAIN: boot -------------------------------------------------------------
; init.inc leaves: native, A16/I16, DB=0, forced blank, NMI+HDMA off.
MAIN:
    .a16
    .i16
    jsr sm_init
    jsr input_init
    jsr input2_init
    jsr mtap_init               ; adaptor detection: auto-read still off, as
                                ;   it requires. The GSU power rule reads it.
    jsr fade_init
    jsr text_dp_init
    ldx #(SCENE_PLAY * 2)
    jsr (sm_enter_tab, x)
    sep #$20
    .a8
    lda #$81
    sta a:$4200                 ; NMITIMEN: NMI + auto-joypad
    jsr fade_start_in
    rep #$20
    .a16
@loop:
    .a16
    jsr input_read
    jsr sm_tick
    jsr fade_tick
    jsr sm_frame_sync
    bra @loop
