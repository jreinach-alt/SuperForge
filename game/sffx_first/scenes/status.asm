; =============================================================================
; scenes/status.asm - the stages 1-5, 7 and 8, and the result
; =============================================================================
; One stage a tick, each of them a routine that comes back with C = 0 (its line then
; reads OK) or C = 1 (it has written what was wrong; the headline names the stage and
; nothing after it runs). The text is a map in WRAM; NMI copies it when it changed,
; and a stage starts only after its own line has been on the screen for a frame.
;
; Every wait for the chip has a bound, and while one runs, or a sum, NMI is served
; and the picture stands. There is no STP, and the only WAI is the main loop's, one
; display frame long.
.scope status
.include "engine_state_status.inc"  ; GENERATED - this scene's map

.assert .loword(ES_FR_MAP) + 28 * 64 > .loword(ES_FR_MAP), error, "the text map crosses a bank"
FR_Q_REGS = $4300 + ES_H_FR_TEXT_CH * 16
FR_RAM_BANK = ^ES_X_SFX_FRAMES_LONG     ; $70, and the one after it

; WIDTH-RISK: A16/I16 in and out, no width change
.macro FR_PRINT str, row, col
    ldx #FR_AT(row, col)
    ldy #.loword(str)
    jsr puts
.endmacro

; =============================================================================
; the scene
; =============================================================================
; MAIN's: the text and the run's variables, from nothing. A16 I16
boot:
    .a16
    .i16
    ldx #(28 * 64 - 2)
    lda #FR_ATTR
:   sta f:ES_FR_MAP_LONG, x
    dex
    dex
    bpl :-
    stz z:US_DIRTY
    stz z:US_FAILED
    stz z:US_FREE
    stz z:US_CPI
    stz z:US_HOLD
    stz z:US_LATE
    stz z:US_NOTE
    stz z:US_STALL
    lda #1
    sta z:US_STAGE
    stz z:US_CNT
:   lda z:US_CNT
    jsr name_line
    inc z:US_CNT
    lda z:US_CNT
    cmp #FR_STAGES
    bcc :-
    rts

enter:
    .a16
    .i16
    lda #20                         ; the boot's fade
    sta z:US_SETTLE
    sep #$20
    .a8
    lda #ES_C_BACKDROP_COLOR
    sta a:$2121
    stz a:$2122
    stz a:$2122
    lda #ES_C_TEXT_PAL
    sta a:$2121
    ldx #0
:   lda f:text_pal, x
    sta a:$2122
    inx
    cpx #8
    bcc :-
    lda #ES_V_TEXT_MAP_SC_BASE
    sta a:$2109
    lda #ES_V_TEXT_CHR_NBA
    sta a:$210C
    stz a:$2111
    stz a:$2111
    lda #<-1
    sta a:$2112
    sta a:$2112
    lda #$09                        ; mode 1, BG3 in front
    sta a:$2105
    lda #$04                        ; BG3 alone
    sta a:$212C
    rep #$20
    .a16
    ldx #ES_V_TEXT_CHR
    ldy #.loword(font_bin)
    lda #^font_bin
    jsr text_upload_font
    lda #FR_ATTR
    ldx #ES_V_TEXT_MAP
    ldy #ES_V_TEXT_MAP_WORDS
    jsr text_clear_map
    lda z:US_FREE
    beq :+
    jsr say_flight
:   lda #ES_V_TEXT_MAP              ; (VMAIN: word steps, from text_clear_map)
    sta a:$2116
    ldx #0
:   lda f:ES_FR_MAP_LONG, x
    sta a:$2118
    inx
    inx
    cpx #(28 * 64)
    bcc :-
    stz z:US_DIRTY
    rts

exit:
    .a16
    .i16
    rts

; from sm_nmi_hook: the text, if it changed. A8 I16
text_nmi:
    .a8
    .i16
    lda z:US_DIRTY
    beq @no
    stz z:US_DIRTY
    lda #$80
    sta a:$2115
    ldx #ES_V_TEXT_MAP
    stx a:$2116
    ldx #.loword(ES_FR_MAP)
    stx a:FR_Q_REGS + 2
    lda #ES_FR_MAP_BANK
    sta a:FR_Q_REGS + 4
    ldx #(28 * 64)
    stx a:FR_Q_REGS + 5
    lda #ES_H_FR_TEXT_DMAP
    sta a:FR_Q_REGS + 0
    lda #ES_H_FR_TEXT_BBAD
    sta a:FR_Q_REGS + 1
    lda #(1 << ES_H_FR_TEXT_CH)
    sta a:$420B
@no:
    .a8
    rts

tick:
    .a16
    .i16
    lda z:US_SETTLE
    beq :+
    dec z:US_SETTLE
    rts
