; =============================================================================
; play scene — one rotozoom, two CPUs, the measured difference on screen
; =============================================================================
; The image pipeline, one image at a time:
;
;   DRAW     into the BACK bitmap. SA-1 mode: one sa1_call(sa1d_job) and the
;            S-CPU only polls. CPU mode: SA1D_CPU_SLICE rows per tick on the
;            S-CPU itself, through the same kernel (D = its DP block).
;   PRESENT  when the draw is done AND the previous present has finished:
;            the bitmaps swap, and the NMI hook converts the new front one
;            half per VBlank (character conversion type 1 -> GP-DMA -> CHR).
;   MEASURE  every 4 images, frames per image x10 from the NMI's own frame
;            counter, filed under whichever CPU drew them.
;
; A switches the CPU at the next image boundary (the window restarts).
.scope play
.include "engine_state_play.inc"    ; GENERATED — this scene's map
.include "sa1d_bg.asm"

TS_ANG_BASE = SA1D_ANG_RATE * TS_ONE
TXT_ATTR = (7 << 10) | (1 << 13)    ; BG3 palette 7, priority (over BG1)

HUD_ROW_TITLE = 1
HUD_ROW_SA1   = 23
HUD_ROW_CPU   = 24
HUD_ROW_SPD   = 25
HUD_ROW_NOW   = 26
HUD_VAL_C     = 25                  ; the four digits' column
HUD_LBL_C     = 2

JOB_IDLE = 0
JOB_DRAW = 1
JOB_DONE = 2                        ; drawn; waiting for the present to free

; --- enter: forced blank + NMI masked (scene_mgr contract) ------------------
enter:
    .a16
    .i16
    jsr sa1d_bg_arm             ; BG1 palette, CHR cleared, the static map
    sep #$20
    .a8
    lda #ES_C_TEXT_PAL
    sta a:$2121                 ; CGADD = the HUD's BG3 palette
    stz a:$2122                 ; colour 0 (transparent)
    stz a:$2122
    stz a:$2122                 ; colour 1: black (the glyph shadow)
    stz a:$2122
    lda #$B5                    ; colour 2: mid grey
    sta a:$2122
    lda #$56
    sta a:$2122
    lda #$FF                    ; colour 3: white
    sta a:$2122
    lda #$7F
    sta a:$2122
    lda #ES_V_SA1D_MAP_SC_BASE
    sta a:$2107                 ; BG1SC: 32x32
    lda #ES_V_TEXT_MAP_SC_BASE
    sta a:$2109                 ; BG3SC
    lda #ES_V_TEXT_CHR_NBA
    sta a:$210C                 ; BG34NBA: BG3 chr
    stz a:$2111                 ; BG3HOFS (write-twice)
    stz a:$2111
    stz a:$2112                 ; BG3VOFS
    stz a:$2112
    lda #$09
    sta a:$2105                 ; BGMODE 1 (BG1 4bpp), BG3 priority high
    lda #$05
    sta a:$212C                 ; TM: BG1 + BG3
    rep #$20
    .a16
    ldx #ES_V_TEXT_CHR
    ldy #.loword(font_bin)
    lda #^font_bin
    jsr text_upload_font
    lda #TXT_ATTR
    ldx #ES_V_TEXT_MAP
    ldy #ES_V_TEXT_MAP_WORDS
    jsr text_clear_map
    ; ---- the static HUD ---------------------------------------------------
    lda #TXT_ATTR
    sta z:ES_TXT_TMP
    sep #$20
    .a8
    lda #^s_title
    sta z:ES_TXT_PTR + 2        ; every string shares the RODATA bank
    rep #$20
    .a16
    lda #.loword(s_title)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_TITLE * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_sa1)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_SA1 * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_cpu)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_CPU * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_spd)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_SPD * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_now)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_NOW * 32 + HUD_LBL_C)
    jsr puts
    ; ---- state: every word state.toml declares, written before read -------
    lda #SA1D_ENG_SA1
    sta z:US_ENG
    stz z:US_REQ
    stz z:US_JOB
    stz z:US_ROWS_LEFT
    stz z:US_FRONT
    stz z:US_PHASE
    stz z:US_ANGF
    stz z:US_N4
    stz z:US_FPI_SA1
    stz z:US_FPI_CPU
    stz z:US_IMAGES
    stz z:US_HUD
    stz z:US_TS_ACC
    stz z:US_TS_STEP
    lda a:ES_SM_FRAME
    sta z:US_T4
    sta z:US_LASTF
    jmp start_image

; --- puts: A = a string's low word (bank already in ES_TXT_PTR+2), X = cell -
puts:
    .a16
    .i16
    sta z:ES_TXT_PTR
    jmp text_puts

exit:
    .a16
    .i16
    rts

