; =============================================================================
; warden - a live combat encounter, flown live on the SuperForge FX chip. ROM skeleton
; =============================================================================
; docs/notes/sffx.md. NMI = scene_mgr's core (the VBlank window runs in its hook);
; IRQ = sffx_view's band windows, through hall_irq, which counts entries so a
; test can see that none fires outside the flight.
.p816
.smart

.define SF_HDR_TITLE "SFFX WARDEN"
SF_HDR_TITLE_SET = 1
.include "engine_state_globals.inc" ; GENERATED - system + game-lifetime map
.include "hall.inc"
.include "warden.inc"            ; GENERATED - the chip data's offsets
SF_IRQ_VECTOR = hall_irq
.ifndef SFV_EARLY_GO
SFV_EARLY_GO = 2                    ; a list is built just before its GO (sffx_view.asm)
.endif
.include "header.inc"
.include "init.inc"
.include "sf_asm.inc"

.segment "CODE"

NMI_STUB:
    rti
NMI:
    jmp sm_nmi_core

; WIDTH-RISK: interrupt entry, width unknown. P is saved round the one A16
; increment; sfv_irq pushes the rest itself.
hall_irq:
    php
    rep #$20
    .a16
    pha
    phd
    lda #0                          ; D is the main thread's, and TAD's loader has its own
    tcd
    inc z:US_IRQS
    pld
    pla
    plp
    jmp scene_irq

.include "scene_mgr.asm"
.include "input.asm"
.include "fade.asm"
.include "bg_text.asm"
.include "irq.asm"
.include "tap_check.asm"
.include "sffx.asm"

text_dp_init:
    .a16
    .i16
    stz z:ES_TXT_PTR
    stz z:ES_TXT_TMP
    sep #$20
    .a8
    stz z:ES_TXT_PTR+2              ; the claim is 3 B
    rep #$20
    .a16
    stz z:ES_TXT_Q + 0
    stz z:ES_TXT_Q + 2
    stz z:ES_TXT_Q + 4
    stz z:ES_TXT_Q + 6
    stz z:ES_TXT_Q + 8
    stz z:ES_TXT_Q + 10
    rts

.segment "BANK1"
font_bin:
    .incbin "font_2bpp.bin"
.assert ^font_bin = ES_R_FONT_BIN_BANK, error, "font_bin bank drifted from allocator claim"
.assert .loword(font_bin) = ES_R_FONT_BIN_ADDR, error, "font_bin addr drifted from allocator claim"

; the chip's data: meshes, textures, colours, lists (tools/gen_warden.py)
.segment "CHIP"
chip_data:
    .incbin "warden.bin"
walk_grid: .incbin "walk.bin"
route_keys: .incbin "route.bin"
patrol: .incbin "patrol.bin"
tracking: .incbin "tracking.bin"
.assert chip_data = SF_SFFX_DATA_LONG, lderror, "chip data is not where its pointers say"
.segment "CODE"

.include "scenes/fly.asm"
.include "scenes/status.asm"
scene_irq = fly::sfv_irq             ; for the vector's stub above, which stands before the
                                    ; scope (ca65 2.18 knows no scope ahead of its text)

; In: A8/I16, DB=0 (from sm_nmi_core). May clobber A/X/Y.
sm_nmi_hook:
    .a8
    .i16
    lda z:ES_SM_CTL                 ; the scene running
    bne :+
    jsr fly::sfv_nmi
:   .a8
    rts

sm_enter_tab:   .word fly::enter, status::enter
sm_tick_tab:    .word fly::tick, status::tick
sm_exit_tab:    .word fly::exit, status::exit

MAIN:
    .a16
    .i16
    jsr sm_init
    jsr input_init
    jsr fade_init
    jsr text_dp_init
    jsr tap_check_init              ; the power rule's question
    jsr sffx_init                   ; before anything touches cart RAM
    stz z:US_IRQS
    ldx #(HR_WORDS * 2 - 2)
:   lda #0
    sta f:US_RPT_LONG, x
    dex
    dex
    bpl :-
    ldx #(SCENE_FLY * 2)
    lda z:ES_SFX_WHY
    beq :+
    sep #$20
    .a8
    lda #SCENE_STATUS
    sta z:ES_SM_CTL                 ; cur: sm_tick runs the status screen
    rep #$20
    .a16
    ldx #(SCENE_STATUS * 2)
:   .a16
    jsr (sm_enter_tab, x)
    sep #$20
    .a8
    lda #$81
    sta a:$4200                     ; NMI + auto-joypad
    rep #$20
    .a16
    cli
    sep #$20
    .a8
    jsr fade_start_in
    rep #$20
    .a16
hall_loop:
    .a16
    jsr input_read
    jsr sm_tick
    jsr fade_tick
    jsr sm_frame_sync
    bra hall_loop