:   lda z:US_STAGE
    cmp #FR_DONE
    bcs @result
    jsr running
    lda z:US_STAGE
    cmp #6
    beq @fly
    asl a
    tax
    jsr (stages - 2, x)
    bcs @failed
    jsr stage_ok
    inc z:US_STAGE
    lda z:US_STAGE
    cmp #FR_DONE
    bcc :+
    jsr verdict
:   jmp show_text
@failed:
    .a16
    jsr fail
    jmp show_text
@result:                            ; it stands until the power goes
    .a16
    lda z:US_FAILED
    bne @rts
    lda z:ES_INP_PRESS
    and #JOY_START
    beq @rts
    lda #1
    sta z:US_FREE
@fly:
    .a16
    sep #$20
    .a8
    SM_SWITCH "STATUS", "FLY"
    rep #$20
    .a16
@rts:
    .a16
    rts

stages:
    .word stage_rom, stage_ram, stage_chip, stage_job, stage_picture
    .word 0, stage_abort, stage_after

; on the screen before going on: the map goes up in the next VBlank, and is seen in
; the frame after that
show_text:
    .a16
    .i16
    lda #1
    sta z:US_DIRTY
    jsr sm_frame_sync
    jmp sm_frame_sync

running:
    .a16
    .i16
    FR_PRINT s_running, FR_HEAD, FR_COL
    lda z:US_STAGE
    ldx #FR_AT(FR_HEAD, FR_COL + 15)
    jsr digit
    jsr stage_cell
    ldy #.loword(s_dots)
    jsr puts
    jmp show_text

stage_ok:
    .a16
    .i16
    jsr stage_cell
    lda z:US_STAGE
    cmp #7
    bne :+
    lda z:US_NOTE
    beq :+
    ldy #.loword(s_untested)
    jmp puts
:   ldy #.loword(s_okay)
    jmp puts

; All eight have run. Too many late pictures did not stop them, and are a PROBLEM
; now; a chip too fast for stage 7 is a note.
verdict:
    .a16
    .i16
    lda z:US_LATE
    cmp #HALL_LATE_MAX + 1
    bcc @ok
    FR_PRINT s_problem, FR_HEAD, FR_COL
    lda #6
    sta z:US_FAILED
    dec a
    ldx #FR_AT(FR_HEAD, FR_COL + 9)
    jsr name_at
    FR_PRINT s_latehead, FR_HEAD, FR_COL + 20
    lda z:US_LATE
    jsr dec3
    FR_PRINT s_toolate, FR_DETAIL, FR_COL
    FR_PRINT s_photo, FR_PHOTO, FR_COL
    bra @note
@ok:
    .a16
    FR_PRINT s_ok, FR_HEAD, FR_COL
    FR_PRINT s_photo, FR_PHOTO_OK, FR_COL
    FR_PRINT s_start, FR_PROMPT, FR_COL
@note:
    .a16
    lda z:US_NOTE
    beq :+
    FR_PRINT s_fast, FR_NOTE, FR_COL
    FR_PRINT s_fast2, FR_NOTE + 1, FR_COL
:   rts

; US_STAGE has failed: the headline, its line, and the ones that will not run
fail:
    .a16
    .i16
    FR_PRINT s_problem, FR_HEAD, FR_COL
    lda z:US_STAGE
    sta z:US_FAILED
    dec a
    ldx #FR_AT(FR_HEAD, FR_COL + 9)
    jsr name_at
    jsr stage_cell
    ldy #.loword(s_failed)
    jsr puts
:   inc z:US_STAGE
    lda z:US_STAGE
    cmp #FR_DONE
    bcs :+
    jsr stage_cell
    ldy #.loword(s_notrun)
    jsr puts
    bra :-
:   FR_PRINT s_photo, FR_PHOTO, FR_COL
    rts

; =============================================================================
; 1: the ROM's sum
; =============================================================================
stage_rom:
    .a16
    .i16
    jsr sum_rom
    ldx #FX_SUM
    jsr compare_sum
    bcs @wrong
    lda f:first_exp + FX_SUM + 4    ; the stamp itself: its complement
    eor #$FFFF
    cmp z:US_S1
    bne @wrong
    lda f:first_exp + FX_SUM + 6
    eor #$FFFF
    cmp z:US_S2
    bne @wrong
    ldx #FR_AT(FR_FIRST + 0, FR_VALUE + 4)
    jsr put_sum
    clc
    rts
@wrong:
    .a16
    FR_PRINT s_romsum, FR_DETAIL, FR_COL
    jsr say_sums
    sec
    rts

; Every byte of the image through $00-$3F:$8000-$FFFF, except the 32 that hold the
; sum. A = 2 x A + (its old bit 15) + the next word; every 32 bytes US_S2 += A. The
; first catches any one changed word, the second words that changed places.
sum_rom:
    .a16
    .i16
    stz z:US_S1
    stz z:US_S2
    stz z:US_CNT
