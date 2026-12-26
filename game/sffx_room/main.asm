; =============================================================================
; sffx_room - the gem room, on the SuperForge FX chip. ROM skeleton
; =============================================================================
; docs/notes/sffx.md. Everything here is the same in every game for the chip but the
; names: the vectors, the includes, the chip data, the scene tables and MAIN.
.p816
.smart

.define SF_HDR_TITLE "SUPERFORGE FX ROOM"
SF_HDR_TITLE_SET = 1
.include "engine_state_globals.inc" ; GENERATED - system + game-lifetime map
SFV_EARLY_GO = 1                    ; sffx_view: more of each picture's time (docs/notes/sffx.md 4)
.include "room.inc"
SFV_COUNT_LOST = US_RPT_LONG + RR_LOST ; a picture too full loses triangles, not the game
.include "sffx_room.inc"            ; GENERATED - the chip data's offsets, the game's numbers
SF_IRQ_VECTOR = room_irq
.include "header.inc"
.include "init.inc"
.include "sf_asm.inc"

.segment "CODE"

NMI_STUB:
    rti
NMI:
    jmp sm_nmi_core

room_irq:
    jmp scene_irq                   ; it saves what it uses and sets D and DB. Code of
                                    ; yours in front of it has to do the same: the sound
                                    ; driver runs with a D of its own (sffx_hall)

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

; the chip's data: meshes, textures, colours, lists (tools/gen_sffx_room.py)
.segment "CHIP"
chip_data:
    .incbin "sffx_room.bin"
.assert chip_data = SF_SFFX_DATA_LONG, lderror, "chip data is not where its pointers say"
.segment "CODE"

.include "scenes/play.asm"
.include "scenes/status.asm"
scene_irq = play::sfv_irq            ; for the vector's stub above, which stands before the
                                    ; scope (ca65 2.18 knows no scope ahead of its text)

; In: A8/I16, DB=0 (from sm_nmi_core). May clobber A/X/Y.
sm_nmi_hook:
    .a8
    .i16
    lda z:ES_SM_CTL                 ; the scene running
    bne :+
    jsr play::sfv_nmi
:   .a8
    rts

sm_enter_tab:   .word play::enter, status::enter
sm_tick_tab:    .word play::tick, status::tick
sm_exit_tab:    .word play::exit, status::exit

MAIN:
    .a16
    .i16
    jsr sm_init
    jsr input_init
    jsr fade_init
    jsr text_dp_init
    jsr tap_check_init              ; the power rule's question
    jsr sffx_init                   ; before anything touches cart RAM
    ldx #(SCENE_PLAY * 2)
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
room_loop:
    .a16
    jsr input_read
    jsr sm_tick
    jsr fade_tick
    jsr sm_frame_sync
    bra room_loop
