; =============================================================================
; save.asm — results as a block in the cart's saved RAM, twice (-D NW_SAVE)
; =============================================================================
; For a run nobody watches: the console is driven over the cart's USB link, and only
; the save file comes back. tools/nightwheel_decode.py reads it and holds the same
; layout. These builds declare a battery (chipset $35), so the cart's firmware writes
; all 32 KiB of BW-RAM to the card on the way back to its menu.
;
; WHERE. Each 16 KiB picture claim ends in 1,792 bytes no picture reaches: 416 tiles,
; then the map's rows, then this. File offsets $3900 and $7900.
;
; THE BLOCK, little-endian
;    0  8  "NWCHECK1"; while the run is on, "NWBUSY-1"
;    8  1  format, 1                          9  1  end: SVE_*
;   10  2  run: one more each time          12  2  bytes, both sums included
;   14  2  the ROM's own header checksum    16  1  passes done, of 8
;   17  1  1 = a 50 Hz console              18  1  $4210, the CPU's version
;   19  1  $213F, the PPU's                 20  2  tiles sent each way in a pass
;   22  2  0
;   24     six ways, 10 bytes each: wrong tiles; the first one's number; a bit for
;          each of the 13 rows that had one; the first wrong word as it came back;
;          that word's place (16 a tile)
;   84 12  the sa1 feature's record (docs/notes/sa1.md section 9)
;   96  2  the sum of the bytes before it   98  2  the sum of those running sums
; The magic goes in last: a file with it holds a whole result. The show's own block
; (snap.asm) shares bytes 0-19, the sums, and these routines.
SV_OFS    = NW_MAP_OFS + NW_WBANDS * 64
SV_A      = ES_B_NW_PIC0_LONG + SV_OFS
SV_B      = ES_B_NW_PIC1_LONG + SV_OFS
.ifdef NW_DIAG
SV_WAYS   = 24
SV_SA1    = 84
SV_SUM    = 96
.else
SV_SUM    = SN_SNAPS + SN_COUNT * SN_REC
.endif
SV_BYTES  = SV_SUM + 4
SV_HDR_SUM = (1 << 16) - 34     ; 34 bytes before the end of bank 0
SV_RUN    = 10
SV_DONE   = 16                  ; passes
.assert SV_OFS + SV_BYTES <= ES_B_NW_PIC0_SIZE && SV_OFS + SV_BYTES <= ES_B_NW_PIC1_SIZE, error, "the block outgrew the pictures' claims"
.assert SV_OFS = $3900 && ES_B_NW_PIC0_OFS = 0 && ES_B_NW_PIC1_OFS = $4000, error, "the block moved: tell tools/nightwheel_decode.py"
SVE_WHOLE = 0
SVE_BOOT  = 1                   ; the SA-1 never answered
SVE_LOST  = 2                   ; it stopped answering on the way

US_NOTE   = US_FRAME            ; (no show runs)

; both copies, X = the offset. WIDTH-RISK: A16 or A8, as the caller has it
.macro SV_PUT
    sta f:SV_A, x
    sta f:SV_B, x
.endmacro

; --- sv_begin: the run has started: its number, the busy mark, everything else 0 ------
sv_begin:
    .a16
    .i16
    ldx #6                      ; a block from before, whole or cut short?
:   lda f:SV_A, x
    cmp f:sv_magic, x
    bne :+
    dex
    dex
    bpl :-
    bra @old
:   ldx #6
:   lda f:SV_A, x
    cmp f:sv_busy, x
    bne @new
    dex
    dex
    bpl :-
@old:
    .a16
    lda f:SV_A + SV_RUN
    bra @number
@new:
    .a16
    lda #0
@number:
    .a16
    inc a
    pha
    ldx #(SV_BYTES - 2)
    lda #0
:   SV_PUT
    dex
    dex
    bpl :-
    pla
    ldx #SV_RUN
    SV_PUT
    ldx #6
:   lda f:sv_busy, x
    SV_PUT
    dex
    dex
    bpl :-
    rts