@bank:
    .a16
    ldx #$8000
    ldy #(4 << 8)                   ; 1,024 x 32 bytes
    lda z:US_CNT
    cmp #^first_exp
    bne :+
    ldx #ES_R_FIRST_EXP_ADDR + 32
    dey
:   jsr sum_blocks
    inc z:US_CNT
    lda z:US_CNT
    cmp #HALL_ROM_BANKS
    bcc @bank
    rts

; In: A = the bank, X = the address, Y = blocks of 32 bytes. Goes on from
; US_S1/US_S2. A16 I16. Clobbers A, X, Y
sum_blocks:
    .a16
    .i16
    phb                             ; WIDTH-RISK: 8-bit pushes and pulls of DB
    sep #$20
    .a8
    pha
    plb
    rep #$20
    .a16
    lda z:US_S1
@block:
    .a16
    .repeat 16, I
    asl a
    adc a:I * 2, x
    .endrepeat
    sta z:US_S1
    clc
    adc z:US_S2
    sta z:US_S2
    txa
    clc
    adc #32
    tax
    lda z:US_S1
    dey
    bne @block
    plb
    rts

; the sum of frame store A (0, 1): tiles and palette, 32,768 bytes
sum_store:
    .a16
    .i16
    stz z:US_S1
    stz z:US_S2
    lsr a
    lda #FR_RAM_BANK
    ldx #.loword(ES_X_SFX_FRAMES)
    bcc :+
    lda #FR_RAM_BANK + 1
    ldx #.loword(ES_X_SFX_FRAMES_LONG + ES_X_SFX_FRAMES_BUF_BYTES)
:   ldy #(4 << 8)
    bra sum_blocks

; X = where first_exp has the right one. C = 1: another. Keeps X in US_WANT
compare_sum:
    .a16
    .i16
    stx z:US_WANT
    lda f:first_exp, x
    cmp z:US_S1
    bne :+
    lda f:first_exp + 2, x
    cmp z:US_S2
    bne :+
    clc
    rts
:   sec
    rts

; "READ xxxxxxxx" / "WANT xxxxxxxx" under the first line of detail
say_sums:
    .a16
    .i16
    FR_PRINT s_read, FR_DETAIL + 1, FR_COL
    ldx #FR_AT(FR_DETAIL + 1, FR_COL + 5)
    jsr put_sum
    FR_PRINT s_want, FR_DETAIL + 2, FR_COL
    ldx z:US_WANT
    lda f:first_exp + 2, x
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    lda f:first_exp, x
    ldx #FR_AT(FR_DETAIL + 2, FR_COL + 5)
    jsr hex4
    pla
    jmp hex4

put_sum:
    .a16
    .i16
    lda z:US_S1
    jsr hex4
    lda z:US_S2
    jmp hex4

; =============================================================================
; 2: cart RAM
; =============================================================================
; All 128 KB, written whole and then read whole, twice. The chip has not been
; started since power-on or RESET, so this is the one place that writes cart RAM
; without sffx_start or sffx_store, and before the chip has been asked anything.
stage_ram:
    .a16
    .i16
    lda #FR_P_STEP
    sta z:US_NUM
    lda #FR_P_START
    jsr fill
    lda #FR_P_START
    jsr verify
    bcs @wrong
    lda #FR_Q_STEP
    sta z:US_NUM
    lda #FR_Q_START
    jsr fill
    lda #FR_Q_START
    jsr verify
    bcs @wrong
    rts
@wrong:
    .a16
    jsr say_differs
    sec
    rts

fill:
    .a16
    .i16
    phb
    pea .loword((FR_RAM_BANK + 1) << 8 | FR_RAM_BANK)
    plb                             ; the first bank...
    jsr @one
    plb                             ; ...the second
    jsr @one
    plb
    rts
@one:
    .a16
    ldx #0
:   sta a:0, x
    clc
    adc z:US_NUM
    inx
    inx
    bne :-
    rts

; the list area, as fill does it. In: A = its first word's, US_NUM = the step. The
; other place that writes cart RAM directly: the caller knows the chip is idle
fill_list:
    .a16
    .i16
    phb
    pea .loword(ES_X_SFX_LIST_BANK << 8 | ES_X_SFX_LIST_BANK)
    plb
    plb
    ldx #.loword(ES_X_SFX_LIST)
    ldy #ES_X_SFX_LIST_SIZE / 2
:   sta a:0, x
    clc
    adc z:US_NUM
    inx
    inx
    dey
    bne :-
    plb
    rts

verify:
    .a16
    .i16
    ldx #0
    ldy #$8000                      ; words in a bank
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    lda #FR_RAM_BANK
    sta z:US_BANK
    pla
    jsr verify_words
    bcs :+
    inc z:US_BANK
    ldx #0
    ldy #$8000
    jmp verify_words
