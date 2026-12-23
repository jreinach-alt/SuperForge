; =============================================================================
; colo_kern.asm — turn and scale a round part, live, on the SA-1
; =============================================================================
; See feature.toml for the idea. Everything here runs ON THE SA-1;
; the S-CPU's side is one sa1_call(colo_job_draw) with the picture's
; inputs in ES_I_COLO_JOB (layout JB_*).

; ---- the job block (I-RAM, written by the S-CPU) ----------------------------
JB_BUF   = 0      ; u16 0/1: which BW-RAM picture to draw
JB_WANG  = 2      ; u16 the wheel's angle, 0-1023
JB_WSX   = 4      ; u16 texels per screen pixel across, 8.8
JB_WSY   = 6      ; u16 ... and down
JB_WR    = 8      ; u16 the wheel's radius in lines (0-96): picks the tiles
JB_WTEX  = 10     ; u16 texture centre, v * 256 + u
JB_WBANK = 12     ; u16 the texture's low-nibble bank (high nibble: + 1)
JB_PANG  = 14     ; u16 the pinion's angle
JB_PON   = 16     ; u16 0 = the pinion is not drawn this picture
JB_MAP   = 18     ; u16 1 = write the wheel's tilemap for this radius too
JB_MBASE = 20     ; u16 the map's tile number for tile 0
JB_COUNT = 22     ; u16 the measuring build's pictures

; ---- the kernel's direct page ------------------------------------------------
K_DU  = 0         ; s8.16 texture step per pixel across: frac16, int16
K_DV  = 4
K_EU  = 8         ; s8.16 ... per line down
K_EV  = 12
K_UA  = 16        ; the running texel along the line, 8.8
K_VA  = 20
K_RU  = 24        ; the line's texel at the part's middle, 8.16
K_RV  = 28
K_S   = 32
K_C   = 34
K_SX  = 36
K_SY  = 38
K_ANG = 40
K_N   = 42        ; the part's half width in pixels = its line's bytes (96/32)
K_UP  = 44        ; bands above the middle
K_BE  = 46        ; bands in all
K_HWP = 48        ; the half-width table row
K_TMP = 50        ; 0: tiles are numbered on; else a table of first tiles
K_BNK = 52        ; texture bank, low nibble copy
K_TIL = 54        ; the next tile number in the picture
K_ENT = 56        ; where a line enters the generated code
K_EXI = 58        ; where it leaves (patched)
K_SAV = 60        ; the 3 bytes under the patch
K_SP  = 64
K_SS  = 66        ; the line's last byte in the BW-RAM window, minus a row
K_BND = 68
K_W   = 70        ; tiles in this piece
K_L   = 72        ; its first column
K_LFT = 74        ; tiles left in the band
K_T   = 76        ; scratch, 4 bytes
K_XT  = 80        ; 8 words: the band's 8 line texels
K_PIC = 96        ; the picture's first BW-RAM offset
K_CEN = 98
K_X   = 100       ; scratch, 4 bytes
K_COL = 104       ; half the part's columns
K_BL  = 106       ; the bank under the texture
K_GU  = 108       ; the step across, 8.8
K_GV  = 110
.assert 112 <= ES_I_COLO_K_SIZE, error, "colo_kern: the direct page outgrew its claim"

COLO_NB    = 96                 ; bytes in the widest line: 192 pixels
COLO_BLK   = 9                  ; lda long,x (4) + ora long,x (4) + pha (1)
COLO_ROWB  = 128                ; bytes from one line to the next (32 tiles)
COLO_ENDJ  = ES_I_COLO_CODE + COLO_NB * COLO_BLK ; the code's last instruction
.assert COLO_NB * COLO_BLK + 3 <= ES_I_COLO_CODE_SIZE, error, "colo_kern: generated line outgrew its claim"
COLO_QUARTER = 2 << 8          ; a quarter turn in the sine table, bytes
COLO_WIN   = 3 << 13             ; the SA-1's BW-RAM window: 8 KiB, bank $00
COLO_WBANDS = COLO_UP + COLO_DN ; the wheel's bands
COLO_PIN_TILE = 384             ; the pinion's first tile in a picture
COLO_MAP_OFS  = 448 * 32        ; the tilemap rows after the pixels
.assert COLO_MAP_OFS + COLO_WBANDS * 64 <= ES_B_COLO_PIC0_SIZE, error, "colo_kern: a picture outgrew its claim"
.assert (ES_B_COLO_PIC0_OFS & $1FFF) = 0 && (ES_B_COLO_PIC1_OFS & $1FFF) = 0, error, "colo_kern: pictures start on the 8 KiB window"
.assert (ES_I_COLO_K_OFS & $FF) = 0, error, "colo_kern: the direct page is page-aligned"

