; =============================================================================
; sa1d_rz.asm — the rotozoom kernel both CPUs run, and the SA-1 jobs
; =============================================================================
; See feature.toml. Top-level (global symbols): the kernel's iram/dp blocks
; and the bitmaps are global claims.
;
; THE KERNEL BLOCK. 48 bytes addressed through D, so the same machine code
; runs on either CPU with D pointing at that CPU's own block.
K_ANG  = 0      ; u16  in : the angle, 0-255 (256 = a full turn)
K_ENG  = 2      ; u16  in : 0 = the S-CPU runs rz_setup, else the SA-1
K_ROWS = 4      ; u16  in : rows rz_rows draws this call
K_OUT  = 6      ; u24  in/out: the next row's first byte in BW-RAM ($40-bank)
K_RU   = 10     ; u16  the next row's texture u, 8.8
K_RV   = 12     ; u16  ... v, 8.8
K_DUX  = 14     ; s16  u step per bitmap BYTE (two pixels), 8.8
K_DVX  = 16     ; s16  v step per byte
K_DUY  = 18     ; s16  u step per row
K_DVY  = 20     ; s16  v step per row
K_UF   = 22     ; u8   the running u fraction
K_VF   = 23     ; u8   the running v fraction
K_IX   = 24     ; u16  the running texel index: lo = u int, hi = v int (0-127)
K_S    = 26     ; s16  sin(angle)
K_C    = 28     ; s16  cos(angle)
K_SC   = 30     ; u16  the scale, 8.8
K_T    = 32     ; u16  scratch
K_MA   = 34     ; u16  rz_mul (S-CPU path) operands, product and sign
K_MB   = 36
K_P0   = 38
K_P1   = 40
K_SGN  = 42
K_SIZE = 44
.assert K_SIZE <= ES_I_SA1D_K_SIZE, error, "kernel block outgrew its iram claim"
.assert K_SIZE <= ES_SA1D_KC_SIZE, error, "kernel block outgrew its dp claim"

RZ_ROW_BYTES = 64               ; 128 px at 4 bit
RZ_ROWS      = 128
RZ_CU        = 128 << 8         ; the texture point at the bitmap's centre
RZ_CV        = 64 << 8
RZ_SCALE0    = $140             ; scale = 1.25 + sin(3 * angle) / 4

; --- rz_mul: A = (A * Y) >> 8, signed 16 x 16, bits 8..23 of the product ----
; CONTRACT rz_mul
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A, Y = signed 16-bit factors; D = a kernel block (K_ENG picks
;             the multiplier)
;   out:      A = the product's bits 8-23
;   clobbers: A, X, N, Z, C, V; the block's K_MA..K_SGN
;   assumes:  K_ENG != 0 only when running ON THE SA-1 (its maths unit is an
;             SA-1-side port; the S-CPU would read open bus)
;   tail:     rts
rz_mul:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "rz_mul"
    ldx z:K_ENG
    beq @cpu
    sep #$20
    .a8
    stz a:$2250                 ; MCNT: signed multiply
    rep #$20
    .a16
    sta a:$2251                 ; MA
    sty a:$2253                 ; MB — the $2254 write starts it
    nop                         ; 5 SA-1 cycles to the result
    nop
    nop
    lda a:$2307                 ; MR bits 8-23
    rts
@cpu:
    .a16
    sta z:K_MA
    sty z:K_MB
    stz z:K_SGN
    lda z:K_MA
    bpl :+
    eor #$FFFF
    inc a
    sta z:K_MA
    inc z:K_SGN
:   lda z:K_MB
    bpl :+
    eor #$FFFF
    inc a
    sta z:K_MB
    lda z:K_SGN
    eor #1
    sta z:K_SGN
:   stz z:K_P0
    stz z:K_P1
    ldx #16
@bit:
    .a16
    asl z:K_P0
    rol z:K_P1
    asl z:K_MB
    bcc @skip
    lda z:K_P0
    clc
    adc z:K_MA
    sta z:K_P0
    bcc @skip
    inc z:K_P1
@skip:
    .a16
    dex
    bne @bit
    lda z:K_SGN
    beq @pos
    lda z:K_P0
    eor #$FFFF
    clc
    adc #1
    sta z:K_P0
    lda z:K_P1
    eor #$FFFF
    adc #0
    sta z:K_P1
@pos:
    .a16
    lda z:K_P0 + 1              ; bytes 1-2 of the 32-bit product
    rts

; --- rz_setup: the per-image matrix and the first row's texture point ------
; CONTRACT rz_setup
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       D = a kernel block; K_ANG, K_ENG
;   out:      K_DUX/K_DVX/K_DUY/K_DVY/K_RU/K_RV for the angle — rotation by
;             angle, scale 1.25 + sin(3 * angle) / 4, centred on (128, 64)
;   clobbers: A, X, Y, N, Z, C, V; K_S/K_C/K_SC/K_T and rz_mul's scratch
;   assumes:  the sine table is in I-RAM (sa1d_init_job ran)
;   tail:     rts
rz_setup:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "rz_setup"
    lda z:K_ANG
    and #255
    asl a
    tax
    lda a:ES_I_SA1D_SIN, x
    sta z:K_S
    lda z:K_ANG
    clc
    adc #64
    and #255
    asl a
    tax
    lda a:ES_I_SA1D_SIN, x
    sta z:K_C
    lda z:K_ANG                 ; scale = $140 + sin(3a) >> 2 (arithmetic)
    asl a
    clc
    adc z:K_ANG
    and #255
    asl a
    tax
    lda a:ES_I_SA1D_SIN, x
    cmp #$8000
    ror a
    cmp #$8000
    ror a
    clc
    adc #RZ_SCALE0
    sta z:K_SC
    ldy z:K_C
    jsr rz_mul                  ; scale * cos
    sta z:K_DVY
    asl a
    sta z:K_DUX
    lda z:K_SC
    ldy z:K_S
    jsr rz_mul                  ; scale * sin
    sta z:K_T
    asl a
    sta z:K_DVX
    lda #0
    sec
    sbc z:K_T
    sta z:K_DUY
    ; RU = CU - 32 * DUX - 64 * DUY, RV likewise (16-bit wrap is the torus)
    lda z:K_DUY
    asl a
    clc
    adc z:K_DUX
    asl a
    asl a
    asl a
    asl a
    asl a
    sta z:K_T
    lda #RZ_CU
    sec
    sbc z:K_T
    sta z:K_RU
    lda z:K_DVY
    asl a
    clc
    adc z:K_DVX
    asl a
    asl a
    asl a
    asl a
    asl a
    sta z:K_T
    lda #RZ_CV
    sec
    sbc z:K_T
    sta z:K_RV
    rts