:   rts

; In: A = the first word's pattern, US_NUM = the step, US_BANK:X = where, Y = words.
; C = 0: all there, A = the next word's. C = 1: US_BANK:US_LO, US_GOT, US_WANT
verify_words:
    .a16
    .i16
    phb                             ; WIDTH-RISK: 8-bit push and pulls of DB
    pei (US_BANK)
    plb                             ; the bank; its high byte stays pushed
:   cmp a:0, x
    bne @bad
    clc
    adc z:US_NUM
    inx
    inx
    dey
    bne :-
    sta z:US_WANT
    sep #$20
    .a8
    pla                             ; (that high byte)
    rep #$20
    .a16
    plb
    lda z:US_WANT
    clc
    rts
@bad:
    .a16
    sta z:US_WANT
    stx z:US_LO
    lda a:0, x
    sta z:US_GOT
    sep #$20
    .a8
    pla
    rep #$20
    .a16
    plb
    sec
    rts

; "AT 70XXXX" / "READ XXXX WANT XXXX"
say_differs:
    .a16
    .i16
    FR_PRINT s_at, FR_DETAIL, FR_COL
    lda z:US_BANK
    ldx #FR_AT(FR_DETAIL, FR_COL + 11)
    jsr hex2
    lda z:US_LO
    jsr hex4
    FR_PRINT s_read, FR_DETAIL + 1, FR_COL
    lda z:US_GOT
    ldx #FR_AT(FR_DETAIL + 1, FR_COL + 5)
    jsr hex4
    FR_PRINT s_want, FR_DETAIL + 2, FR_COL
    lda z:US_WANT
    ldx #FR_AT(FR_DETAIL + 2, FR_COL + 5)
    jmp hex4

; =============================================================================
; 3: is it our chip?
; =============================================================================
stage_chip:
    .a16
    .i16
    ldy #.loword(s_core)            ; what it says when this is not our core
    lda a:SFFX_ID
    cmp #('S' | ('F' << 8))
    bne @wrong
    lda a:SFFX_ID + 2
    cmp #('X' | (FR_VERSION << 8))
    bne @wrong
    ldy #.loword(s_notidle)
    lda a:SFFX_STATUS
    and #SFFX_BUSY
    bne @wrong
    jsr sffx_init                   ; the first write to it: PROBE, then ABORT
    lda z:ES_SFX_WHY
    beq @there
    ldy #.loword(s_adapter)
    cmp #SFFX_WHY_ADAPTER
    beq @wrong
    ldy #.loword(s_core)
    bra @wrong
@there:
    .a16
    ldx #0                          ; its multiplier, on numbers that use every bit
:   lda f:products, x
    sta a:SFFX_MULA
    lda f:products + 2, x
    sta a:SFFX_MULB
    lda a:SFFX_MULR
    cmp f:products + 4, x
    bne @times
    lda a:SFFX_MULR + 2
    cmp f:products + 6, x
    bne @times
    txa
    clc
    adc #8
    tax
    cpx #products_end - products
    bcc :-
    ldx #FR_AT(FR_FIRST + 4, FR_VALUE + 4)
    lda a:SFFX_ID + 3               ; its version and build number
    jsr hex2
    inx
    inx
    lda a:SFFX_ID + 5
    jsr hex2
    lda a:SFFX_ID + 6
    jsr hex2
    lda a:SFFX_ID + 7
    jsr hex2
    clc
    rts
@times:
    .a16
    ldy #.loword(s_times)
@wrong:
    .a16
    ldx #FR_AT(FR_DETAIL, FR_COL)
    jsr puts
    FR_PRINT s_read, FR_DETAIL + 1, FR_COL
    ldx #FR_AT(FR_DETAIL + 1, FR_COL + 5)
    ldy #0                          ; ID and BUILD as they read, then STATUS
:   lda a:SFFX_ID, y
    jsr hex2
    iny
    cpy #4
    bcc :-
    inx
    inx
    lda a:SFFX_STATUS
    jsr hex2
    sec
    rts

.define FR_PRODUCT(a_, b_) .loword(a_), .loword(b_), .loword((a_) * (b_)), .hiword((a_) * (b_))
products:
    .word FR_PRODUCT 21845, 13107
    .word FR_PRODUCT -21846, 13107
    .word FR_PRODUCT -32768, -32768
    .word FR_PRODUCT 32767, -1
products_end:

; =============================================================================
; jobs, one at a time
; =============================================================================
; the closed list: run it, and wait. C = 0: done, no error. C = 1: said what
run_job:
    .a16
    .i16
    jsr sffx_start
    bcs @no_start
    stz z:US_CNT
@wait:
    .a16
    jsr sm_frame_sync
    jsr sffx_poll
    bcc @over
    inc z:US_CNT
    lda z:US_CNT
    cmp #FR_FRAMES
    bcc @wait
    jsr sffx_abort
