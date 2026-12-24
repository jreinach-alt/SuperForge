; =============================================================================
; save - the film's figures in battery-backed cart RAM (AG_USB, on top of AG_CONSOLE)
; =============================================================================
; For a console started over the cart's USB link, with nobody at the screen: tools/gsu/save_decode.py reads the
; .srm and holds the same layout. While the film runs only the MARK stands there, the 8 bytes of cart RAM that no
; job uses: "AGLOWS" and the run's number. When the film is over, or the page of text comes up, the block is
; written twice into the canvas, which no job will want again; the mark says "AGLOWD" last of all.
;   0  8  "AGLOWRUN"                 20  2  pictures of the film
;   8  1  format, 1                  22  2  the last one shown
;   9  1  VCR                        24  2  frames from the film's first picture to its last
;  10  2  the run                    26 56  the counts, as `words` below has them
;  12  2  bytes of the block         82 20  sums: VRAM in eighths, CGRAM, OAM (0: not taken)
;  14  2  how it ended: 0 the film,  102 2  late pictures noted, 32 at most; then 4 B each: picture, frames
;         2 the chip, 4 a multitap  232 ..  a word a picture: the line of its second frame the chip was done on
;  16  2  the ROM's checksum                (below 0: in its first one; $8000: nobody saw)
;  18  2  lines a frame                ..  2 the sum of every byte before it
.scope save

MARK     = ES_G_FILM_MARK_LONG
B0       = ES_G_FS_CANVAS_LONG
B1       = ES_G_FS_CANVAS_LONG + (3 << 12)
LINES    = ES_FILM_LINES_LONG
SB_COUNT = 26
SB_SUMS  = 82
SB_LATE  = 102
SB_LINES = 232
SB_NOTED = 32
SB_SUM   = SB_LINES + FILM_N * 2
SB_BYTES = SB_SUM + 2
SEEN_NOT = 1 << 15
.assert SB_BYTES <= 3 << 12 && 2 * (3 << 12) <= ES_G_FS_CANVAS_SIZE && FILM_N * 2 <= ES_FILM_LINES_SIZE, error, "save: no room"
; words of our own, behind check's
RUN      = check::CK + 64
WHY      = check::CK + 66
FROM     = check::CK + 68           ; the frame of the first picture counted
NOTED    = check::CK + 70
T        = check::CK + 72
LATES    = check::CK + 128          ; SB_NOTED x 4: the picture, how long the one before it stood
.assert (1 << 12) + 128 + SB_NOTED * 4 <= ES_FS_VWRAM_SIZE, error, "save: no room for the late ones"

; CONTRACT boot
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the mark: a run has begun
;   clobbers: A, X, N, Z
;   assumes:  first thing after power-on; the GSU has never run
;   tail:     rts
boot:
    .a16
    .i16
    lda f:MARK
    cmp #('A' | ('G' << 8))
    bne @first
    lda f:MARK + 2
    cmp #('L' | ('O' << 8))
    bne @first
    lda f:MARK + 6
    bra @next
@first:
    .a16
    lda #0
@next:
    .a16
    inc a
    sta f:RUN
    sta f:MARK + 6
    ldx #4
:   lda f:begun, x
    sta f:MARK, x
    dex
    dex
    bpl :-
    rts

; The film begins: nothing noted. A16 I16. Clobbers A, X.
arm:
    .a16
    .i16
    lda #0
    sta f:NOTED
    sta f:FROM
    lda #SEEN_NOT
    ldx #(FILM_N * 2 - 2)
:   sta f:LINES, x
    dex
    dex
    bpl :-
    rts

; US_T0 = the line picture US_DRAWN was done on. A16 I16. Clobbers A, X.
line:
    .a16
    .i16
    lda z:US_DRAWN
    asl a
    tax
    lda z:US_T0
    sta f:LINES, x
    rts

; US_SHOWN came late: X = frames the one before it stood. A16 I16. Clobbers A, X, US_T0.
late:
    .a16
    .i16
    stx z:US_T0
    lda f:NOTED
    cmp #SB_NOTED
    bcs @out
    inc a
    sta f:NOTED
    dec a
    asl a
    asl a
    tax
    lda z:US_SHOWN
    sta f:LATES, x
    lda z:US_T0
    sta f:LATES + 2, x
@out:
    .a16
    rts

; CONTRACT block
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = how it ended
;   out:      both blocks, then the mark
;   clobbers: A, X, Y, N, Z, C
;   assumes:  no job runs and none will come; it takes a dozen frames and counts nothing any more
;   tail:     rts
block:
    .a16
    .i16
    sta f:WHY
    sep #$20
    .a8
    stz a:$3030                     ; whatever the chip was doing: its RAM is ours
    stz a:$303A
    rep #$20
    .a16
    ldx #6
:   lda f:magic, x
    sta f:B0, x
    dex
    dex
    bpl :-
    lda a:$303B
    xba
    and #$FF00
    ora #1
    sta f:B0 + 8
    lda f:RUN
    sta f:B0 + 10
    lda #SB_BYTES
    sta f:B0 + 12
    lda f:WHY
    sta f:B0 + 14
    lda a:sf_hdr_cart_type_at + 8   ; $FFDE
    sta f:B0 + 16
    lda f:check::LINES
    sta f:B0 + 18
    lda #FILM_N
    sta f:B0 + 20
    lda z:US_SHOWN
    sta f:B0 + 22
    lda f:check::WHEN
    sec
    sbc f:FROM
    sta f:B0 + 24
    ; ---- the counts ------------------------------------------------------------------------
    ldy #0
