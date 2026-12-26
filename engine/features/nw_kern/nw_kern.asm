; =============================================================================
; nw_kern.asm — turn and scale a round part, live, on the SA-1
; =============================================================================
; See feature.toml for the idea. Everything here runs ON THE SA-1;
; the S-CPU's side is one sa1_call(nw_job_draw) with the picture's
; inputs in ES_I_NW_JOB (layout JB_*).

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
JB_KIND  = 24     ; u16 0 = the wheel, 1 = the moon
JB_LO    = 26     ; u16 the map's rows from here...
JB_HI    = 28     ; u16 ...to here (0-20) show tiles; the others are off the
                  ;   picture and stay blank, or they would come round again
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
K_LO  = 178
K_HI  = 180
.assert 182 <= ES_I_NW_K_SIZE, error, "nw_kern: the direct page outgrew its claim"
K_X   = 100       ; scratch, 4 bytes
K_COL = 104       ; half the part's columns
K_GU  = 108       ; the step across, 8.8
K_GV  = 110
K_HID = 112       ; the hidden columns' table row, 0 = the part has none
K_RL  = 114       ; the band's right piece: first column, tiles (0 = none/done)
K_RN  = 116
K_A1  = 118       ; the left pixel's texel address
K_BK  = 120       ; the neighbour sheet's bank
K_PAIR = 122      ; 1 = the part has neighbour sheets
K_CNT = 124       ; bytes of the line written
K_MOON = 126
NW_DRAWN = ES_I_NW_K + 188      ; (NW_SNAP builds only)
K_ADR = 128       ; 25 words: where the code left of each tile column starts
.assert K_ADR + 50 <= ES_I_NW_K_SIZE, error, "nw_kern: the direct page outgrew its claim"

NW_NB    = 96                 ; bytes in the widest line: 192 pixels
NW_BLK   = 9                  ; lda long,x (4) + ora long,x (4) + pha (1)
NW_ROWB  = 128                ; bytes from one line to the next (32 tiles)
NW_SHORT = 5                  ; lda long,x + pha: a pair in one read
NW_ENDJ  = ES_I_NW_CODE + NW_NB * NW_BLK ; the code's last instruction
.assert NW_NB * NW_BLK + 3 <= ES_I_NW_CODE_SIZE, error, "nw_kern: generated line outgrew its claim"
NW_QUARTER = 2 << 8          ; a quarter turn in the sine table, bytes
NW_WIN   = 3 << 13             ; the SA-1's BW-RAM window: 8 KiB, bank $00
NW_WBANDS = NW_UP + NW_DN ; the wheel's bands
NW_PIN_TILE = NW_SET             ; the pinion's first tile in a picture
NW_MAP_OFS  = (NW_SET + 64) * 32        ; the tilemap rows after the pixels
.assert NW_MAP_OFS + NW_WBANDS * 64 <= ES_B_NW_PIC0_SIZE, error, "nw_kern: a picture outgrew its claim"
.assert (ES_B_NW_PIC0_OFS & $1FFF) = 0 && (ES_B_NW_PIC1_OFS & $1FFF) = 0, error, "nw_kern: pictures start on the 8 KiB window"
.assert (ES_I_NW_K_OFS & $FF) = 0, error, "nw_kern: the direct page is page-aligned"

; --- nw_job_boot: the generated line's fixed bytes, the line loop -----------
; CONTRACT nw_job_boot
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the generated line's closing jmp, the line loop's copy; character conversion type 1 armed
;   clobbers: A, X, Y, N, Z, C
;   assumes:  RUNS ON THE SA-1 (an sa1_call target)
;   tail:     rts
nw_job_boot:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "nw_job_boot"
    sep #$20
    .a8
    lda #$4C                    ; jmp abs
    sta a:NW_ENDJ
    rep #$20
    .a16
    lda #NW_BACK
    sta a:NW_ENDJ + 1
    ldx #0
    sep #$20
    .a8
@row:
    .a8
    lda a:ck_row, x
    sta a:ES_I_NW_ROW, x
    inx
    cpx #(ck_row_end - ck_row)
    bcc @row
    rep #$20
    .a16
    ; ---- the pinion's corners are never drawn: clear them once --------------
    ldx #(64 * 32 - 2)
    lda #0