; --- tick -------------------------------------------------------------------
tick:
    .a16
    .i16
    ; ---- the angle: one timebase step per frame ELAPSED since the last
    ; tick (an S-CPU-mode tick spans many frames; the turn rate per real
    ; second must not depend on who draws)
    lda a:ES_SM_FRAME
    sec
    sbc z:US_LASTF
    beq ang_done
    cmp #64
    bcc :+
    lda #64                     ; bound the catch-up loop
:   tax
ang_loop:
    .a16
    phx
    TS_STEP z:US_TS_ACC, TS_ANG_BASE
    clc
    adc z:US_ANGF
    sta z:US_ANGF
    plx
    dex
    bne ang_loop
ang_done:
    .a16
    lda a:ES_SM_FRAME
    sta z:US_LASTF
    lda z:ES_INP_PRESS
    and #JOY_A
    beq :+
    lda #1
    sta z:US_REQ
:   lda z:US_JOB
    cmp #JOB_DRAW
    bne @check_done
    lda z:US_ENG
    beq @cpu_slice
    jsr sa1_poll                ; SA-1 mode: has the job published done?
    bne @hud
    bra @drawn
@cpu_slice:
    .a16
    lda z:US_PHASE              ; the S-CPU draws only once the present has
    bne @hud                    ;   finished: its overrunning tick would hold
    jsr cpu_slice               ;   off the NMI hook between the two halves
    lda z:US_ROWS_LEFT
    bne @hud
@drawn:
    .a16
    lda #JOB_DONE
    sta z:US_JOB
@check_done:
    .a16
    lda z:US_JOB
    cmp #JOB_DONE
    bne @hud
    lda z:US_PHASE              ; the previous present still converting?
    bne @hud
    jsr image_done
@hud:
    .a16
    jmp hud_tick

; --- cpu_slice: SA1D_CPU_SLICE rows on the S-CPU ----------------------------
cpu_slice:
    .a16
    .i16
    lda #SA1D_CPU_SLICE
    sta z:ES_SA1D_KC + K_ROWS
    lda z:US_ROWS_LEFT
    sec
    sbc #SA1D_CPU_SLICE
    sta z:US_ROWS_LEFT
    phd
    lda #ES_SA1D_KC             ; REG-LINT: ok — the kernel block: plain DP
    tcd                         ;   RAM, and only the kernel runs under it
    jsr rz_rows
    pld
    rts

; --- image_done: swap, present, measure, maybe switch, start the next ------
image_done:
    .a16
    .i16
    lda z:US_FRONT
    eor #1
    sta z:US_FRONT              ; the drawn (back) bitmap is the front now
    lda #1
    sta z:US_PHASE              ; the NMI hook presents it, half per VBlank
    inc z:US_IMAGES
    ; ---- measure: frames for 4 images, x10 / 4 = x5 / 2 -------------------
    lda z:US_N4
    inc a
    sta z:US_N4
    cmp #4
    bcc @switch
    stz z:US_N4
    lda a:ES_SM_FRAME
    tax
    sec
    sbc z:US_T4
    stx z:US_T4
    sta z:ES_TXT_PTR            ; borrowed scratch (no string in flight)
    asl a
    asl a
    clc
    adc z:ES_TXT_PTR            ; x5
    lsr a                       ; / 2
    ldx z:US_ENG
    beq :+
    sta z:US_FPI_SA1
    bra @switch
:   sta z:US_FPI_CPU
@switch:
    .a16
    lda z:US_REQ
    beq @next
    stz z:US_REQ
    lda z:US_ENG
    eor #1
    sta z:US_ENG
    stz z:US_N4                 ; a fresh window for the new CPU
    lda a:ES_SM_FRAME
    sta z:US_T4
@next:
    .a16
    ; fall through
; --- start_image: aim the kernel at the back bitmap, start the draw --------
start_image:
    .a16
    .i16
    lda z:US_ANGF
    lsr a
    lsr a
    lsr a
    lsr a
    and #255
    tay                         ; Y = the angle
    ldx #.loword(ES_B_SA1D_BMP1_LONG)
    lda z:US_FRONT
    beq :+
    ldx #.loword(ES_B_SA1D_BMP0_LONG)
:   lda z:US_ENG
    beq @cpu
    ; ---- SA-1: the whole image is one job ---------------------------------
    sty a:ES_I_SA1D_K + K_ANG
    sta a:ES_I_SA1D_K + K_ENG
    stx a:ES_I_SA1D_K + K_OUT
    lda #RZ_ROWS
    sta a:ES_I_SA1D_K + K_ROWS
    sep #$20
    .a8
    lda #ES_B_SA1D_BMP0_BANK
    sta a:ES_I_SA1D_K + K_OUT + 2
    rep #$20
    .a16
    lda #JOB_DRAW
    sta z:US_JOB
    lda #sa1d_job
    jmp sa1_call
