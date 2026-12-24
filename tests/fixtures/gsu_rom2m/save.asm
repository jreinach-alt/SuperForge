; =============================================================================
; save.asm - the proof's result as a block in battery-backed cart RAM, twice
; =============================================================================
; For a reader who has the .srm and not the screen (tools/gsu/save_decode.py holds the same layout).
; From power-on to the end both copies say R2MSTART and the run's number; the block's magic goes in last.
;   0  8  "R2MPROBE"                    16 10 a word a way: 0, or $8000 + the first wrong bank
;   8  1  format, 1                     26 10 ... and what was read there
;   9  1  VCR as the chip reports it    36 1008 the words the GSU read: $01-$3F, then $40-$5F
;  10  2  the run: one more each time   1044 2 the sum of every byte before it (the magic too)
;  12  2  bytes of the block, 1046
;  14  2  0: all pass; 1: not
RS_AT    = 36
RS_WORDS = 2 * R2M_BANKS * 4
RS_SUM   = RS_AT + 2 * RS_WORDS
RS_BYTES = RS_SUM + 2
S0       = ES_G_R2M_SAVE0_LONG
S1       = ES_G_R2M_SAVE1_LONG
GOT      = ES_R2M_GOT_LONG
RS_RUN   = GOT + 10
RS_T     = GOT + 12
.assert RS_BYTES <= ES_G_R2M_SAVE0_SIZE && RS_BYTES <= ES_G_R2M_SAVE1_SIZE, error, "the block outgrew its claims"

; First thing after power-on. A16 I16. Clobbers A, X.
save_begin:
    .a16
    .i16
    ldx #8
    lda #0
:   sta f:GOT, x
    dex
    dex
    bpl :-
    lda f:S0                        ; (either magic begins with these)
    cmp #('R' | ('2' << 8))
    bne @first
    lda f:S0 + 10
    bra @next
@first:
    .a16
    lda #0
@next:
    .a16
    inc a
    sta f:RS_RUN
    sta f:S0 + 10
    sta f:S1 + 10
    ldx #6
:   lda f:rs_start, x
    sta f:S0, x
    sta f:S1, x
    dex
    dex
    bpl :-
    rts

; All is read and compared. A16 I16. Clobbers A, X.
save_block:
    .a16
    .i16
    lda a:$303B                     ; VCR
    xba
    and #$FF00
    ora #1
    sta f:S0 + 8
    lda f:RS_RUN
    sta f:S0 + 10
    lda #RS_BYTES
    sta f:S0 + 12
    ldx #8
    lda #0
    sta f:S0 + 14
@way:
    .a16
    lda z:DP_BAD, x
    sta f:S0 + 16, x
    beq :+
    lda #1
    sta f:S0 + 14
:   lda f:GOT, x
    sta f:S0 + 26, x
    dex
    dex
    bpl @way
    ldx #(2 * RS_WORDS - 2)
:   lda f:OUT, x
    sta f:S0 + RS_AT, x
    dex
    dex
    bpl :-
    ; ---- the sum, as if the magic stood there already ----------------------------------------
    lda #0
    sta f:RS_T
    ldx #7
:   lda f:rs_magic, x
    jsr @add
    dex
    bpl :-
    ldx #8
:   lda f:S0, x
    jsr @add
    inx
    cpx #RS_SUM
    bcc :-
    lda f:RS_T
    sta f:S0 + RS_SUM
    ; ---- the second copy, then the magic of both: that says DONE ------------------------------
    ldx #(RS_BYTES - 2)
:   lda f:S0, x
    sta f:S1, x
    dex
    dex
    cpx #8
    bcs :-
    ldx #6
:   lda f:rs_magic, x
    sta f:S0, x
    dex
    dex
    bpl :-
    ldx #6
:   lda f:rs_magic, x
    sta f:S1, x
    dex
    dex
    bpl :-
    rts
@add:
    .a16
    and #$00FF
    clc
    adc f:RS_T
    sta f:RS_T
    rts
rs_start: .byte "R2MSTART"
rs_magic: .byte "R2MPROBE"