; --- colo_job_boot: the generated line's fixed bytes, the line loop -----------
; CONTRACT colo_job_boot
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      opcodes of the 96 blocks in I-RAM, the closing jmp, the line
;             loop's copy; character conversion type 1 armed
;   clobbers: A, X, Y, N, Z, C
;   assumes:  RUNS ON THE SA-1 (an sa1_call target)
;   tail:     rts
colo_job_boot:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "colo_job_boot"
    ldy #0
@block:
    .a16
    sep #$20
    .a8
    lda #$BF                    ; lda long,x
    sta a:ES_I_COLO_CODE + 0, y
    lda #$1F                    ; ora long,x
    sta a:ES_I_COLO_CODE + 4, y
    lda #$48                    ; pha
    sta a:ES_I_COLO_CODE + 8, y
    rep #$20
    .a16
    tya
    clc
    adc #COLO_BLK
    tay
    cpy #(COLO_NB * COLO_BLK)
    bcc @block
    sep #$20
    .a8
    lda #$4C                    ; jmp abs
    sta a:COLO_ENDJ
    rep #$20
    .a16
    lda #COLO_BACK
    sta a:COLO_ENDJ + 1
    ldx #0
    sep #$20
    .a8
@row:
    .a8
    lda a:ck_row, x
    sta a:ES_I_COLO_ROW, x
    inx
    cpx #(ck_row_end - ck_row)
    bcc @row
    rep #$20
    .a16
    jsr sa1x_cc1_arm
    rts

; --- the line loop: runs from ES_I_COLO_ROW, never from here ------------------
; WIDTH-RISK: S is the pixel pointer and the code between the jmp and
; ck_back is generated; it is A8/I16 throughout. Y = the line * 2.
ck_row:
    .a16
    .i16
    lda z:K_SS
    clc
    adc #COLO_ROWB
    sta z:K_SS
    tcs
    ldx z:K_XT, y
    sep #$20
    .a8
    jmp (ES_I_COLO_K_OFS + K_ENT) ; -> the generated line -> ck_back
ck_back:
    rep #$20
    .a16
    iny
    iny
    cpy #16
    bcc ck_row
    jmp ck_piece_done
ck_row_end:
.assert ck_row_end - ck_row <= ES_I_COLO_ROW_SIZE, error, "colo_kern: the line loop outgrew its claim"
COLO_BACK = ES_I_COLO_ROW + (ck_back - ck_row)

; --- colo_job_draw: one whole picture -----------------------------------------
; CONTRACT colo_job_draw
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       ES_I_COLO_JOB (JB_*)
;   out:      the wheel's tiles, and the pinion's when JB_PON, in BW-RAM
;             picture JB_BUF; its tilemap rows when JB_MAP
;   clobbers: A, X, Y, N, Z, C, V
;   assumes:  RUNS ON THE SA-1 with interrupts masked (S points into BW-RAM
;             while lines are drawn: nothing may push). colo_job_boot ran
;   tail:     rts
colo_job_draw:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "colo_job_draw"
    phd
    lda #ES_I_COLO_K_OFS        ; REG-LINT: ok — D moves into SA-1 I-RAM
    tcd
    lda #ES_B_COLO_PIC0_OFS
    ldx a:ES_I_COLO_JOB + JB_BUF
    beq :+
    lda #ES_B_COLO_PIC1_OFS
:   sta z:K_PIC
    ; ---- the wheel ---------------------------------------------------------
    lda a:ES_I_COLO_JOB + JB_WANG
    sta z:K_ANG
    lda a:ES_I_COLO_JOB + JB_WSX
    sta z:K_SX
    lda a:ES_I_COLO_JOB + JB_WSY
    sta z:K_SY
    lda a:ES_I_COLO_JOB + JB_WTEX
    sta z:K_CEN
    lda a:ES_I_COLO_JOB + JB_WBANK
    sta z:K_BNK
    lda #COLO_NB
    sta z:K_N
    lda #COLO_UP
    sta z:K_UP
    lda #COLO_WBANDS
    sta z:K_BE
    lda #12
    sta z:K_COL
    lda a:ES_I_COLO_JOB + JB_WR
    asl a
    asl a
    sta z:K_T
    asl a
    asl a
    adc z:K_T                   ; radius * 20 bands
    sta z:K_HWP
    stz z:K_TMP
    stz z:K_TIL
    jsr ck_part
    lda a:ES_I_COLO_JOB + JB_MAP
    beq :+
    jsr ck_map
