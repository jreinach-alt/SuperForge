; =============================================================================
; snap.asm — the show, with nobody watching (-D NW_SAVE -D NW_SNAP)
; =============================================================================
; One round, hands off. At twelve places in the script the pump stops asking for
; pictures; when the last one is on the screen, time stops (no NMI, no IRQ, forced
; blank), the live tiles are read back out of VRAM and compared with this CPU's own
; encoding of the bitmap they came from, and summed; then the show goes on, on the
; line it stopped on. Its frame counter counts NMIs, so the figures see no pause; the
; first picture after one is not timed (ES_NW_FRESH). Places come in pairs, two pictures
; running, so that both picture buffers are seen.
;
; THE BLOCK (bytes 0-19 as in save.asm; 16 = places done)
;   20 2  lines in two frames        22 2  places there are
;   24 24 ES_NW_DIAG (NW_D_*)        48 12 the sa1 feature's record    60 4  0
;   64    twelve places of 32 bytes:
;      0 the buffer, + 256 for the moon    2 the live part's angle    4 its step down
;      6 its texture's centre              8 and bank                10 the pinion's angle
;     12 live tiles drawn                 14 wrong ones              16 the first (none: 0)
;     18 the sum of their words           20 the sum of those sums
;     22 pinion tiles wrong of 64 ($FFFF: this picture did not bring it)
;     24 the first                        26, 28 its two sums
;     30 the delivery's mode, + 256 x the script's step
SN_SNAPS  = 64
SN_REC    = 32
SN_COUNT  = 12
SVE_TIME  = 3                   ; the round did not come to its end in time
SN_LIMIT  = 115 * 60            ; sixtieths
SN_WANT   = ES_I_NW_K + 184     ; 0; 1 = hold the pump for a place; 2 = all is over
SN_IDX    = ES_I_NW_K + 186
; the direct page while time stands still: the SA-1's generated code, which every
; picture writes anew, and the SA-1 is idle
SN_W      = 0                   ; 16 words as VRAM has them
SN_P      = 32                  ; a line's four planes
SN_X      = 36                  ; the line's place in BW-RAM
SN_T      = 38
SN_LEFT   = 40
SN_BAD    = 42
SN_1ST    = 44
SN_S1     = 46
SN_S2     = 48
SN_WRONG  = 50
SN_ROW    = 52
SN_PIC    = 54
SN_TILE0  = 56
SN_BYTES4 = 58
SN_TOTAL  = 60

sn_places:                      ; the script's step, and how much of it is left
    .word 1, 100                ; small, far down the bore
    .word 2, 60                 ; coming, more than 256 tiles
    .word 2, 60
    .word 4, 300                ; docked, with the pinion
    .word 4, 300
    .word 6, 1100               ; the moon, small
    .word 6, 1100
    .word 6, 250                ; and large
    .word 6, 250
    .word 7, 100                ; hanging
    .word 8, 60                 ; back in the hall
    .word 9, 150                ; the wheel going back
.assert * - sn_places = SN_COUNT * 4, error, "the places"

; --- sn_boot: once, after the boot job. A16 I16 ---------------------------------------
sn_boot:
    .a16
    .i16
    stz a:SN_WANT
    stz a:SN_IDX
    jmp sv_begin

