; =============================================================================
; check - what the console build (AG_CONSOLE) counts while the film runs
; =============================================================================
; The shipping ROM has not a byte of this. The film itself is the same: nothing is counted in the VBlank but the
; line it ends on (`blank`), nothing between a picture's copies, and the wait for the next frame, where the 65816
; has nothing else to do, watches for the chip to stop. The counts stand behind the packed pictures' buffer (4,096 of its
; 6,144 bytes are ever used: build.py asserts it), so the allocator's map is the shipping one's.
.scope check

; a string into the line being built
.macro TELL str
    ldy #.loword(str)
    jsr card::put
.endmacro

CK        = (ES_FS_VWRAM_BANK << 16) | (ES_FS_VWRAM + (1 << 12))
.assert (1 << 12) + (1 << 7) <= ES_FS_VWRAM_SIZE, error, "check: no room for the counts"
ON        = CK + 0                  ; u16 1: the film runs and is counted; 2: its last picture is up; 3: and alone; 4: the lines are there
SHOWN     = CK + 2                  ; u16 pictures that went up
; TICK: ok - a count of pictures, not a pace
LATE      = CK + 4                  ; u16 ... of them that let the one before stand longer than two frames
CANYON    = CK + 6                  ; u16 ... of them recorded ones
SCENES    = CK + 8                  ; 9 x u16 ... of them in each scene
READY     = CK + 26                 ; u16 the latest line of its second frame the chip was done on: live pictures (they have until 201)
READY_AT  = CK + 28                 ; u16 which picture
READY_C   = CK + 30                 ; u16 the same for the recorded ones (until 173)
READY_CAT = CK + 32
VBL       = CK + 34                 ; u16 the latest line a VBlank's work ended on
LAST      = CK + 36                 ; u16 the last picture seen going up
WHEN      = CK + 38                 ; u16 the frame it did; 0: none yet
NOW       = CK + 40                 ; u16 the frame of this tick
BAND0     = CK + 62
BUSY0     = CK + 42                 ; u16 counts of the renderer's when the film began
HELD0     = CK + 44
STREAM0   = CK + 46
LOST      = CK + 48                 ; u16 how often the chip did not answer, since power-on
RAW       = CK + 50                 ; u16 the line the last VBlank's work ended on
LINES     = CK + 52                 ; u16 lines a frame
STEP      = CK + 54                 ; u16 the result's sprites: how far
FIRST     = CK + 56                 ; u16 its first sprite
SAVED     = CK + 58                 ; u16 scratch
VCR       = CK + 60                 ; u16 the chip's version
GLYPH     = 260                     ; the last OBJ tiles the solids can have; the last picture has far fewer
GLYPHS    = 28
LINE1     = 73                      ; under GOOD NIGHT
LINE2     = 85
INKPAL    = 3                       ; an OBJ palette nobody wears by then
JOY_SEL   = 1 << 13

; once a power-on. A16. Clobbers A.
boot:
    .a16
    .i16
.ifdef AG_USB
    jsr arm                         ; (zeros, should there never be a film)
.endif
    lda #0
    sta f:LOST
    sta f:ON
    rts

; CONTRACT arm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      every count zero: the film begins now
;   clobbers: A, X, N, Z
;   tail:     rts
arm:
    .a16
    .i16
    ldx #(LOST - CK - 2)
    lda #0
:   sta f:CK, x
    dex
    dex
    bpl :-
    sta f:RAW
    sta f:STEP
    inc a
    sta f:ON
    lda z:US_SHOWN
    sta f:LAST
    lda z:FS_LATE
    sta f:BUSY0
    lda z:FS_BAND
    sta f:BAND0
    lda z:FS_HELD
    sta f:HELD0
    lda z:FG_LATE
    sta f:STREAM0
    lda a:$303B
    and #$00FF
    sta f:VCR
    ldx #262
    lda a:$213F                     ; bit 4: a 50 Hz console
    and #$0010
    beq :+
    ldx #312