:   ; ---- the pinion --------------------------------------------------------
    lda a:ES_I_COLO_JOB + JB_PON
    beq @out
    lda a:ES_I_COLO_JOB + JB_PANG
    sta z:K_ANG
    lda #COLO_PIN_SX
    sta z:K_SX
    lda #COLO_PIN_SY
    sta z:K_SY
    lda #COLO_PIN_CEN
    sta z:K_CEN
    lda #COLO_PIN_BANK
    sta z:K_BNK
    lda #32
    sta z:K_N
    lda #4
    sta z:K_UP
    sta z:K_COL
    lda #8
    sta z:K_BE
    lda #(97 * COLO_WBANDS)     ; the pinion's row follows the 97 radii
    sta z:K_HWP
    lda #ck_pin_tiles
    sta z:K_TMP
    jsr ck_part
@out:
    .a16
.ifdef COLO_BENCH
    ; the measuring build (docs/colossus.md §4): draw for ever, turning, and
    ; count — while the S-CPU delivers and plays the show as always
    stz a:ES_I_COLO_JOB + JB_MAP
    inc a:ES_I_COLO_JOB + JB_COUNT
    lda a:ES_I_COLO_JOB + JB_WANG
    clc
    adc #6
    and #((4 << 8) - 1)
    sta a:ES_I_COLO_JOB + JB_WANG
    pld
    jmp colo_job_draw
.else
    pld
    rts
.endif

; the pinion fills four 32x32 sprites: names 0-3, 4-7, 8-11, 12-15 across,
; four rows down. Its 8 bands of 8 tiles, as OBJ names:
ck_pin_tiles:
    .word COLO_PIN_TILE + 0, COLO_PIN_TILE + 16, COLO_PIN_TILE + 32, COLO_PIN_TILE + 48
    .word COLO_PIN_TILE + 8, COLO_PIN_TILE + 24, COLO_PIN_TILE + 40, COLO_PIN_TILE + 56

; --- ck_mul: (X) = A * Y >> 7 as s8.16. A = s1.15 sine, Y = u8.8 step ---------
ck_mul:
    .a16
    .i16
    sta a:$2251                 ; MA
    sty a:$2253                 ; MB: the $2254 write starts it
    nop                         ; 5 SA-1 cycles
    nop
    nop
    lda a:$2306                 ; the product, 23 fraction bits
    asl a
    sta z:K_T
    lda a:$2308
    rol a
    sta z:K_T + 2               ; ... 24 fraction bits
    lda z:K_T + 1
    sta z:0, x                  ; the upper 16 of them
    lda z:K_T + 3               ; the whole part, signed 8 (K_T + 4 is junk)
    and #$00FF
    cmp #$0080
    bcc :+
    ora #$FF00
:   sta z:2, x
    rts

; --- ck_scale: K_X = (X) * K_N (32 or 96), 8.16 -------------------------------
ck_scale:
    .a16
    .i16
    lda z:0, x
    sta z:K_X
    lda z:2, x
    ldy #5
:   asl z:K_X
    rol a
    dey
    bne :-
    sta z:K_X + 2
    lda z:K_N
    cmp #COLO_NB
    bne @done                   ; 32
    lda z:K_X
    sta z:K_T
    lda z:K_X + 2
    sta z:K_T + 2
    asl z:K_X
    rol z:K_X + 2
    lda z:K_X
    clc
    adc z:K_T
    sta z:K_X
    lda z:K_X + 2
    adc z:K_T + 2
    sta z:K_X + 2               ; 96
@done:
    .a16
    rts

; --- ck_half: K_X = (X) / 2 - K_X --------------------------------------------
ck_half:
    .a16
    .i16
    lda z:2, x
    cmp #$8000
    ror a
    sta z:K_T + 2
    lda z:0, x
    ror a
    sec
    sbc z:K_X
    sta z:K_X
    lda z:K_T + 2
    sbc z:K_X + 2
    sta z:K_X + 2
    rts

; --- CK_TEXEL: one texel address into the generated line, then step on --------
; Y = the block. The carry tells which bank the sum fell in. Clobbers A.
; WIDTH-RISK: entry A16/I16, exit A16/I16; A8 in between for the bank byte
.macro CK_TEXEL ct_at, ct_copy
    lda z:K_UA
    xba
    and #$00FF
    sta z:K_T
    lda z:K_VA
    and #$FF00
    ora z:K_T
    clc
    adc #((127 << 8) + 128)     ; - $8080, a bank up
    sta a:ES_I_COLO_CODE + ct_at, y
    sep #$20
    lda z:K_BL
    adc #ct_copy
    sta a:ES_I_COLO_CODE + ct_at + 2, y
    rep #$21                    ; A16, C clear
    lda z:K_UA
    adc z:K_GU
    sta z:K_UA
    lda z:K_VA
    clc
    adc z:K_GV
    sta z:K_VA