; --- sn_tick: once a frame, after the pump. A16 I16 -------------------------------------
; TICK: ok — a check build's own watch; its limits are meant in frames
sn_tick:
    .a16
    .i16
    lda #JOY_SELECT             ; the figures at the end; no other button, ever
    sta z:ES_INP_CUR
    stz z:ES_INP_PRESS
    lda a:SN_WANT
    cmp #2
    bcs @rts
    ; ---- has it stopped? -----------------------------------------------------------------
    lda z:US_FRAME
    cmp #SN_LIMIT
    lda #SVE_TIME
    bcs @end
    lda z:US_BUSY
    beq @alive
    lda f:ES_SM_FRAME_LONG      ; (US_FRAME runs faster than ASKF's clock on PAL)
    sec
    sbc z:ES_NW_ASKF
    cmp #180
    bcc @alive
    lda a:ES_SA1_DIAG
    lsr a
    lda #SVE_BOOT
    bcs @end
    lda #SVE_LOST
@end:
    .a16
    pha
    lda #2                      ; no more pictures: BW-RAM stays as it is
    sta a:SN_WANT
    pla
    jmp sv_finish
@rts:
    .a16
    rts
@alive:
    .a16
    lda z:US_STEP               ; the ending's words are up: done
    cmp #ST_END
    bne :+
    lda z:US_T
    cmp #60
    lda #SVE_WHOLE
    bcc @end
:   lda a:SN_WANT
    bne @wait
    lda a:SN_IDX
    cmp #SN_COUNT
    bcs @rts
    asl a
    asl a
    tax
    lda a:sn_places, x
    cmp z:US_STEP
    bne @rts
    lda a:sn_places + 2, x
    cmp z:US_T
    bcc @rts
    inc a:SN_WANT
@wait:
    .a16
    lda z:US_BUSY
    ora z:US_READY
    ora z:ES_NW_PH
    bne @rts
    jsr sn_take
    stz a:SN_WANT
    inc a:SN_IDX
    lda #1
    sta z:ES_NW_FRESH
    lda a:SN_IDX
    ldx #SV_DONE
    sep #$20
    .a8
    SV_PUT
    rep #$20
    .a16
    rts

; --- sn_take: time stops; one place's record. A16 I16 -------------------------------------
sn_take:
    .a16
    .i16
    sei
    sep #$20
    .a8
    stz a:$4200
    stz a:$420C                 ; (the next NMI arms it again)
    lda #$80
    sta a:$2100                 ; REG-LINT: ok — time stands still; the next NMI commits it
    sta a:$2115
    jsr nw_vline
    .a16
    pha                         ; the line to go on from
    lda a:SN_IDX
    asl a
    asl a
    asl a
    asl a
    asl a
    clc
    adc #SN_SNAPS
    tax                         ; X = the record
    ; ---- which picture ---------------------------------------------------------------------
    lda a:ES_I_NW_JOB + JB_KIND
    xba
    ora z:ES_NW_BUF
    jsr sn_put
    lda a:ES_I_NW_JOB + JB_WANG
    jsr sn_put
    lda a:ES_I_NW_JOB + JB_WSY
    jsr sn_put
    lda a:ES_I_NW_JOB + JB_WTEX
    jsr sn_put
    lda a:ES_I_NW_JOB + JB_WBANK
    jsr sn_put
    lda a:ES_I_NW_JOB + JB_PANG
    jsr sn_put
    lda a:NW_DRAWN
    jsr sn_put
    ; ---- the live part -----------------------------------------------------------------------
    ldy #ES_V_NW_CHR
    lda z:ES_NW_BUF
    beq :+
    ldy #(ES_V_NW_CHR + NW_SET * 16)
:   sty a:$2116
    ldy #0
    lda a:NW_DRAWN
    jsr sn_area
    ; ---- the pinion, as the screen has it ------------------------------------------------------
    lda z:ES_NW_PINSET
    asl a
    asl a
    asl a
    asl a
    clc
    adc #ES_V_NW_OCHR
    sta a:$2116
    ldy #NW_PIN_TILE
    lda #64
    jsr sn_area
    lda z:ES_NW_MODE
    cmp #NW_M_PIN
    beq :+
    lda #$FFFF                  ; drawn for an earlier picture: only its sums count
    sta f:SV_A - 8, x
    sta f:SV_B - 8, x
    lda #0
    sta f:SV_A - 6, x
    sta f:SV_B - 6, x
:
    lda z:US_STEP
    xba
    ora z:ES_NW_MODE
    jsr sn_put
    ; ---- on again, on the line it stopped on -------------------------------------------------
    sep #$20
    .a8
:   jsr nw_vline
    .a16
    cmp 1, s
    sep #$20
    .a8
    bne :-
    lda a:$4210                 ; what fell due meanwhile did not happen
    lda a:$4211
    lda #((1 << 7) | (1 << 5) | 1)
    sta a:$4200
    rep #$20
    .a16
    pla
    cli
    rts
sn_put:
    .a16
    SV_PUT
    inx
    inx
    rts

; --- sn_area: A tiles from the picture's tile Y on, which VMADD already points at, against
; the bitmap. X = the record: wrong, first, two sums, and X past them. A16 I16. Forced blank -
sn_area:
    .a16
    .i16
    phx
    pha
    ldx #ES_B_NW_PIC0_OFS
    lda z:ES_NW_BUF
    beq :+
    ldx #ES_B_NW_PIC1_OFS
:   lda #ES_I_NW_CODE           ; REG-LINT: ok — D into I-RAM for this routine, no interrupt runs
    tcd
    stx z:SN_PIC
    sty z:SN_TILE0
    pla
    sta z:SN_LEFT
    stz z:SN_T
    stz z:SN_BAD
    stz z:SN_1ST
    stz z:SN_S1
    stz z:SN_S2
    lda a:$2139                 ; (the port reads one behind)
@tile:
    .a16
    lda z:SN_LEFT
    bne :+
    jmp @done
:   ldx #0
@read:
    .a16
    lda a:$2139
    sta z:SN_W, x
    clc
    adc z:SN_S1
    sta z:SN_S1
    clc
    adc z:SN_S2
    sta z:SN_S2
    inx
    inx
    cpx #32
    bcc @read
    lda z:SN_TILE0
    clc
    adc z:SN_T
    pha
    and #$FFE0                  ; 1,024 B a row of 32
    asl a
    asl a
    asl a
    asl a
    asl a
    sta z:SN_X
    pla
    and #31
    asl a
    asl a
    clc
    adc z:SN_X
    adc z:SN_PIC
    sta z:SN_X
    stz z:SN_WRONG
    ldy #0
@line:
    .a16
    ldx z:SN_X
    sep #$20
    .a8
    lda #4
    sta z:SN_BYTES4
@byte:
    .a8
    lda f:ES_B_NW_PIC0_LONG, x
    .repeat 2                   ; the left pixel is the low nibble
    .repeat 4, B
    lsr a
    rol z:SN_P + B
    .endrepeat
    .endrepeat
    inx
    dec z:SN_BYTES4
    bne @byte
    rep #$20
    .a16
    tyx
    lda z:SN_P
    cmp z:SN_W, x
    bne @bad
    lda z:SN_P + 2
    cmp z:SN_W + 16, x
    beq @good
@bad:
    .a16
    inc z:SN_WRONG
@good:
    .a16
    lda z:SN_X
    clc
    adc #128
    sta z:SN_X
    iny
    iny
    cpy #16
    bcc @line
    lda z:SN_WRONG
    beq @next
    lda z:SN_BAD
    bne :+
    lda z:SN_T
    sta z:SN_1ST
:   inc z:SN_BAD
@next:
    .a16
    inc z:SN_T
    dec z:SN_LEFT
    jmp @tile
@done:
    .a16
    plx
    lda z:SN_BAD
    jsr sn_put
    lda z:SN_1ST
    jsr sn_put
    lda z:SN_S1
    jsr sn_put
    lda z:SN_S2
    jsr sn_put
    lda #0
    tcd
    rts

; --- sn_figures: bytes 20-63 of the block, for sv_finish. A16 I16 ------------------------------
sn_figures:
    .a16
    .i16
    lda z:ES_NW_LINES
    asl a
    ldx #20
    jsr sn_put
    lda #SN_COUNT
    jsr sn_put
    ldy #0
@diag:
    .a16
    phx
    tyx
    lda f:ES_NW_DIAG_LONG, x
    plx
    jsr sn_put
    iny
    iny
    cpy #24
    bcc @diag
    ldy #0
@sa1:
    .a16
    lda a:ES_SA1_DIAG, y
    jsr sn_put
    iny
    iny
    cpy #12
    bcc @sa1
    rts
.assert ES_NW_DIAG_SIZE >= 24 && NW_D_USED = 22, error, "the figures moved: tell tools/nightwheel_decode.py"
.assert ES_I_NW_CODE_SIZE >= 64 && ES_B_NW_PIC0_OFS = 0, error, "sn_area's page, its bitmap base"