:   txa
    sta f:LINES
.ifdef AG_USB
    jsr save_arm
.endif
    rts

; CONTRACT blank
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      RAW = the line now (`wait` looks at it, not the NMI)
;   clobbers: A, N, Z
;   assumes:  the end of the NMI hook. A counter read that this interrupts is thrown away there
;   tail:     rts
blank:
    .a8
    .i16
    lda a:$213F
    lda a:$2137
    lda a:$213D
    sta f:RAW
    lda a:$213D
    and #1
    sta f:RAW + 1
    rts

; CONTRACT wait
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      what sm_frame_sync does; and if the chip was still drawing, the line it stopped on
;   clobbers: A, X, N, Z, C, US_T0, US_T1
;   assumes:  the main loop's one waiting point
;   tail:     rts
wait:
    .a16
    .i16
    lda f:ON
    cmp #1
    beq :+
    jmp sm_frame_sync
:   sep #$20
    .a8
    lda #1
    sta z:ES_SM_NMI                 ; armed, as sm_frame_sync does it
    lda a:$3030
    and #FS_GOBIT
    beq @wai                        ; (it was done while we worked: when, nobody saw)
@p:
    .a8
    lda z:ES_SM_NMI
    beq @over
    lda a:$3030
    and #FS_GOBIT
    bne @p
    lda z:FS_AGE
    sta z:US_T1
    jsr fs_line
    lda z:US_T1
    cmp z:FS_AGE
    bne @wai                        ; (an NMI in between: its line is not ours)
    jsr done
@wai:                               ; no `wai`: an NMI just in front of it would cost a whole frame
    .a8
    lda z:ES_SM_NMI
    bne @wai
@over:
    .a8
    rep #$20
    .a16
    lda f:RAW                       ; ---- and how late the VBlank's work ended
    cmp #200
    bcs :+
    adc f:LINES
:   cmp f:VBL
    bcc :+
    sta f:VBL
:   rts

; X = the line the chip stopped on, US_T1 = FS_AGE then. A8 I16. Clobbers A, X, US_T0.
done:
    .a8
    .i16
    cpx #312                        ; (the V-timer's interrupt read the counter between our two halves)
    bcs @told
    lda z:US_T1                    ; VBlanks since the last picture: 1 its first frame, 2 its second, more: late
    cmp #2
.ifdef AG_USB
    bcs :+
    rep #$20
    .a16
    txa
    sbc f:LINES                     ; (C = 0: one more is taken)
    inc a
    sta z:US_T0
    jsr save_line
    sep #$20
    .a8
    bra @told
:
.else
    bcc @told
.endif
    rep #$20
    .a16
    txa
    cmp #FS_VBL
    bcc :+
    sbc f:LINES                     ; (before line 0 of that frame: less than nothing)
:   sta z:US_T0
    lda z:US_T1
    and #$00FF
    dec a
    dec a
    beq @one
    tax
    lda z:US_T0
:   clc
    adc f:LINES
    dex
    bne :-
    sta z:US_T0
@one:
    .a16
.ifdef AG_USB
    jsr save_line
.endif
    lda z:US_T0
    bmi @back
    ldx #(READY_C - READY)
    lda z:US_DRAWN
    cmp #TAPE_FROM
    bcc @live
    cmp #(TAPE_FROM + TAPE_N + 1)   ; (the first behind them has a short frame too)
    bcc :+
@live:
    ldx #0
:   lda z:US_T0
    cmp f:READY, x
    bcc @back
    sta f:READY, x
    lda z:US_DRAWN
    sta f:READY_AT, x
@back:
    .a16
    sep #$20
    .a8
@told:
    .a8
    rts

; The tick in which a picture has just gone up: which frame this is. A16. Clobbers A.
stamp:
    .a16
    lda f:ES_SM_FRAME_LONG
    sta f:NOW
    rts