@no_start:
    .a16
    FR_PRINT s_silent, FR_DETAIL, FR_COL
    sec
    rts
@over:
    .a16
    cmp #0
    bne say_error
    clc
    rts

; A = the chip's error code. C = 1
say_error:
    .a16
    .i16
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    FR_PRINT s_error, FR_DETAIL, FR_COL
    pla
    ldx #FR_AT(FR_DETAIL, FR_COL + 11)
    jsr digit
    sec
    rts

; Is stage 2's second pattern still in a claim's bytes from..to? As verify_words
.macro FR_GUARD claim, from, to
    lda #.loword(FR_Q_START + ((.ident(.concat(claim, "_OFS")) + (from)) / 2) * FR_Q_STEP)
    ldx #.ident(.concat(claim, "_BANK"))
    stx z:US_BANK
    ldx #.ident(claim) + (from)
    ldy #((to) - (from)) / 2
    jsr verify_words
.endmacro

; =============================================================================
; 4: the smallest job there is: four lines of Mode 7 tables
; =============================================================================
stage_job:
    .a16
    .i16
    lda #0
    jsr sffx_dl_begin
    SFFX_CMD SFFX_TABLES, 0, 0, ES_X_SFX_LIST_PTR + SFFX_MTX_AT
    phx
    ldx #30                         ; its parameters, where a matrix would be
:   lda f:table_job, x
    sta f:ES_SFX_SHADOW_LONG + SFFX_MTX_AT, x
    dex
    dex
    bpl :-
    plx
    lda z:ES_SFX_MTX
    clc
    adc #32
    sta z:ES_SFX_MTX
    jsr sffx_dl_end
    jsr run_job
    bcs @rts
    jmp check_tables
@rts:
    .a16
    rts

; the whole claim of stage 4's job. C = 1: said where it differs
check_tables:
    .a16
    .i16
    ldx #0                          ; the two tables, byte for byte
    ldy #HALL_TAB_BYTES
    jsr @table
    bcs @rts
    ldx #(4 << 8)
    ldy #HALL_TAB_BYTES
    jsr @table
    bcs @rts
    lda #FR_Q_STEP                  ; and stage 2's pattern between and behind them
    sta z:US_NUM
    FR_GUARD "ES_X_FR_TAB", HALL_TAB_BYTES, (4 << 8)
    bcs @stray
    FR_GUARD "ES_X_FR_TAB", (4 << 8) + HALL_TAB_BYTES, ES_X_FR_TAB_SIZE
    bcs @stray
@rts:
    .a16
    rts
@stray:
    .a16
    jsr say_differs
    sec
    rts
; Y bytes of the claim from X on against the same place in first_exp
@table:
    .a16
    sep #$20
    .a8
:   lda f:ES_X_FR_TAB_LONG, x
    cmp f:first_exp + FX_TABLES, x
    bne @differs
    inx
    dey
    bne :-
    rep #$20
    .a16
    clc
    rts
@differs:
    .a8
    rep #$20
    .a16
    lda f:first_exp + FX_TABLES, x
    and #$00FF
    sta z:US_WANT
    lda f:ES_X_FR_TAB_LONG, x
    and #$00FF
    sta z:US_GOT
    lda #ES_X_FR_TAB_BANK
    sta z:US_BANK
    txa
    clc
    adc #.loword(ES_X_FR_TAB)
    sta z:US_LO
    jsr say_differs
    sec
    rts
table_job:
    .dword ES_X_FR_TAB_OFS | (HALL_TAB_LINES << 24)
    HALL_TAB_PARAMS

; =============================================================================
; 5 and 7: one picture, not shown
; =============================================================================
; X = a list in ROM, as two words at f:pictures. Into store 0
.macro FR_PICTURE_LIST where
    lda #0
    jsr sffx_dl_begin
    SFFX_CMD_FRAME HALL_W, HALL_H, 0
    SFFX_CMD SFFX_PALETTE, 0, 0, HALL_PAL
    SFFX_CMD SFFX_CALL, 0, 0, HALL_SETUP
    SFFX_CMD SFFX_CALL, 0, 0, where
    SFFX_CMD SFFX_DRAW, 0, 0, 0
    jsr sffx_dl_end
.endmacro

FR_PICTURE_BYTES = 6 * 8            ; FR_PICTURE_LIST's commands and END
FR_LIST_START = .loword(FR_Q_START + (ES_X_SFX_LIST_OFS / 2) * FR_Q_STEP)

stage_picture:
    .a16
    .i16
    FR_PICTURE_LIST HALL_FIRST
    jsr run_job
    bcs @rts
    lda #0
    jsr sum_store
    ldx #FX_PICTURE
    jsr compare_sum
    bcs @wrong
    ldx #FR_AT(FR_FIRST + 8, FR_VALUE + 4)
    jsr put_sum
    clc