.ifdef NW_DIAG
sv_magic: .byte "NWCHECK1"
sv_busy:  .byte "NWBUSY-1"
.else
sv_magic: .byte "NWSHOW-1"
sv_busy:  .byte "NWBUSY-2"
.endif

; --- sv_finish: A = SVE_*. Everything, the sums, and last of all the magic -------------
sv_finish:
    .a16
    .i16
    xba
    ora #1                      ; the format below, the end above
    ldx #8
    SV_PUT
    lda #SV_BYTES
    ldx #12
    SV_PUT
    lda a:SV_HDR_SUM            ; the header's checksum: which build this is
    ldx #14
    SV_PUT
.ifdef NW_DIAG
    lda #DG_TILES
    ldx #20
    SV_PUT
.endif
    sep #$20
    .a8
    lda z:ES_RGN_PAL
    ldx #17
    SV_PUT
    lda a:$4210
    ldx #18
    SV_PUT
    lda a:$213F
    ldx #19
    SV_PUT
    rep #$20
    .a16
.ifdef NW_DIAG
    ; ---- the six ways ------------------------------------------------------------
    stz z:DG_WAY
    ldx #SV_WAYS
@way:
    .a16
    ldy #0
@field:
    .a16
    phx
    tya
    asl a                       ; the five tables lie 12 bytes apart, two of them...
    asl a
    sta z:US_TMP
    asl a
    adc z:US_TMP
    sta z:US_TMP
    lda z:DG_WAY
    asl a
    adc z:US_TMP
    tax
    cpy #2
    bcs :+
    lda f:DG_BAD, x             ; ...here
    bra @put
:   lda f:DG_ROWS - 24, x       ; ...and three there
@put:
    .a16
    plx
    SV_PUT
    inx
    inx
    iny
    cpy #5
    bcc @field
    inc z:DG_WAY
    lda z:DG_WAY
    cmp #6
    bcc @way
    ldy #0
    ldx #SV_SA1
:   lda a:ES_SA1_DIAG, y
    SV_PUT
    inx
    inx
    iny
    iny
    cpy #12
    bcc :-
.else
    jsr sn_figures
.endif
    ; ---- the magic belongs to the sum, but goes in last ------------------------------
    stz z:US_TMP                ; the sum
    stz z:US_TMP2               ; the sum of the sums
    ldx #0
@sum:
    .a16
    cpx #8
    bcs :+
    lda f:sv_magic, x
    bra :++
:   lda f:SV_A, x
:   and #$00FF
    clc
    adc z:US_TMP
    sta z:US_TMP
    clc
    adc z:US_TMP2
    sta z:US_TMP2
    inx
    cpx #SV_SUM
    bcc @sum
    lda z:US_TMP
    SV_PUT                      ; X = SV_SUM
    inx
    inx
    lda z:US_TMP2
    SV_PUT
    ldx #6
:   lda f:sv_magic, x
    SV_PUT
    dex
    dex
    bpl :-
    rts

.ifdef NW_DIAG
; --- sv_note: a wrong word in A, of tile Y; the first of a way is kept. Keeps X, Y ------
sv_note:
    .a16
    .i16
    sta z:US_NOTE
    lda z:US_SPK                ; not the tile's first?
    bne @rts
    phx
    lda z:DG_WAY
    asl a
    tax
    lda f:DG_BAD, x
    bne :+                      ; not the way's?
    lda z:US_NOTE
    sta f:DG_GOT, x
    tya
    asl a
    asl a
    asl a
    asl a
    clc
    adc #16
    sec
    sbc z:US_STM
    sta f:DG_WHERE, x
:   plx
@rts:
    .a16
    rts
; tile Y of this way was wrong: its row's bit. Keeps Y
sv_row:
    .a16
    .i16
    tya
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    tax
    lda #1
:   dex
    bmi :+
    asl a
    bra :-
:   sta z:US_NOTE
    lda z:DG_WAY
    asl a
    tax
    lda f:DG_ROWS, x
    ora z:US_NOTE
    sta f:DG_ROWS, x
    rts
.endif