; CONTRACT picture
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the picture on screen counted, and whether the one before it stood longer than two frames
;   clobbers: A, X, N, Z, C
;   assumes:  behind fs_draw: the next picture is on its way, there is time
;   tail:     rts
picture:
    .a16
    .i16
    lda f:ON
    cmp #1
    bne @out
    lda z:US_SHOWN
    cmp f:LAST
    beq @out                        ; (the same once more, or one held back)
    sta f:LAST
    lda f:SHOWN
    inc a
    sta f:SHOWN
    lda f:NOW
    sec
    sbc f:WHEN
    tax
    lda f:WHEN
    beq @first
    cpx #3
    bcc @first
.ifdef AG_USB
    jsr save_late
.endif
    lda f:LATE
    inc a
    sta f:LATE
    lda z:US_SHOWN
    cmp #TAPE_FROM
    bcc :+
    cmp #(TAPE_FROM + TAPE_N)
    bcs :+
    lda f:CANYON
    inc a
    sta f:CANYON
:   ldx #0
@scene:
    .a16
    lda a:ends, x
    dec a
    cmp z:US_SHOWN
    bcs @here
    inx
    inx
    bra @scene
@here:
    .a16
    lda f:SCENES, x
    inc a
    sta f:SCENES, x
@first:
    .a16
.ifdef AG_USB
    lda f:WHEN
    bne :+
    lda f:NOW
    sta f:save_from
:
.endif
    lda f:NOW
    sta f:WHEN
@out:
    .a16
    rts
ends:   .word FILM_S1, FILM_S2, FILM_S3, FILM_S4, FILM_S5, FILM_S6, FILM_S7, FILM_S8, $FFFF

; CONTRACT ended
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      C = 1: the last picture is up: draw nothing more
;   clobbers: A, X, N, Z, C (AG_USB: Y)
;   tail:     rts
ended:
    .a16
    .i16
    lda f:ON
    beq @no
    lda z:US_SHOWN
    cmp #(FILM_N - 1)
    bcc @no
    lda f:ON
    cmp #1
    bne :+
    jsr stamp
    jsr picture                     ; the last one counts as well
    lda #2
    sta f:ON
.ifdef AG_USB
    lda #0
    jsr save_block
.endif
:   sec
    rts
@no:
    clc
    rts

; CONTRACT over
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       C = 1: a picture has just gone up
;   out:      C as it was, and the frame noted; behind the last picture it does not come back to its caller
;   clobbers: A, X, Y, N, Z
;   assumes:  a tick with nothing on the stack but the way back out of it
;   tail:     rts, or out of the tick
over:
    .a16
    .i16
    php
    jsr ended
    bcs @end
    plp
    bcc :+
    jsr stamp
    sec
:   rts
@end:
    .a16
    plp
    pla                             ; the caller's own way back
    jmp after

; CONTRACT after
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      behind the last picture, bit by bit: the letters' tiles, the two lines. SELECT: the figures
;   clobbers: A, X, Y, N, Z, C, US_T0-T2
;   assumes:  the tick, right after the NMI; the chip has nothing to do any more
;   tail:     rts
after:
    .a16
    .i16
    sep #$20
    .a8
    lda #1                          ; nothing is on its way: the chip is not late either
    sta z:FS_AGE
    rep #$20
    .a16
    lda z:ES_INP_CUR
    bit #JOY_SEL
    beq :+
    lda #4
    jmp card::raise
:   lda f:ON
    cmp #4
    bcc :+
    rts
:   sep #$20
    .a8
    jsr fs_line
    rep #$20
    .a16
    cpx #FS_VBL
    bcc @out
    cpx #(FS_VBL + 20)              ; what one step does fits in what is left
    bcs @out
    lda f:STEP
    tax
    inc a
    sta f:STEP
    cpx #GLYPHS
    bcs @words
    jmp glyph
@words:
    .a16
    txa
    sec
    sbc #GLYPHS
    jmp words
