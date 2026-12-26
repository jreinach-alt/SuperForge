; =============================================================================
; sffx_first - the SuperForge FX chip's first run on a console. ROM skeleton
; =============================================================================
; docs/notes/sffx.md, section 8. sffx_hall's skeleton, except that MAIN does not touch the
; chip: stage 3 does, after the ROM and the cart RAM have been looked at.
.p816
.smart

.define SF_HDR_TITLE "SUPERFORGE FX FIRST"
SF_HDR_TITLE_SET = 1
.include "engine_state_globals.inc" ; GENERATED - system + game-lifetime map
.include "hall.inc"
.include "first.inc"
.include "sffx_hall.inc"            ; GENERATED - the chip data's offsets
.include "sffx_first.inc"           ; GENERATED - this ROM's additions to it
SF_IRQ_VECTOR = hall_irq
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

; the stamp and the expected values, at the start of a window: stage 1 leaves the
; first 32 bytes, which hold its own sum, out
.segment "BANK1"
first_exp:
    .incbin "first_exp.bin"
.assert ^first_exp = ES_R_FIRST_EXP_BANK, error, "first_exp bank drifted from allocator claim"
.assert .loword(first_exp) = ES_R_FIRST_EXP_ADDR, error, "first_exp addr drifted from allocator claim"
.assert ES_R_FIRST_EXP_ADDR = $8000, error, "first_exp: stage 1 skips the first 32 bytes of a window"

font_bin:
    .incbin "font_2bpp.bin"
.assert ^font_bin = ES_R_FONT_BIN_BANK, error, "font_bin bank drifted from allocator claim"
.assert .loword(font_bin) = ES_R_FONT_BIN_ADDR, error, "font_bin addr drifted from allocator claim"

; the chip's data: sffx_hall's and two display lists (tools/gen_sffx_first.py)
.segment "CHIP"
chip_data:
    .incbin "sffx_first.bin"
.assert chip_data = SF_SFFX_DATA_LONG, lderror, "chip data is not where its pointers say"
.segment "CODE"

.include "scenes/fly.asm"
.include "scenes/status.asm"
.include "show.asm"
scene_irq = fly::sfv_irq             ; for the vector's stub above, which stands before the
                                    ; scope (ca65 2.18 knows no scope ahead of its text)

; In: A8/I16, DB=0 (from sm_nmi_core). May clobber A/X/Y.
sm_nmi_hook:
    .a8
    .i16
    lda z:ES_SM_CTL                 ; the scene running
    bne :+
    jsr fly::sfv_nmi
    jmp show::read_nmi
:   jmp status::text_nmi

sm_enter_tab:   .word show::enter, status::enter
sm_tick_tab:    .word show::tick, status::tick
sm_exit_tab:    .word show::exit, status::exit

MAIN:
    .a16
    .i16
    jsr sm_init
    jsr input_init
    jsr fade_init
    jsr text_dp_init
    jsr tap_check_init              ; the power rule's question
    stz z:US_IRQS
    ldx #(HR_WORDS * 2 - 2)
:   lda #0
    sta f:US_RPT_LONG, x
    dex
    dex
    bpl :-
    jsr status::boot
    sep #$20
    .a8
    lda #SCENE_STATUS
    sta z:ES_SM_CTL                 ; cur: sm_tick runs the status screen
    rep #$20
    .a16
    ldx #(SCENE_STATUS * 2)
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
