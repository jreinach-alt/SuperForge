; =============================================================================
; sa1_demo — main.asm: boot, the NMI hook, the frame loop
; =============================================================================
; An SA-1 cart (docs/notes/sa1.md). Composing `sa1` makes the allocator emit the
; board's header bytes and keep the S-CPU on slow ROM (SF_HDR_MEMSEL = 0, which
; init.inc writes); the link is against vendor/rom/sa1_512k.cfg, the only
; config that satisfies sa1.asm's board import.
.p816
.smart

.define SF_HDR_TITLE "SA1 ROTOZOOM"
SF_HDR_TITLE_SET = 1
.include "engine_state_globals.inc" ; GENERATED — system + game-lifetime map
.assert SF_CART_SA1 = 1, error, "sa1_demo must resolve to an SA-1 cart"
.include "sa1d.inc"
.include "header.inc"
.include "init.inc"                 ; RESET: native, A16/I16, forced blank
.include "sf_asm.inc"

.segment "CODE"

NMI_STUB:
    rti
NMI:
    jmp sm_nmi_core

.include "scene_mgr.asm"
.include "input.asm"
.include "fade.asm"
.include "bg_text.asm"
.include "region.asm"
.include "tick_scale.asm"
.include "sa1.asm"
.include "sa1d_rz.asm"

text_dp_init:
    .a16
    .i16
    stz z:ES_TXT_PTR
    stz z:ES_TXT_TMP
    sep #$20
    .a8
    stz z:ES_TXT_PTR+2          ; bank byte alone (the claim is 3 B)
    rep #$20
    .a16
    stz z:ES_TXT_Q + 0
    stz z:ES_TXT_Q + 2
    stz z:ES_TXT_Q + 4
    stz z:ES_TXT_Q + 6
    stz z:ES_TXT_Q + 8
    stz z:ES_TXT_Q + 10
    rts

; --- global ROM blobs -------------------------------------------------------
; ORDER IS NOT FREE: it must match the allocator's ROM packing (see
; build/sa1d/allocation_report.txt); every site .asserts bank and address.
.segment "BANK1"
sa1d_tex_bin:
    .incbin "sa1d_tex.bin"
.assert ^sa1d_tex_bin = ES_R_SA1D_TEX_ROM_BANK, error, "sa1d_tex bank drifted from allocator claim"
.assert .loword(sa1d_tex_bin) = ES_R_SA1D_TEX_ROM_ADDR, error, "sa1d_tex addr drifted from allocator claim"
.segment "BANK2"
font_bin:
    .incbin "font_2bpp.bin"
.assert ^font_bin = ES_R_FONT_BIN_BANK, error, "font_bin bank drifted from allocator claim"
.assert .loword(font_bin) = ES_R_FONT_BIN_ADDR, error, "font_bin addr drifted from allocator claim"
sa1d_sin_bin:
    .incbin "sa1d_sin.bin"
.assert ^sa1d_sin_bin = ES_R_SA1D_SIN_ROM_BANK, error, "sa1d_sin bank drifted from allocator claim"
.assert .loword(sa1d_sin_bin) = ES_R_SA1D_SIN_ROM_ADDR, error, "sa1d_sin addr drifted from allocator claim"
sa1d_pal_bin:
    .incbin "sa1d_pal.bin"
.assert ^sa1d_pal_bin = ES_R_SA1D_PAL_ROM_BANK, error, "sa1d_pal bank drifted from allocator claim"
.assert .loword(sa1d_pal_bin) = ES_R_SA1D_PAL_ROM_ADDR, error, "sa1d_pal addr drifted from allocator claim"
.segment "CODE"

.include "scenes/play.asm"

; --- sm_nmi_hook: the present (one half per VBlank) then the HUD run --------
; In: A8/I16, DB=0 (from sm_nmi_core). Each writer programs its own
; VMAIN/VMADD, so the order is free.
sm_nmi_hook:
    .a8
    .i16
    jsr play::sa1d_present_half
    jsr text_vblank_commit
    rts

sm_enter_tab:   .word play::enter
sm_tick_tab:    .word play::tick
sm_exit_tab:    .word play::exit

; --- MAIN -------------------------------------------------------------------
MAIN:
    .a16
    .i16
    jsr sm_init
    jsr input_init
    jsr fade_init
    jsr text_dp_init
    jsr region_init
    ; ---- the second CPU: release it, then its one-time setup job ----------
    jsr sa1_boot
    lda #sa1d_init_job
    jsr sa1_call                ; X (the argument) is unused by this job
    jsr sa1_wait                ; the sine table in I-RAM, CC armed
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