@out:
    .a16
    rts

; Letter X of the alphabet below, from the cards' font into OBJ tile GLYPH + X; the first brings the ink.
glyph:
    .a16
    .i16
    sep #$20
    .a8
    lda #$80
    sta a:$2115
    lda #(128 + INKPAL * 16 + 1)
    sta a:$2121
    lda #$FF
    sta a:$2122
    lda #$7F
    sta a:$2122
    rep #$20
    .a16
    txa
    asl a
    asl a
    asl a
    asl a
    adc #(ES_V_FS_CHR + GLYPH * 16)
    sta a:$2116
    lda a:alphabet, x
    and #$00FF
    sec
    sbc #' '
    .repeat 5
    asl a
    .endrepeat
    tax
    ldy #16
:   lda f:ag_font, x
    sta a:$2118
    inx
    inx
    dey
    bne :-
    rts
alphabet: .byte "ACDEFGHILMNOPRSTUY0123456789"
.assert * - alphabet = GLYPHS, error, "check: letters and their number disagree"

; Step A of the two lines: 0 where they go; then eight letters each.
words:
    .a16
    .i16
    cmp #0
    bne :+
    lda f:FS_CART + FO_HDR + 2      ; behind the picture's own sprites, on a whole word of the high table
    clc
    adc #7
    and #$FFF8
    sta f:FIRST
    lsr a
    lsr a
    lsr a
    ora #(1 << 8)
    sta a:$2102
    sep #$20
    .a8
    ldx #14                         ; 24 for the verdict, 32 for the other line
@h:
    .a8
    stz a:$2104
    dex
    bne @h
    rep #$20
    .a16
    rts
:   cmp #5
    bcs @select
    dec a
    pha
    jsr verdict
    pla
    ldy #LINE1
    bra letters
@select:
    .a16
    cmp #9
    bcc :+
    lda #4
    sta f:ON
    rts
:   sbc #4                          ; (C = 0: 5)
    pha
    jsr card::new_line
    TELL t_select
    pla
    ldy #LINE2
; Letters A * 8 .. + 7 of the line that was built, on line Y; spaces take no sprite but a place in the count.
letters:
    .a16
    .i16
    asl a
    asl a
    asl a
    sta z:US_T1                     ; the first letter
    clc
    adc #8
    sta z:US_T2
    tya
    sta f:SAVED
    lda z:US_T1
    cpy #LINE2
    bcc :+
    adc #23                         ; (C = 1: 24 behind the verdict's)
:   clc
    adc f:FIRST
    asl a                           ; 2 words a sprite
    sta a:$2102
    ldx z:US_T1
@c:
    .a16
    txa
    cmp f:US_LEN
    bcs @hide
    lda f:US_LINE, x
    and #$00FF
    cmp #' '
    beq @hide
    ldy #0
    sep #$20
    .a8
@find:
    .a8
    cmp a:alphabet, y
    beq @is
    iny
    bra @find
@is:
    .a8
    rep #$20
    .a16
    txa                             ; x = 128 - 4 len + 8 i
    asl a
    sec
    sbc f:US_LEN
    asl a
    asl a
    clc
    adc #128
    sep #$20
    .a8
    sta a:$2104
    lda f:SAVED
    sta a:$2104
    rep #$20
    .a16
    tya
    clc
    adc #(GLYPH | (INKPAL << 9) | (3 << 12))
    sep #$20
    .a8
    sta a:$2104
    xba
    sta a:$2104
    bra @next
@hide:
    .a16
    sep #$20
    .a8
    stz a:$2104
    lda #FI_HIDE
    sta a:$2104
    stz a:$2104
    stz a:$2104
@next:
    .a8
    rep #$20
    .a16
    inx
    cpx z:US_T2
    bcc @c
    rts

; The verdict into the line. A16 I16. Clobbers A, X, Y, US_T0.
verdict:
    .a16
    .i16
    jsr card::new_line
    lda f:LATE
    bne :+
    TELL t_smooth
    rts