@clear:
    .a16
    sta f:ES_B_NW_PIC0_LONG + NW_PIN_TILE * 32, x
    sta f:ES_B_NW_PIC1_LONG + NW_PIN_TILE * 32, x
    dex
    dex
    bpl @clear
    jsr sa1x_cc1_arm
    rts

; --- the line loop: runs from ES_I_NW_ROW, never from here ------------------
; WIDTH-RISK: S is the pixel pointer and the code between the jmp and
; ck_back is generated; it is A8/I16 throughout. Y = 14 .. 0,
; the lines from the top (K_XT holds them last first).
ck_row:
    .a16
    .i16
    tsc
    adc #NW_ROWB              ; patched per piece: to the next line's right end
    tcs                         ; (C stays 0: nothing in a line carries)
    ldx z:K_XT, y
    sep #$20
    .a8
    jmp (ES_I_NW_K_OFS + K_ENT) ; -> the generated line -> ck_back
ck_back:
    rep #$20
    .a16
    dey
    dey
    bpl ck_row
    jmp ck_piece_done
ck_row_end:
.assert ck_row_end - ck_row <= ES_I_NW_ROW_SIZE, error, "nw_kern: the line loop outgrew its claim"
NW_BACK = ES_I_NW_ROW + (ck_back - ck_row)
NW_STEP = ES_I_NW_ROW + 2   ; the adc's operand

; --- nw_job_draw: one whole picture -----------------------------------------
; CONTRACT nw_job_draw
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       ES_I_NW_JOB (JB_*)
;   out:      the wheel's tiles, and the pinion's when JB_PON, in BW-RAM
;             picture JB_BUF; its tilemap rows when JB_MAP
;   clobbers: A, X, Y, N, Z, C, V
;   assumes:  RUNS ON THE SA-1 with interrupts masked (S points into BW-RAM
;             while lines are drawn: nothing may push). nw_job_boot ran
;   tail:     rts
nw_job_draw:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "nw_job_draw"
.ifdef NW_STRAIN
    ; the strained build (tests/test_nightwheel.py): a chip that is sometimes far
    ; too slow - 0 to 3 thirds of a frame more, by the picture's angle
    lda a:ES_I_NW_JOB + JB_WANG
    lsr a
    lsr a
    and #3
    inc a
    tay
:   ldx #(3 << 11)
:   dex
    bne :-
    dey
    bne :--
.endif
    phd
    lda #ES_I_NW_K_OFS        ; REG-LINT: ok — D moves into SA-1 I-RAM
    tcd
    lda #ES_B_NW_PIC0_OFS
    ldx a:ES_I_NW_JOB + JB_BUF
    beq :+
    lda #ES_B_NW_PIC1_OFS
:   sta z:K_PIC
    ; ---- the wheel ---------------------------------------------------------
    lda a:ES_I_NW_JOB + JB_WANG
    sta z:K_ANG
    lda a:ES_I_NW_JOB + JB_WSX
    sta z:K_SX
    lda a:ES_I_NW_JOB + JB_WSY
    sta z:K_SY
    lda a:ES_I_NW_JOB + JB_WTEX
    sta z:K_CEN
    lda a:ES_I_NW_JOB + JB_WBANK
    sta z:K_BNK
    lda #NW_NB
    sta z:K_N
    lda #NW_UP
    sta z:K_UP
    lda #NW_WBANDS
    sta z:K_BE
    lda #12
    sta z:K_COL
    lda a:ES_I_NW_JOB + JB_WR
    asl a
    asl a
    sta z:K_T
    asl a
    asl a
    adc z:K_T                   ; radius * 20 bands
    sta z:K_HWP
    stz z:K_TMP
    stz z:K_TIL
    lda #1
    sta z:K_HID
    stz z:K_MOON
    lda a:ES_I_NW_JOB + JB_KIND
    beq :+
    ; ---- the moon: its own widths; ten bands above its middle, not twelve;
    ; nothing stands close enough before it to hide a tile whole ----------------
    sta z:K_MOON
    stz z:K_HID
    lda z:K_HWP
    clc
    adc #NW_HW_MOON
    sta z:K_HWP
:
    stz z:K_PAIR
    lda z:K_BNK
    cmp #NW_WTEX_BANK
    bne :+
    inc z:K_PAIR
:
    jsr ck_part
.ifdef NW_SNAP
    lda z:K_TIL                 ; for the run nobody watches: how many tiles are its own
    sta a:NW_DRAWN