.endmacro

; --- ck_part: one part, from its inputs in the direct page --------------------
ck_part:
    .a16
    .i16
    sep #$20
    .a8
    stz a:$2250                 ; MCNT: signed multiply
    rep #$20
    .a16
    lda z:K_ANG
    asl a
    tax
    lda f:colo_sin_bin, x
    sta z:K_S
    lda f:colo_sin_bin + COLO_QUARTER, x
    sta z:K_C
    ldy z:K_SX
    ldx #K_DU
    jsr ck_mul                  ; du = sx cos
    lda z:K_S
    ldy z:K_SX
    ldx #K_DV
    jsr ck_mul                  ; dv = sx sin
    lda z:K_C
    ldy z:K_SY
    ldx #K_EV
    jsr ck_mul                  ; ev = sy cos
    lda #0
    sec
    sbc z:K_S
    ldy z:K_SY
    ldx #K_EU
    jsr ck_mul                  ; eu = -sy sin
    ; ---- the line's first pixel: -N + 1/2, plus 1/2 texel for the rounding,
    ; plus 128 so that both parts stay positive; 8.8 from here (the step's last
    ; 8 bits are worth 0.2 texel at the line's end) ----------------------------
    ldx #K_DU
    jsr ck_first
    sta z:K_UA
    ldx #K_DV
    jsr ck_first
    sta z:K_VA
    lda z:K_DU                  ; the steps to 8.8, to the nearest
    and #$0080
    cmp #$0080                  ; C = the first bit dropped
    lda z:K_DU + 1
    adc #0
    sta z:K_GU
    lda z:K_DV
    and #$0080
    cmp #$0080
    lda z:K_DV + 1
    adc #0
    sta z:K_GV
    lda z:K_BNK                 ; an offset of 128 rows and columns too many:
    dec a                       ;   start a bank lower, less $8080
    sta z:K_BL
    ; ---- write the line, left to right (the code itself runs right to left) --
    ldy #((COLO_NB - 1) * COLO_BLK)
    ldx z:K_N
@gen:
    .a16
    CK_TEXEL 1, 0               ; the left pixel: the low-nibble copy
    CK_TEXEL 5, 1               ; the right one: the high-nibble copy
    tya
    sec
    sbc #COLO_BLK
    tay
    dex
    beq :+
    jmp @gen
:
    ; ---- the first line's middle texel ----------------------------------------
    ldx #K_EU
    jsr ck_scale
    jsr ck_half
    lda z:K_X
    sta z:K_RU
    lda z:K_CEN
    and #$00FF
    clc
    adc z:K_X + 2
    sta z:K_RU + 2
    ldx #K_EV
    jsr ck_scale
    jsr ck_half
    lda z:K_X
    sta z:K_RV
    lda z:K_CEN
    xba
    and #$00FF
    clc
    adc z:K_X + 2
    sta z:K_RV + 2
    tsc
    sta z:K_SP
    stz z:K_BND
ck_band:
    .a16
    .i16
    ldx #0
@line:
    .a16
    lda z:K_RU + 2
    and #$00FF
    sta z:K_T
    lda z:K_RV + 2
    xba
    and #$FF00
    ora z:K_T
    sta z:K_XT, x
    lda z:K_RU
    clc
    adc z:K_EU
    sta z:K_RU
    lda z:K_RU + 2
    adc z:K_EU + 2
    sta z:K_RU + 2
    lda z:K_RV
    clc
    adc z:K_EV
    sta z:K_RV
    lda z:K_RV + 2
    adc z:K_EV + 2
    sta z:K_RV + 2
    inx
    inx
    cpx #16
    bcc @line
    lda z:K_HWP
    clc
    adc z:K_BND
    tax
    lda f:colo_hw_bin, x        ; the band's half width, tiles
    and #$00FF
    bne :+
    jmp ck_next
:   sta z:K_W
    asl a
    sta z:K_LFT
    lda z:K_COL
    sec
    sbc z:K_W
    sta z:K_L
    lda z:K_TMP
    beq ck_piece
    lda z:K_BND
    asl a
    clc
    adc z:K_TMP
    tax
    lda a:0, x
    sta z:K_TIL
ck_piece:
    .a16
    .i16
    ; ---- as many tiles as the picture's row of 32 still holds -----------------
    lda z:K_TIL
    and #31
    eor #31
    inc a
    cmp z:K_LFT
    bcc :+
    lda z:K_LFT
:   sta z:K_W
    clc
    adc z:K_L
    jsr ck_addr                 ; the line enters at its right end...
    sta z:K_ENT
    lda z:K_L
    jsr ck_addr                 ; ...and leaves after its left one
    sta z:K_EXI
    tax
    lda a:0, x
    sta z:K_SAV
    lda a:1, x
    sta z:K_SAV + 1
    lda #COLO_BACK
    sta a:1, x
    sep #$20
    .a8
    lda #$4C                    ; jmp COLO_BACK over the next block
    sta a:0, x
    rep #$20
    .a16
    ; ---- the place in BW-RAM: 8 lines of 128 bytes, tiles 4 bytes wide --------
    lda z:K_TIL
    and #$FFE0
    asl a
    asl a
    asl a
    asl a
    asl a
    clc
    adc z:K_PIC
    pha
    and #$1FFF                  ; within the 8 KiB window
    sta z:K_T
    lda z:K_TIL
    and #31
    clc
    adc z:K_W
    asl a
    asl a
    adc z:K_T
    adc #(COLO_WIN - 1 - COLO_ROWB)
    sta z:K_SS
    pla
    xba
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    and #7
    sep #$20
    .a8
    sta a:$2225                 ; BMAP: which 8 KiB
    rep #$20
    .a16
    ldy #0
    jmp ES_I_COLO_ROW
ck_piece_done:
    .a16
    .i16
    lda z:K_SP
    tcs
    ldx z:K_EXI
    lda z:K_SAV
    sta a:0, x
    lda z:K_SAV + 1
    sta a:1, x
    lda z:K_TIL
    clc
    adc z:K_W
    sta z:K_TIL
    lda z:K_L
    clc
    adc z:K_W
    sta z:K_L
    lda z:K_LFT
    sec
    sbc z:K_W
    sta z:K_LFT
    beq ck_next
    jmp ck_piece
ck_next:
    .a16
    inc z:K_BND
    lda z:K_BND
    cmp z:K_BE
    bcs :+
    jmp ck_band
:   rts

; --- ck_addr: tile column A -> the block that ends just left of it ------------
; byte b sits in block 95 - (b - 0) counted from the code's start, so the
; code that draws everything left of column c starts at block 96 - 4c.
ck_addr:
    .a16
    .i16
    asl a
    asl a
    eor #$FFFF
    sec
    adc #COLO_NB
    sta z:K_T
    asl a
    asl a
    asl a
    clc
    adc z:K_T
    adc #ES_I_COLO_CODE
    rts

; --- ck_first: the line's first texel coordinate for step (X), 8.8 + 128.5 -----
ck_first:
    .a16
    .i16
    jsr ck_scale
    jsr ck_half
    lda z:K_X + 1
    clc
    adc #((128 << 8) + 128)
    rts

; --- ck_map: the wheel's tilemap rows for this radius -------------------------
; 20 rows of 32 cells: covered cells count tiles up from JB_MBASE in drawing
; order, each with the palette the light gives that place; the rest are blank
ck_map:
    .a16
    .i16
    lda a:ES_I_COLO_JOB + JB_MBASE
    sta z:K_TIL
    lda z:K_PIC
    clc
    adc #COLO_MAP_OFS
    tax                         ; X = the cell, a BW-RAM offset
    stz z:K_BND
@mrow:
    .a16
    phx
    lda z:K_HWP
    clc
    adc z:K_BND
    tax
    lda f:colo_hw_bin, x
    plx
    and #$00FF
    sta z:K_W
    lda #COLO_HUB_COL
    sec
    sbc z:K_W
    sta z:K_L                   ; first covered column
    lda #COLO_HUB_COL
    clc
    adc z:K_W
    sta z:K_LFT                 ; one past the last
    ldy #0
@cell:
    .a16
    cpy z:K_L
    bcc @blank
    cpy z:K_LFT
    bcs @blank
    phx
    lda z:K_BND
    asl a
    asl a
    asl a
    asl a
    asl a
    sta z:K_T
    tya
    clc
    adc z:K_T
    tax
    lda f:colo_light_bin, x     ; the palette bits, high byte
    and #$00FF
    xba
    ora z:K_TIL
    inc z:K_TIL
    plx
    bra @put
@blank:
    .a16
    lda #COLO_BLANK_TILE
@put:
    .a16
    sta f:ES_B_COLO_PIC0_LONG - ES_B_COLO_PIC0_OFS, x
    inx
    inx
    iny
    cpy #32
    bcc @cell
    inc z:K_BND
    lda z:K_BND
    cmp #COLO_WBANDS
    bcc @mrow
    rts