; --- rz_rows: draw K_ROWS rows of the bitmap --------------------------------
; CONTRACT rz_rows
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       D = a kernel block set up by rz_setup; K_ROWS >= 1; K_OUT
;   out:      K_ROWS rows of 64 packed bytes written at K_OUT; K_OUT, K_RU,
;             K_RV advanced past them (the next call continues the image)
;   clobbers: A, X, Y, N, Z, C, V; K_UF/K_VF/K_IX; K_ROWS reaches 0
;   assumes:  the bitmap row never crosses a bank ($40-bank, 8 KiB aligned)
;   tail:     rts
rz_rows:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "rz_rows"
@row:
    .a16
    sep #$20
    .a8
    lda z:K_RU
    sta z:K_UF
    lda z:K_RU + 1
    sta z:K_IX
    lda z:K_RV
    sta z:K_VF
    lda z:K_RV + 1
    and #$7F
    sta z:K_IX + 1
    ldy #0
@pix:
    .a8
    ldx z:K_IX                  ; v * 256 + u, < $8000
    lda f:sa1d_tex_bin, x
    sta [<K_OUT], y
    lda z:K_UF
    clc
    adc z:K_DUX
    sta z:K_UF
    lda z:K_IX
    adc z:K_DUX + 1
    sta z:K_IX
    lda z:K_VF
    clc
    adc z:K_DVX
    sta z:K_VF
    lda z:K_IX + 1
    adc z:K_DVX + 1
    and #$7F                    ; the texture is 128 texels tall
    sta z:K_IX + 1
    iny
    cpy #RZ_ROW_BYTES
    bne @pix
    rep #$20
    .a16
    lda z:K_RU
    clc
    adc z:K_DUY
    sta z:K_RU
    lda z:K_RV
    clc
    adc z:K_DVY
    sta z:K_RV
    lda z:K_OUT
    clc
    adc #RZ_ROW_BYTES
    sta z:K_OUT
    dec z:K_ROWS
    bne @row
    rts
rz_rows_end:
RZ_ROWS_BYTES = rz_rows_end - rz_rows
.assert RZ_ROWS_BYTES <= ES_I_SA1D_CODE_SIZE, error, "rz_rows outgrew its I-RAM copy"

; =============================================================================
; SA-1 jobs (sa1_call targets: entry A16 I16 DB=0, any D; must restore D)
; =============================================================================

; --- sa1d_init_job: sine table into I-RAM by DMA; arm character conversion -
; CONTRACT sa1d_init_job
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      ES_I_SA1D_SIN = the ROM table; ES_I_SA1D_CODE = a copy of
;             rz_rows (position-independent: relative branches only, and its
;             one long read names the texture by its full address); DCNT in
;             conversion type 1
;   clobbers: A, X, N, Z
;   assumes:  RUNS ON THE SA-1 (an sa1_call target)
;   tail:     rts
sa1d_init_job:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sa1d_init_job"
    ldx #sa1d_sin_desc
    jsr sa1x_dma_rom_iram
    ldx #sa1d_code_desc         ; rz_rows itself, so the SA-1 fetches the
    jsr sa1x_dma_rom_iram       ;   kernel's opcodes from I-RAM, not ROM
    jsr sa1x_cc1_arm
    rts

; --- sa1d_job: one whole image, on the SA-1 ---------------------------------
; CONTRACT sa1d_job
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       the I-RAM block sa1d_k: K_ANG, K_ENG != 0, K_ROWS = 128, K_OUT
;   out:      the 128-row bitmap at K_OUT
;   clobbers: A, X, Y, N, Z, C, V
;   assumes:  RUNS ON THE SA-1 (an sa1_call target). D restored on exit
;   tail:     rts
sa1d_job:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sa1d_job"
    phd
    lda #ES_I_SA1D_K            ; REG-LINT: ok — D moves into SA-1 I-RAM
    tcd                         ;   ($3700): no hardware register lives there
    jsr rz_setup
    jsr ES_I_SA1D_CODE          ; rz_rows, running from I-RAM: an opcode
    pld                         ;   fetch there never waits on the S-CPU's
    rts                         ;   ROM accesses (docs/notes/sa1.md §6)

.pushseg
.segment "RODATA"
sa1d_sin_desc:                  ; sa1x_dma_rom_iram's descriptor
    .faraddr sa1d_sin_bin
    .word ES_I_SA1D_SIN_OFS
    .word ES_I_SA1D_SIN_SIZE
sa1d_code_desc:
    .faraddr rz_rows
    .word ES_I_SA1D_CODE_OFS
    .word RZ_ROWS_BYTES
.popseg