@rts:
    .a16
    rts
@wrong:
    .a16
    FR_PRINT s_picsum, FR_DETAIL, FR_COL
    jsr say_sums
    sec
    rts

; when to stop it: loops of 72 master clocks. A chip that has finished by then is
; asked again, sooner. In the emulator this picture takes 15 to 18 ms
aborts:
    .word (11 << 8) + 167           ; 10 ms
    .word (5 << 8) + 211            ; 5 ms
    .word (2 << 8) + 85             ; 2 ms
aborts_end:

stage_abort:
    .a16
    .i16
    lda #FR_Q_STEP                  ; the list area gets stage 2's pattern again, for
    sta z:US_NUM                    ;   stage 8 (the chip is idle: stage 6 stopped it)
    lda #FR_LIST_START
    jsr fill_list
    FR_PICTURE_LIST HALL_AFTER
    stz z:US_CPI
@try:
    .a16
    jsr sffx_start
    bcs @silent
    ldx z:US_CPI
    lda f:aborts, x
    tax
    ; A wait has to keep the address lines moving: the cart's ROM memory must not be
    ; selected for longer than 8 us without a break, which it gets when address bit 1
    ; changes. So no loop of two or three bytes, and a register read in it.
:   lda a:$4212                     ; HVBJOY: read, not used
    dex
    bne :-
    jsr sffx_poll
    bcs @running
    cmp #0
    beq :+
    jmp say_error
:   inc z:US_CPI
    inc z:US_CPI
    lda z:US_CPI
    cmp #aborts_end - aborts
    bcc @try
    sta z:US_NOTE                   ; three times too fast: not tested, no fault. The
    bra @sum                        ;   picture it has finished has to be right
@running:
    .a16
    jsr sffx_abort
    jsr sffx_poll
    bcs @silent                     ; it runs on
    jsr run_job                     ; the list still stands in WRAM: the same again
    bcs @rts
@sum:
    .a16
    lda #0
    jsr sum_store
    ldx #FX_AFTER
    jsr compare_sum
    bcs @wrong
    ldx #FR_AT(FR_FIRST + 12, FR_VALUE + 4)
    jsr put_sum
    clc
@rts:
    .a16
    rts
@wrong:
    .a16
    FR_PRINT s_picsum, FR_DETAIL, FR_COL
    jsr say_sums
    sec
    rts
@silent:
    .a16
    FR_PRINT s_deaf, FR_DETAIL, FR_COL
    sec
    rts

; =============================================================================
; 8: did anything write where it should not?
; =============================================================================
stage_after:
    .a16
    .i16
    jsr sum_rom
    ldx #FX_SUM
    jsr compare_sum
    bcs @rom
    lda #FR_Q_STEP
    sta z:US_NUM
    FR_GUARD "ES_X_FR_GUARD_A", 0, ES_X_FR_GUARD_A_SIZE
    bcs @ram
    FR_GUARD "ES_X_FR_GUARD_B", 0, ES_X_FR_GUARD_B_SIZE
    bcs @ram
    jsr check_tables                ; stage 4's output, and the pattern round it
    bcs :+
    jmp check_rest
:   rts
@rom:
    .a16
    FR_PRINT s_romsum, FR_DETAIL, FR_COL
    jsr say_sums
    sec
    rts
@ram:
    .a16
    jsr say_differs
    sec
    rts