:   cmp #1
    beq @one
    jsr number
    TELL t_late
    rts
@one:
    .a16
    TELL t_one
    rts
t_smooth: .byte "IT RAN SMOOTHLY", 0
t_one:    .byte "1 PICTURE CAME LATE", 0
t_late:   .byte " PICTURES CAME LATE", 0
t_select: .byte "HOLD SELECT FOR THE FIGURES", 0

; A as a decimal behind the line. A16 I16. Clobbers A, X, Y, US_T0.
number:
    .a16
    .i16
    sta z:US_T0
    ldy #0                          ; Y = 1: a digit has been written
    ldx #0
@d:
    .a16
    phx
    lda a:tens, x
    sta z:US_T1
    lda #'0' - 1
:   inc a
    pha
    lda z:US_T0
    sec
    sbc z:US_T1
    sta z:US_T0
    pla
    bcs :-
    pha
    lda z:US_T0
    adc z:US_T1
    sta z:US_T0
    pla
    cmp #'0'
    bne @w
    cpy #0
    bne @w
    cpx #8
    bne @skip
@w:
    .a16
    ldy #1
    pha
    lda f:US_LEN
    tax
    inc a
    sta f:US_LEN
    pla
    jsr card::one
@skip:
    .a16
    plx
    inx
    inx
    cpx #10
    bcc @d
    rts
tens:   .word 10000, 1000, 100, 10, 1

; ---- the page -----------------------------------------------------------------------------
COL_N = 22                          ; a number ends here
COL_E = 30
; spaces up to column A. Clobbers A, X.
pad:
    .a16
    .i16
    sta z:US_T1
    lda f:US_LEN
    tax
:   txa
    cmp z:US_T1
    bcs :+
    lda #' '
    jsr card::one
    bra :-
:   txa
    sta f:US_LEN
    rts

; A row of the page: X = where it stands in `table`.
row:
    .a16
    .i16
    phx
    jsr card::new_line
    plx
    phx
    ldy a:table + 2, x
    jsr card::put
    plx
    phx
    lda a:table + 4, x
    tax
    lda f:CK, x
    pha                             ; right-aligned: one place less for each digit
    ldy #(COL_N - 1)
    ldx #8
:   cmp a:tens - 2, x
    bcc :+
    dey
    dex
    dex
    bne :-
:   tya
    jsr pad
    pla
    jsr number
    plx
    phx
    ldy a:table + 6, x
    jsr card::put
    lda #COL_E
    jsr pad
    plx
    lda a:table + 0, x
    tax
    jmp card::small

.macro ROW at, text, value, unit
    .word at, .loword(text), .loword(value) - .loword(CK), .loword(unit)
.endmacro
table:
    ROW 5, p_shown, SHOWN, u_all
    ROW 6, p_late, LATE, u_none
    ROW 7, p_busy, BUSY0, u_none
    ROW 8, p_band, BAND0, u_none
    ROW 9, p_skips, STEP, u_none
    ROW 10, p_held, HELD0, u_none
    ROW 11, p_canyon, CANYON, u_none
    ROW 12, p_stream, STREAM0, u_none
    ROW 18, p_ready, READY, u_201
    ROW 19, p_bar, READY_AT, u_none
    ROW 20, p_readyc, READY_C, u_173
    ROW 21, p_bar, READY_CAT, u_none
    ROW 22, p_vbl, VBL, u_lines
    ROW 23, p_lost, LOST, u_none
    ROW 24, p_vcr, VCR, u_none
    ROW 25, p_hz, LINES, u_none
TABLE_END:

; The figures, case 4 of the cards. A16 I16.
page:
    .a16
    .i16
    lda f:ON
    beq @said                       ; (already made up, or never counted: the chip was silent)
    lda #0
    sta f:ON
    lda z:FS_LATE                   ; the renderer's counts since the film began
    sec
    sbc f:BUSY0
    sta f:BUSY0
    lda z:FS_BAND
    sec
    sbc f:BAND0
    sta f:BAND0
    lda z:FS_HELD
    sec
    sbc f:HELD0
    sta f:HELD0
    lda z:FG_LATE
    sec
    sbc f:STREAM0
    sta f:STREAM0
    lda z:US_SKIPS
    sta f:STEP
    lda f:READY_AT
    jsr bar
    sta f:READY_AT
    lda f:READY_CAT
    jsr bar
    sta f:READY_CAT
    lda f:LINES
    cmp #300
    lda #60
    bcc :+
    lda #50
:   sta f:LINES
@said:
    .a16
    jsr card::new_line
    TELL p_title
    ldx #2
    jsr card::small
    ldx #0
:   phx
    jsr row
    pla
    clc
    adc #8
    tax
    cpx #(TABLE_END - table)
    bcc :-
    jsr card::new_line
    TELL p_scenes
    ldx #14
    jsr card::small
    ldx #0
    lda #15
@three:                             ; three scenes a line
    .a16
    pha
    phx
    jsr card::new_line
    plx
    lda #10
@scene:
    .a16
    pha
    phx
    ldy a:names, x
    jsr card::put
    plx
    phx
    lda f:SCENES, x
    jsr number
    plx
    pla
    phx
    pha
    jsr pad
    pla
    plx
    clc
    adc #10
    inx
    inx
    cmp #40                         ; 10, 20, 30: the end of the line
    bcc @scene
    pla
    phx
    pha
    tax
    jsr card::small
    pla
    plx
    inc a
    cpx #18
    bcc @three
    jsr card::new_line
    TELL p_again
    ldx #26
    jmp card::small

; A = a picture -> the bar it is in. Clobbers X.
bar:
    .a16
    .i16
    ldx #0
:   sec
    sbc #BAR_PICS
    bcc :+
    inx
    bra :-
:   txa
    rts
BAR_PICS = 66

names:    .word .loword(n1), .loword(n2), .loword(n3), .loword(n4), .loword(n5), .loword(n6), .loword(n7), .loword(n8), .loword(n9)
n1:       .byte "City ", 0
n2:       .byte "Road ", 0
n3:       .byte "Harbor ", 0
n4:       .byte "Farms ", 0
n5:       .byte "Hills ", 0
n6:       .byte "Valley ", 0
n7:       .byte "Arch ", 0
n8:       .byte "Town ", 0
n9:       .byte "Home ", 0
p_title:  .byte "ALPENGLOW - console run 10", 0
p_shown:  .byte "Pictures shown", 0
p_late:   .byte "Came late", 0
p_busy:   .byte "Chip not done", 0
p_band:   .byte "Copy began too late", 0
p_skips:  .byte "Left out", 0
p_held:   .byte "Held back", 0
p_canyon: .byte "Late in the canyon", 0
p_stream: .byte "Ground came late", 0
p_scenes: .byte "Came late, scene by scene:", 0
p_ready:  .byte "Chip done, line", 0
p_readyc: .byte "In canyon, line", 0
p_bar:    .byte "  in bar", 0
p_vbl:    .byte "VBlank done, line", 0
p_lost:   .byte "Chip did not answer", 0
p_vcr:    .byte "Chip version", 0
p_hz:     .byte "Console, Hz", 0
p_again:  .byte "START plays the film again.", 0
u_none:   .byte 0
u_all:    .byte " of 5079", 0            ; (the title has shown the first one)
u_201:    .byte " of 201", 0
u_173:    .byte " of 173", 0
u_lines:  .byte " of 262", 0
.assert FILM_N = 5081 && FS_BOTV = 201 && V_LINE = 173, error, "check: the page's words and the film disagree"
.endscope
check_lost = check::LOST
check_page = check::page             ; (card.asm stands in front of this)
