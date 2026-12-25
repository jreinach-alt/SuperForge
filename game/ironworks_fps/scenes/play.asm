; =============================================================================
; scenes/play.asm - the game: pad -> steps of the world -> a display list
; =============================================================================
; The world moves in steps of 1/30 s. A picture is up for two display frames, so there is
; one step a picture; a picture that was up longer is followed by as many steps as it
; took (three at most), and a PAL console's frames count for more (6 to 5): the game runs at
; one speed everywhere.
.scope play
.include "engine_state_play.inc"    ; GENERATED - this scene's map
.include "sffx_cockpit.asm"
.include "fpw_world.asm"
.include "fpw_body.asm"
.include "fpw_ray.asm"

.assert US_ZT < (31 << 8) && US_I_ON < (31 << 8) && US_A_KIND < (31 << 8) && US_S_T < (31 << 8), error, "play: its arrays must lie in low WRAM"

enter:
    .a16
    .i16
    stz z:US_ARMED
    stz z:US_PAD
    stz z:US_WAS
    stz z:US_PRESS
    stz z:US_ACC
    stz a:US_TOOK + 2
    stz a:US_TOOK + 6
    stz z:US_DRAWN
    stz z:US_S
    stz z:US_C
    stz z:US_VIS
    stz z:US_HERE
    stz a:US_MSGT
    stz a:US_GLOW
    stz a:US_REPORT
    lda #0
    sta f:US_LOST_LONG
    jsr title_begin
    lda #^(chip_data + (IW_FRAME - SF_SFFX_DATA))
    ldy #.loword(chip_data + (IW_FRAME - SF_SFFX_DATA))
    jmp sfv_arm

exit:
    .a16
    .i16
    lda z:ES_SFV_PROB
    sta f:US_RPT_LONG + HR_PROB
    lda z:ES_SFV_SHOWN
    sta f:US_RPT_LONG + HR_SHOWN
    lda f:ES_SFV_DIAG_LONG + SFV_D_SLOW
    sta f:US_RPT_LONG + HR_SLOW
    lda f:ES_SFV_DIAG_LONG + SFV_D_LATE
    sta f:US_RPT_LONG + HR_LATE
    lda f:ES_SFV_DIAG_LONG + SFV_D_FAILS
    sta f:US_RPT_LONG + HR_FAILS
    lda f:ES_SFV_DIAG_LONG + SFV_D_WORST
    sta f:US_RPT_LONG + HR_WORST
    lda f:ES_SFV_DIAG_LONG + SFV_D_ERROR
    sta f:US_RPT_LONG + HR_ERROR
    lda f:ES_SFV_DIAG_LONG + SFV_D_END + 0
    sta f:US_RPT_LONG + HR_NMI
    lda f:ES_SFV_DIAG_LONG + SFV_D_END + 4
    sta f:US_RPT_LONG + HR_END
    jsr sfv_verify
    sta f:US_RPT_LONG + HR_DIFF
    jmp sfv_disarm

tick:
    .a16
    .i16
    lda z:US_ARMED
    bne @running
    ; ---- the first tick (never enter: a scene switch masks the IRQ after it)
    inc z:US_ARMED
    jsr sfv_start
    lda f:ES_SM_FRAME_LONG
    sta z:US_LASTF
    lda #SFV_V_BOTTOM
    jsr irq_arm_v
    sep #$20
    .a8
    lda #((1 << 7) | (1 << 5) | 1)  ; NMI + V-IRQ + auto-joypad
    sta a:$4200
    rep #$20
    .a16
@running:
    .a16
    lda z:ES_SFV_PROB               ; the chip failed, or the player is done: the report
    ora a:US_REPORT
    bne @leave
    lda z:ES_INP_CUR                ; a button that is down between two steps counts too
    ora z:US_PAD
    sta z:US_PAD
    jsr sfv_can_build
    bcs @figures
    jsr stopwatch
    sta z:US_BEGAN
    jsr clock
    jsr stopwatch
    ldx #0
    jsr took
    jsr stopwatch
    sta z:US_BEGAN
    lda z:ES_SFV_GO
    and #1
    jsr sffx_dl_begin
    jsr draw
    jsr sffx_dl_end
    php                             ; WIDTH-RISK: one byte, pulled below; C = did it fit
    stx a:US_LIST
    jsr stopwatch
    ldx #4
    jsr took
    plp
    jsr sfv_submit
@figures:
    .a16
    jmp figures
@leave:
    .a16
    sep #$20
    .a8
    SM_SWITCH "PLAY", "STATUS"
    rep #$20
    .a16
    rts

; what the 65816 spends, in lines of the picture (262 a display frame), interrupts and all: the
; tests and tools/iwf_film.py read it. A = now
; TICK: ok -- a measurement; nothing in the game waits for it
stopwatch:
    .a16
    .i16
    lda f:ES_SM_FRAME_LONG
    sta a:SFFX_MULA
    lda #262
    sta a:SFFX_MULB
    jsr sfv_vcount
    cmp #225                        ; the count goes up where VBlank begins
    bcc :+
    sbc #262
:   clc
    adc a:SFFX_MULR
    rts
; A = now, X = 0 the steps, 4 the list: the last and the most
took:
    .a16
    .i16
    sec
    sbc z:US_BEGAN
    bmi :+                          ; (begun inside VBlank, before the frame was counted)
    sta a:US_TOOK, x
    cmp a:US_TOOK + 2, x
    bcc :+
    sta a:US_TOOK + 2, x
:   rts

; as many steps as time has passed for
; TICK: ok -- this is the conversion from display frames to steps: a frame is 5 tenths of
; a step at 60 a second and 6 at 50
clock:
    .a16
    .i16
    lda f:ES_SM_FRAME_LONG
    tax
    sec
    sbc z:US_LASTF
    stx z:US_LASTF
    cmp #7
    bcc :+
    lda #6
:   sta z:US_T
    asl a
    asl a
    adc z:US_T
    tay
    lda f:ES_SFV_DIAG_LONG + SFV_D_HZ
    cmp #60
    bcs :+
    tya
    adc z:US_T
    tay
:   tya
    clc
    adc z:US_ACC
    sta z:US_ACC
@step:
    .a16
    lda z:US_ACC
    cmp #10
    bcc @done
    sbc #10
    sta z:US_ACC
    lda z:US_WAS
    eor #$FFFF
    and z:US_PAD
    sta z:US_PRESS
    lda z:US_PAD
    sta z:US_WAS
    ldx z:US_MODE
    jsr (mode_steps, x)
    lda z:ES_INP_CUR
    sta z:US_PAD
    bra @step
@done:
    .a16
    rts

mode_steps:
    .word title_step, play_step, pause_step, dead_step, leave_step, end_step

.include "walk.asm"
.include "weapon.asm"
.include "actors.asm"
.include "warden.asm"
.include "items.asm"
.include "fx.asm"
.include "modes.asm"
.include "draw.asm"
.include "figures.asm"
.endscope