@word:
    .a16
    lda a:words, y
    tax
    lda f:check::CK, x
    pha
    tyx
    pla
    sta f:B0 + SB_COUNT, x
    iny
    iny
    cpy #(words_end - words)
    bcc @word
    ldx #(SB_COUNT + 18 * 2)        ; the renderer's own: since the film began
    lda z:FS_LATE
    sec
    sbc f:check::BUSY0
    jsr @put
    lda z:FS_BAND
    sec
    sbc f:check::BAND0
    jsr @put
    lda z:FS_HELD
    sec
    sbc f:check::HELD0
    jsr @put
    lda z:FG_LATE
    sec
    sbc f:check::STREAM0
    jsr @put
    lda z:US_SKIPS
    jsr @put
:   lda #0
    jsr @put
    cpx #SB_LATE
    bcc :-
    lda f:WHY
    bne :+
    jsr screen
:   ; ---- who was late ----------------------------------------------------------------------
    lda f:NOTED
    sta f:B0 + SB_LATE
    ldx #(SB_NOTED * 4 - 2)
:   lda f:LATES, x
    sta f:B0 + SB_LATE + 2, x
    dex
    dex
    bpl :-
    ldx #(FILM_N * 2 - 2)
:   lda f:LINES, x
    sta f:B0 + SB_LINES, x
    dex
    dex
    bpl :-
    ; ---- the sum, the second one, and last the mark -----------------------------------------
    lda #0
    sta f:T
    tax
:   lda f:B0, x
    and #$00FF
    clc
    adc f:T
    sta f:T
    inx
    cpx #SB_SUM
    bcc :-
    lda f:T
    sta f:B0 + SB_SUM
    ldx #(SB_BYTES - 2)
:   lda f:B0, x
    sta f:B1, x
    dex
    dex
    bpl :-
    ldx #4
:   lda f:over, x
    sta f:MARK, x
    dex
    dex
    bpl :-
    rts
@put:
    .a16
    sta f:B0, x
    inx
    inx
    rts
.assert SB_LATE + 2 + SB_NOTED * 4 = SB_LINES && SB_BYTES .mod 2 = 0, error, "save: the block's parts do not follow each other"

; What stands in the PPU's memories: sums of words. The last picture's, so it is the same every time none was
; late. A16 I16. Clobbers A, X, Y. The screen is dark meanwhile.
screen:
    .a16
    .i16
    sep #$20
    .a8
    jsr sm_blank_force
    stz a:$420C                     ; (the NMI core arms it again)
    lda #$80
    sta a:$2115
    rep #$20
    .a16
    ldx #0                          ; X: which eighth, x 2
@part:
    .a16
    txa
    xba
    asl a
    asl a
    asl a                           ; 4,096 words each
    sta a:$2116
    lda a:$2139                     ; (the port is one word behind)
    ldy #(1 << 12)
    lda #0
    sta f:T
:   lda a:$2139
    clc
    adc f:T
    sta f:T
    dey
    bne :-
    lda f:T
    sta f:B0 + SB_SUMS, x
    inx
    inx
    cpx #16
    bcc @part
    sep #$20
    .a8
    stz a:$2121
    rep #$20
    .a16
    lda #0
    sta f:T
    ldy #(1 << 9)
:   sep #$20
    .a8
    lda a:$213B
    rep #$20
    .a16
    and #$007F                      ; (bit 7 of the high byte is whatever was on the bus: left out of both)
    clc
    adc f:T
    sta f:T
    dey
    bne :-
    lda f:T
    sta f:B0 + SB_SUMS + 16
    stz a:$2102
    lda #0
    sta f:T
    ldy #(128 * 4 + 32)
:   sep #$20
    .a8
    lda a:$2138
    rep #$20
    .a16
    and #$00FF
    clc
    adc f:T
    sta f:T
    dey
    bne :-
    lda f:T
    sta f:B0 + SB_SUMS + 18
    sep #$20
    .a8
    jsr sm_blank_release
    rep #$20
    .a16
    rts

words:   .word check::SHOWN - check::CK, check::LATE - check::CK, check::CANYON - check::CK
         .repeat 9, SI
         .word check::SCENES - check::CK + SI * 2
         .endrepeat
         .word check::READY - check::CK, check::READY_AT - check::CK, check::READY_C - check::CK, check::READY_CAT - check::CK
         .word check::VBL - check::CK, check::LOST - check::CK
words_end:
.assert words_end - words = 18 * 2 && SB_COUNT + 23 * 2 <= SB_SUMS, error, "save: the counts"
magic:   .byte "AGLOWRUN"
begun:   .byte "AGLOWS"
over:    .byte "AGLOWD"
.endscope
save_block = save::block            ; (the others stand in front of this)
save_begin = save::boot
save_arm   = save::arm
save_line  = save::line
save_late  = save::late
save_from  = save::FROM