.endif
    lda a:ES_I_NW_JOB + JB_MAP
    beq :+
    jsr ck_map
:   ; ---- the pinion --------------------------------------------------------
    lda a:ES_I_NW_JOB + JB_PON
    beq @out
    lda a:ES_I_NW_JOB + JB_PANG
    sta z:K_ANG
    lda #NW_PIN_SX
    sta z:K_SX
    lda #NW_PIN_SY
    sta z:K_SY
    lda #NW_PIN_CEN
    sta z:K_CEN
    lda #NW_PIN_BANK
    sta z:K_BNK
    lda #32
    sta z:K_N
    lda #4
    sta z:K_UP
    sta z:K_COL
    lda #8
    sta z:K_BE
    lda #(97 * NW_WBANDS)     ; the pinion's row follows the 97 radii
    sta z:K_HWP
    lda #ck_pin_tiles
    sta z:K_TMP
    stz z:K_HID
    stz z:K_PAIR
    stz z:K_MOON
    jsr ck_part
@out:
    .a16
.ifdef NW_BENCH
    ; the measuring build (docs/notes/nightwheel.md §4): draw for ever, turning, and
    ; count — while the S-CPU delivers and plays the show as always
    stz a:ES_I_NW_JOB + JB_MAP
    inc a:ES_I_NW_JOB + JB_COUNT
    lda a:ES_I_NW_JOB + JB_WANG
    clc
    adc #6
    and #((4 << 8) - 1)
    sta a:ES_I_NW_JOB + JB_WANG
    pld
    jmp nw_job_draw
.else
    pld
    rts
.endif

; the pinion fills four 32x32 sprites: names 0-3, 4-7, 8-11, 12-15 across,
; four rows down. Its 8 bands of 8 tiles, as OBJ names:
ck_pin_tiles:
    .word NW_PIN_TILE + 0, NW_PIN_TILE + 16, NW_PIN_TILE + 32, NW_PIN_TILE + 48
    .word NW_PIN_TILE + 8, NW_PIN_TILE + 24, NW_PIN_TILE + 40, NW_PIN_TILE + 56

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
    cmp #NW_NB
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

; --- CK_TEXEL: A = the running texel, v * 256 + u (both + 128); then step on -----
.macro CK_TEXEL
    lda z:K_UA
    clc
    adc z:K_GU
    sta z:K_UA                  ; (stepped first: the old value is A - GU)
    sec
    sbc z:K_GU
    xba
    and #$00FF
    sta z:K_T
    lda z:K_VA
    tax
    clc
    adc z:K_GV
    sta z:K_VA
    txa
    and #$FF00
    ora z:K_T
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
    lda f:nw_sin_bin, x
    sta z:K_S
    lda f:nw_sin_bin + NW_QUARTER, x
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
    ; ---- write the line, left to right; the code itself runs right to left,
    ; so it is laid down backwards from its closing jmp ------------------------
    ldy #NW_ENDJ
    sty z:K_ADR
    stz z:K_CNT
@gen:
    .a16
    CK_TEXEL
    sta z:K_A1
    CK_TEXEL
    pha                         ; the right pixel's
    sec
    sbc z:K_A1
    clc
    adc #((1 << 8) + 1)         ; (dv + 1) * 256 + du + 1
    bit #$FCFC
    bne @two
    sta z:K_T
    xba
    asl a
    asl a
    ora z:K_T
    and #15
    tax
    lda z:K_PAIR
    beq @two
    lda a:ck_pair_banks, x
    and #$00FF
    beq @two
    ; ---- neighbours: one read ------------------------------------------------
    sta z:K_BK
    pla
    tya
    sec
    sbc #NW_SHORT
    tay
    lda z:K_A1
    clc
    adc #((127 << 8) + 128)     ; less 128 rows and columns: $8080, a bank up
    sta a:1, y
    sep #$20
    .a8
    lda #$BF                    ; lda long,x
    sta a:0, y
    lda z:K_BK
    adc #$FF                    ; C = the sum reached the sheet's own bank
    sta a:3, y
    lda #$48                    ; pha
    sta a:4, y
    rep #$20
    .a16
    bra @next