@cpu:
    .a16
    sty z:ES_SA1D_KC + K_ANG
    stz z:ES_SA1D_KC + K_ENG
    stx z:ES_SA1D_KC + K_OUT
    sep #$20
    .a8
    lda #ES_B_SA1D_BMP0_BANK
    sta z:ES_SA1D_KC + K_OUT + 2
    rep #$20
    .a16
    lda #RZ_ROWS
    sta z:US_ROWS_LEFT
    lda #JOB_DRAW
    sta z:US_JOB
    phd
    lda #ES_SA1D_KC             ; REG-LINT: ok — the kernel block: plain DP
    tcd                         ;   RAM, and only the kernel runs under it
    jsr rz_setup
    pld
    rts

; --- hud_tick: one run per frame, round robin --------------------------------
; TICK: ok — paced by bg_text's one-run-per-VBlank queue, which IS per frame
; bg_text's queue takes ONE run of up to 4 cells per VBlank; four lines share
; it in turn, so each value is at most 4 frames stale.
hud_tick:
    .a16
    .i16
    lda z:US_HUD
    inc a
    and #3
    sta z:US_HUD
    lda #TXT_ATTR
    sta z:ES_TXT_TMP
    lda z:US_HUD
    beq @sa1
    cmp #1
    beq @cpu
    cmp #2
    beq @spd
    ; ---- 3: the CPU now drawing ("SA-1" / "SNES") --------------------------
    ldx #.loword(s_eng_sa1)
    lda z:US_ENG
    bne :+
    ldx #.loword(s_eng_cpu)
:   lda a:0, x
    sta z:ES_TXT_PTR
    lda a:2, x
    tax
    lda z:ES_TXT_PTR            ; A = chars 0-1, X = chars 2-3
    jsr queue4
    rts
@sa1:
    .a16
    lda z:US_FPI_SA1
    ldx #(ES_V_TEXT_MAP + HUD_ROW_SA1 * 32 + HUD_VAL_C)
    bra @dec
@cpu:
    .a16
    lda z:US_FPI_CPU
    ldx #(ES_V_TEXT_MAP + HUD_ROW_CPU * 32 + HUD_VAL_C)
    bra @dec
@spd:
    .a16
    lda z:US_FPI_CPU
    ldx z:US_FPI_SA1
    jsr sa1d_speedup
    ldx #(ES_V_TEXT_MAP + HUD_ROW_SPD * 32 + HUD_VAL_C)
@dec:
    .a16
    phx
    jsr bcd16
    plx
    jmp text_queue_hex4

; --- queue4: four ASCII chars (A = 0-1, X = 2-3) to the NOW line ------------
; One 4-cell run staged straight into bg_text's VBlank queue — the same four
; fields text_queue_hex4 fills (text_queue_cell stages a single cell, and a
; second call would replace the first).
queue4:
    .a16
    .i16
    phx
    pha
    and #$00FF
    jsr glyph
    sta z:TXT_Q_WORDS + 0
    pla
    xba
    and #$00FF
    jsr glyph
    sta z:TXT_Q_WORDS + 2
    pla
    pha
    and #$00FF
    jsr glyph
    sta z:TXT_Q_WORDS + 4
    pla
    xba
    and #$00FF
    jsr glyph
    sta z:TXT_Q_WORDS + 6
    lda #(ES_V_TEXT_MAP + HUD_ROW_NOW * 32 + HUD_VAL_C)
    sta z:TXT_Q_VMADD
    sep #$20
    .a8
    lda #4
    sta z:TXT_Q_COUNT
    lda #1
    sta z:TXT_Q_DIRTY           ; last: the NMI reads a complete run
    rep #$20
    .a16
    rts
glyph:
    .a16
    sec
    sbc #' '
    ora #TXT_ATTR
    rts

; --- bcd16: A = the binary value (< 10000) as packed BCD -------------------
; Double-dabble with decimal-mode adds: shift the value out from the top, one
; bit at a time, into a BCD accumulator that doubles itself (adc in D mode).
bcd16:
    .a16
    .i16
    sta z:ES_TXT_PTR
    lda #0
    ldx #16
    sed
@bit:
    .a16
    asl z:ES_TXT_PTR            ; C = the next bit, top first
    pha
    adc 1, s                    ; A = 2A + C, in decimal
    ply                         ; drop the copy (C survives a pull)
    dex
    bne @bit
    cld
    rts

.segment "RODATA"
s_title:   .byte "SA-1 ROTOZOOM  CHAR CONV 1", 0
s_sa1:     .byte "SA-1 FRAMES/IMAGE X10", 0
s_cpu:     .byte "SNES FRAMES/IMAGE X10", 0
s_spd:     .byte "SPEED-UP X10", 0
s_now:     .byte "DRAWING (A SWITCHES)", 0
s_eng_sa1: .byte "SA-1"
s_eng_cpu: .byte "SNES"
.segment "CODE"
.endscope