; the list area (stage 7's commands, the pattern in all the rest) and the two frame
; stores (stage 7's picture, stage 6's last)
check_rest:
    .a16
    .i16
    ldx #FR_PICTURE_BYTES - 2
:   lda f:ES_X_SFX_LIST_LONG, x
    sta z:US_GOT
    lda f:ES_SFX_SHADOW_LONG, x
    sta z:US_WANT
    cmp z:US_GOT
    bne @list
    dex
    dex
    bpl :-
    lda #FR_Q_STEP
    sta z:US_NUM
    FR_GUARD "ES_X_SFX_LIST", FR_PICTURE_BYTES, ES_X_SFX_LIST_SIZE
    bcs @ram
    lda #0
    jsr sum_store
    ldx #FX_AFTER
    jsr compare_sum
    bcs @store
    lda #1
    jsr sum_store
    ldx #FX_CHECKS + 5 * 4
    jsr compare_sum
    bcs @store
    rts
@list:
    .a16
    lda #ES_X_SFX_LIST_BANK
    sta z:US_BANK
    txa
    clc
    adc #ES_X_SFX_LIST
    sta z:US_LO
@ram:
    .a16
    jsr say_differs
    sec
    rts
@store:
    .a16
    FR_PRINT s_store, FR_DETAIL, FR_COL
    jsr say_sums
    sec
    rts

; =============================================================================
; 6's words (show.asm calls them: the map is WRAM, any scene may write it)
; =============================================================================
; US_LATE = the late pictures
say_pictures:
    .a16
    .i16
    lda z:US_LATE
    cmp #HALL_LATE_MAX + 1
    bcs :+
    FR_PRINT s_late, FR_FIRST + 10, FR_VALUE
    lda z:US_LATE
    jmp dec3
:   FR_PRINT s_toolates, FR_FIRST + 10, FR_VALUE
    lda z:US_LATE
    jmp dec3

; Pictures are named as the line over them counts them: the first is 1.
; US_S1, US_S2, US_WANT as compare_sum left them
say_wrong_picture:
    .a16
    .i16
    FR_PRINT s_badpic, FR_DETAIL, FR_COL
    jsr shown_number
    jmp say_sums

; the picture in its frame store is right, the one on the screen is not
say_shown_wrong:
    .a16
    .i16
    FR_PRINT s_badshow, FR_DETAIL, FR_COL
    jsr shown_number
    FR_PRINT s_read, FR_DETAIL + 1, FR_COL
    lda z:US_GOT
    jsr hex4
    FR_PRINT s_atbyte, FR_DETAIL + 1, FR_COL + 10
    lda z:US_LO
    jsr hex4
    FR_PRINT s_want, FR_DETAIL + 2, FR_COL
    lda z:US_WANT
    jmp hex4

say_unread:
    .a16
    .i16
    FR_PRINT s_unread, FR_DETAIL, FR_COL
    jmp shown_number

; the one after the last that was shown, and what the uploads did
say_not_shown:
    .a16
    .i16
    FR_PRINT s_notshown, FR_DETAIL, FR_COL
    lda z:fly::ES_SFV_SHOWN
    inc a
    jsr number_at
    FR_PRINT s_uploads, FR_DETAIL + 1, FR_COL
    lda f:fly::ES_SFV_DIAG_LONG + fly::SFV_D_LATE
    jsr dec3
    FR_PRINT s_short, FR_DETAIL + 1, FR_COL + 17
    lda f:fly::ES_SFV_DIAG_LONG + fly::SFV_D_FAILS
    jmp dec3

; "PICTURE nnn": the one on the screen
shown_number:
    .a16
    .i16
    lda z:fly::ES_SFV_SHOWN
number_at:
    .a16
    .i16
    ldx #FR_AT(FR_DETAIL, FR_COL + 8)
    jmp dec3

; fly::ES_SFV_PROB says why the pictures stopped
say_broke:
    .a16
    .i16
    FR_PRINT s_inpic, FR_DETAIL + 1, FR_COL
    lda z:fly::ES_SFV_DONE
    ldx #FR_AT(FR_DETAIL + 1, FR_COL + 14)
    jsr dec3
    lda z:fly::ES_SFV_PROB
    cmp #fly::SFV_BAD_ERROR
    bne :+
    lda f:fly::ES_SFV_DIAG_LONG + fly::SFV_D_ERROR
    jmp say_error
:   cmp #fly::SFV_BAD_LIST
    beq :+
    FR_PRINT s_silent, FR_DETAIL, FR_COL
    rts
:   FR_PRINT s_badlist, FR_DETAIL, FR_COL
    rts

; back from a flight by pad
say_flight:
    .a16
    .i16
    FR_PRINT s_flight, FR_FLIGHT, FR_COL
    ldy #.loword(s_stood)
    lda z:US_STALL
    bne @say
    lda f:US_RPT_LONG + HR_PROB
    ldy #.loword(s_fine)
    cmp #0
    beq @say
    ldy #.loword(s_mute)
    cmp #fly::SFV_BAD_ERROR
    bne @say
    ldy #.loword(s_stopped)
    jsr puts
    lda f:US_RPT_LONG + HR_ERROR
    jmp digit
@say:
    .a16
    jmp puts

; =============================================================================
; printing into the map. X = the cell (FR_AT); out: X = the cell after. A16 I16
; =============================================================================
; the string at Y in this bank, 0 ends it. Clobbers A, Y
puts:
    .a16
    .i16
    lda a:0, y
    and #$00FF
    beq :+
    jsr put
    iny
    bra puts
:   rts

; the character A. Keeps Y
put:
    .a16
    .i16
    clc
    adc #FR_ATTR - ' '
    sta f:ES_FR_MAP_LONG, x
    inx
    inx
    rts

digit:
    .a16
    .i16
    and #$000F
    cmp #10
    bcc :+
    adc #6                          ; + 1 from the carry: 'A' - '9' - 1
:   clc
    adc #'0'
    bra put

hex2:
    .a16
    .i16
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    lsr a
    lsr a
    lsr a
    lsr a
    jsr digit
    pla
    bra digit

hex4:
    .a16
    .i16
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    xba
    jsr hex2
    pla
    bra hex2

; A = 0..999. Clobbers A, Y
dec3:
    .a16
    .i16
    ldy #'0' - 1
:   iny
    sec
    sbc #100
    bcs :-
    adc #100
    jsr @put
    ldy #'0' - 1
:   iny
    sec
    sbc #10
    bcs :-
    adc #10
    jsr @put
    bra digit
@put:
    .a16
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    tya
    jsr put
    pla
    rts

; X = the value cell of US_STAGE's line
stage_cell:
    .a16
    .i16
    lda z:US_STAGE
    asl a                           ; x 128: two lines of 64 bytes
    asl a
    asl a
    asl a
    asl a
    asl a
    asl a
    clc
    adc #FR_AT(FR_FIRST - 2, FR_VALUE)
    tax
    rts

; stage A + 1's number and name on its own line, or at X
name_line:
    .a16
    .i16
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    asl a                           ; x 128: two lines of 64 bytes
    asl a
    asl a
    asl a
    asl a
    asl a
    asl a
    clc
    adc #FR_AT(FR_FIRST, FR_COL)
    tax
    pla
name_at:
    .a16
    .i16
    asl a
    asl a
    asl a
    asl a
    clc
    adc #.loword(names)
    tay
    jmp puts

text_pal:
    .word $0000, $2952, $56B5, $7FFF

names:                              ; 16 bytes each
    .byte "1 ROM SUM", 0, 0, 0, 0, 0, 0, 0
    .byte "2 CART RAM", 0, 0, 0, 0, 0, 0
    .byte "3 CHIP", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
    .byte "4 FIRST JOB", 0, 0, 0, 0, 0
    .byte "5 FIRST PICTURE", 0
    .byte "6 PICTURES", 0, 0, 0, 0, 0, 0
    .byte "7 ABORT", 0, 0, 0, 0, 0, 0, 0, 0, 0
    .byte "8 AFTER", 0
.assert ^names = 0, error, "status: puts reads its strings through DB = 0"

s_running:  .byte "RUNNING: STAGE 0 OF 8", 0
s_ok:       .byte "PLAYED OK            ", 0
s_problem:  .byte "PROBLEM:                    ", 0
s_dots:     .byte "...     ", 0
s_okay:     .byte "OK ", 0
s_failed:   .byte "PROBLEM", 0
s_notrun:   .byte "NOT RUN", 0
s_late:     .byte "OK  LATE ", 0
s_romsum:   .byte "THE ROM'S SUM IS WRONG", 0
s_picsum:   .byte "THE PICTURE'S SUM IS WRONG", 0
s_at:       .byte "DIFFERS AT ", 0
s_read:     .byte "READ ", 0
s_want:     .byte "WANT ", 0
s_core:     .byte "THE CART MAY RUN ANOTHER CORE", 0
s_notidle:  .byte "BUSY BEFORE ANY JOB", 0
s_adapter:  .byte "UNPLUG THE PORT 2 ADAPTER", 0
s_times:    .byte "ITS MULTIPLIER IS WRONG", 0
s_silent:   .byte "THE CHIP DID NOT ANSWER", 0
s_deaf:     .byte "THE ABORT DID NOT STOP IT", 0
s_untested: .byte "NOT TESTED  ", 0       ; (as wide as "OK" and a sum)
s_fast:     .byte "7 NOT TESTED: CHIP FASTER THAN", 0
s_fast2:    .byte "THE ABORT", 0
s_error:    .byte "CHIP ERROR", 0
s_badlist:  .byte "A LIST DID NOT FIT", 0
s_badshow:  .byte "PICTURE 000 IS SHOWN WRONG", 0
s_unread:   .byte "PICTURE 000 CANNOT BE READ", 0
s_notshown: .byte "PICTURE 000 WAS NOT SHOWN", 0
s_uploads:  .byte "UPLOADS LATE ", 0
s_short:    .byte "SHORT ", 0
s_atbyte:   .byte "AT BYTE ", 0
s_store:    .byte "A FRAME STORE HAS CHANGED", 0
s_badpic:   .byte "PICTURE 000 SUM IS WRONG", 0
s_inpic:    .byte "PICTURES DONE 000", 0
s_toolates: .byte "LATE ", 0
s_latehead: .byte " LATE ", 0
s_toolate:  .byte "TOO MANY LATE PICTURES", 0
s_photo:    .byte "PHOTOGRAPH THIS SCREEN", 0
s_start:    .byte "START: FLY THE NAVE", 0
s_flight:   .byte "LAST FLIGHT: ", 0
s_fine:     .byte "OK         ", 0
s_stopped:  .byte "ERROR ", 0
s_mute:     .byte "NO ANSWER  ", 0
s_stood:    .byte "STOOD STILL", 0
.endscope