@two:
    .a16
    ; ---- two reads: the low-nibble copy, the high-nibble copy ----------------
    tya
    sec
    sbc #NW_BLK
    tay
    lda z:K_A1
    clc
    adc #((127 << 8) + 128)
    sta a:1, y
    sep #$20
    .a8
    lda #$BF
    sta a:0, y
    lda z:K_BNK
    adc #$FF
    sta a:3, y
    rep #$20
    .a16
    pla
    clc
    adc #((127 << 8) + 128)
    sta a:5, y
    sep #$20
    .a8
    lda #$1F                    ; ora long,x
    sta a:4, y
    lda z:K_BNK
    adc #0
    sta a:7, y
    lda #$48
    sta a:8, y
    rep #$20
    .a16
@next:
    .a16
    inc z:K_CNT
    lda z:K_CNT
    bit #3
    bne :+
    lsr a
    tax
    sty z:K_ADR, x              ; a tile column done
:   lda z:K_CNT
    cmp z:K_N
    beq :+
    jmp @gen
:
    ; ---- the first line's middle texel ----------------------------------------
    ldx #K_EU
    jsr ck_top
    lda z:K_X
    sta z:K_RU
    lda z:K_CEN
    and #$00FF
    clc
    adc z:K_X + 2
    sta z:K_RU + 2
    ldx #K_EV
    jsr ck_top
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
    ldx #14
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
    dex
    dex
    bpl @line
    lda z:K_HWP
    clc
    adc z:K_BND
    tax
    lda f:nw_hw_bin, x        ; the band's half width, tiles
    and #$00FF
    bne :+
    jmp ck_bnext
:   sta z:K_W
    asl a
    sta z:K_LFT
    lda z:K_COL
    sec
    sbc z:K_W
    sta z:K_L
    stz z:K_RN
    lda z:K_HID
    beq @whole
    ; ---- the post's columns split the band: left of them, then right ---------
    lda z:K_BND
    asl a
    tax
    lda f:nw_hid_bin + 1, x
    and #$00FF
    sta z:K_RL
    lda z:K_L
    clc
    adc z:K_LFT                 ; one past the band's last column
    sec
    sbc z:K_RL
    beq :+
    bcc :+
    sta z:K_RN                  ; something shows on the right
:   lda f:nw_hid_bin + 0, x
    and #$00FF
    sec
    sbc z:K_L                   ; columns left of the post
    beq @noleft
    bcc @noleft
    cmp z:K_LFT
    bcs @whole                  ; (the post is not in this band)
    sta z:K_LFT
    bra @whole
@noleft:
    .a16
    jmp ck_next
@whole:
    .a16
    lda z:K_TMP
    beq ck_piece
    lda z:K_BND
    asl a
    clc
    adc z:K_TMP
    tax
    lda a:0, x
    clc
    adc z:K_L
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
    lda #NW_BACK
    sta a:1, x
    sep #$20
    .a8
    lda #$4C                    ; jmp NW_BACK over the next block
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
    adc #(NW_WIN - 1)         ; the first line's last byte...
    sta z:K_SS
    lda z:K_W
    asl a
    asl a
    clc
    adc #NW_ROWB
    sta a:NW_STEP             ; ...and on to the next, past what was pushed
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
    lda z:K_SS
    sec
    sbc a:NW_STEP
    tcs
    clc
    ldy #14
    jmp ES_I_NW_ROW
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
    .i16
    lda z:K_RN
    beq ck_bnext
    sta z:K_LFT
    stz z:K_RN
    lda z:K_RL
    sta z:K_L
    jmp ck_piece
ck_bnext:
    .a16
    .i16
    inc z:K_BND
    lda z:K_BND
    cmp z:K_BE
    bcs :+
    jmp ck_band
:   rts

; --- ck_addr: tile column A -> where the code that draws everything left of it
; starts ---------------------------------------------------------------------
ck_addr:
    .a16
    .i16
    asl a
    tax
    lda z:K_ADR, x
    rts

; the neighbour sheets by (dv + 1) * 4 + du + 1, 0 = none; the generator's PAIRS
ck_pair_banks:
    .byte NW_PAIR_BANK + 7, NW_PAIR_BANK + 3, NW_PAIR_BANK + 6, 0
    .byte NW_PAIR_BANK + 2, 0, NW_PAIR_BANK + 0, 0
    .byte NW_PAIR_BANK + 5, NW_PAIR_BANK + 1, NW_PAIR_BANK + 4, 0
    .byte 0, 0, 0, 0

; --- ck_top: K_X = (X) times the first line's place: 1/2 - 96, or 1/2 - 80 for
; the moon ------------------------------------------------------------------
ck_top:
    .a16
    .i16
    jsr ck_scale
    jsr ck_half
    lda z:K_MOON
    beq @rts
    lda z:0, x
    sta z:K_T
    lda z:2, x
    ldy #4
:   asl z:K_T
    rol a
    dey
    bne :-
    sta z:K_T + 2
    lda z:K_X
    clc
    adc z:K_T
    sta z:K_X
    lda z:K_X + 2
    adc z:K_T + 2
    sta z:K_X + 2
@rts:
    .a16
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
; order, each with the palette the light gives that place; the rest are blank.
; X = the cell (a word index into the light's table), Y = its place in BW-RAM,
; DB = BW-RAM's bank
ck_map:
    .a16
    .i16
    phb
    lda a:ES_I_NW_JOB + JB_MBASE
    sta z:K_TIL
    lda a:ES_I_NW_JOB + JB_LO
    sta z:K_LO
    lda a:ES_I_NW_JOB + JB_HI
    sta z:K_HI
    lda z:K_PIC
    clc
    adc #NW_MAP_OFS
    tay
    stz z:K_BND
    SF_SET_DB ES_B_NW_PIC0_BANK
    ldx #0
@maprow:
    .a16
    phx
    txa
    clc
    adc #64
    sta z:K_T                   ; the row's end
    lda z:K_BND
    cmp z:K_HI
    bcc :+
    plx                         ; below the last row that shows
    lda z:K_T
    jsr @blanks
    jmp @rowend
:   lda z:K_HWP
    clc
    adc z:K_BND
    tax
    lda f:nw_hw_bin, x
    and #$00FF
    sta z:K_W
    lda 1, s
    clc
    adc #(NW_HUB_COL * 2)
    sec
    sbc z:K_W
    sec
    sbc z:K_W
    sta z:K_L                   ; the first covered cell...
    lda z:K_W
    asl a
    asl a
    clc
    adc z:K_L
    sta z:K_LFT                 ; ...and the end of them
    lda z:K_BND
    cmp z:K_LO
    bcs :+
    lda z:K_W                   ; above the first: blank, its tiles counted
    asl a
    adc z:K_TIL
    sta z:K_TIL
    plx
    lda z:K_T
    jsr @blanks
    jmp @rowend
:   lda z:K_MOON
    beq :+
    lda z:K_T
    sta z:K_RL                  ; no post before the moon
    sta z:K_RN
    bra @cells
:   lda z:K_BND
    asl a
    tax
    lda f:nw_hid_bin + 0, x
    jsr @hid
    sta z:K_RL
    lda f:nw_hid_bin + 1, x
    jsr @hid
    sta z:K_RN
@cells:
    .a16
    plx
    lda z:K_L
    jsr @blanks
    lda z:K_RL
    cmp z:K_LFT
    bcs @one                    ; no post in this row's part
    jsr @tiles
    lda z:K_RN
    cmp z:K_LFT
    bcc :+
    lda z:K_LFT
:   jsr @blanks
@one:
    .a16
    lda z:K_LFT
    jsr @tiles
    lda z:K_T
    jsr @blanks
@rowend:
    .a16
    inc z:K_BND
    lda z:K_BND
    cmp #NW_WBANDS
    bcs :+
    jmp @maprow
:
    plb
    rts
; a post column (0-24, low byte of A) -> its cell in this row
@hid:
    .a16
    and #$00FF
    asl a
    clc
    adc z:K_T
    sec
    sbc #(64 - (NW_HUB_COL - 12) * 2)
    rts
; blank cells up to A
@blanks:
    .a16
    sta z:K_X
    lda #NW_BLANK_TILE
    bra :++
:   sta a:0, y
    iny
    iny
    inx
    inx
:   cpx z:K_X
    bcc :--
    rts
; tiles up to A
@tiles:
    .a16
    sta z:K_X
    bra @tcmp
@tile:
    .a16
    lda f:nw_light_bin, x
    phx
    ldx z:K_MOON
    beq :+
    lda 1, s
    tax
    lda f:nw_light_bin + NW_LIGHT_MOON, x
:   plx
    ora z:K_TIL
    sta a:0, y
    inc z:K_TIL
    iny
    iny
    inx
    inx
@tcmp:
    .a16
    cpx z:K_X
    bcc @tile
    rts
