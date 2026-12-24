; =============================================================================
; gsu_rom2m - does a 2 MB SuperFX image reach every byte, from both chips?
; =============================================================================
; Four words of each of 63 banks, through five ways: the 65816 at $01-$3F:$8000 and at
; $40-$5F (the same bytes in line), a GP-DMA from ROM to WRAM (channel 1), and the GSU's
; GETB through both windows. What each has to be is in bank 0 (r2m_want). A line of
; text a way; green: all of it. Red: the line says which bank came wrong first.
; For a console: no buttons, nothing is written but the cart's RAM.
.p816
.smart
.define SF_HDR_TITLE "SUPERFX 2MB PROOF"
SF_HDR_TITLE_SET = 1
.include "engine_state_globals.inc"
.include "header.inc"
.include "init.inc"
.segment "CODE"
NMI_STUB:
    rti
NMI:
    rti

DP_PTR   = ES_R2M_DP + 0            ; 3 B: what is read
DP_BANK  = ES_R2M_DP + 4            ; u16: 0 .. R2M_BANKS - 1
DP_AT    = ES_R2M_DP + 6            ; u16: which of the four, x 2
DP_WANT  = ES_R2M_DP + 8            ; u16: offset into r2m_want
DP_BAD   = ES_R2M_DP + 10           ; u16 x 5: 0, or the first wrong bank + $8000
DP_WAY   = ES_R2M_DP + 20           ; u16: which way, x 2
DP_T     = ES_R2M_DP + 22
WAYS     = 5
OUT      = ES_G_R2M_OUT_LONG
.assert ES_R_R2M_FILL_T0_BANK = R2M_FIRST && ES_R_R2M_FILL_CHUNKS = R2M_BANKS, error, "the fill lies in other banks than its words say"

.include "rom2m.inc"
.include "read.inc"
.ifdef R2M_USB
.include "save.asm"
.endif

MAIN:
    .a16
    .i16
.ifdef R2M_USB
    jsr save_begin
.endif
    lda #0
    ldx #(WAYS * 2 - 2)
:   sta z:DP_BAD, x
    dex
    dex
    bpl :-
    jsr gsu_reads
    ldx #0
@way:
    .a16
    stx z:DP_WAY
    jsr check
    ldx z:DP_WAY
    inx
    inx
    cpx #(WAYS * 2)
    bcc @way
.ifdef R2M_USB
    jsr save_block
.endif
    jmp show

; every word of one way against r2m_want. Clobbers A X Y.
check:
    .a16
    .i16
    stz z:DP_BANK
    stz z:DP_WANT
@bank:
    .a16
    stz z:DP_AT
@at:
    .a16
    ldx z:DP_WAY
    jsr (ways, x)                   ; -> A
    ldy z:DP_WANT
    cmp a:r2m_want, y
    beq @ok
.ifdef R2M_USB
    ldx z:DP_WAY
    ldy z:DP_BAD, x
    bne @ok
    sta f:GOT, x
.endif
    ldx z:DP_WAY
    lda z:DP_BAD, x
    bne @ok                         ; (the first one counts)
    lda z:DP_BANK
    clc
    adc #($8000 + R2M_FIRST)
    sta z:DP_BAD, x
@ok:
    .a16
    inc z:DP_WANT
    inc z:DP_WANT
    inc z:DP_AT
    inc z:DP_AT
    lda z:DP_AT
    cmp #8
    bcc @at
    inc z:DP_BANK
    lda z:DP_BANK
    cmp #R2M_BANKS
    bcc @bank
    rts
ways: .word cpu_lorom, cpu_line, by_dma, gsu_lorom, gsu_line

; DP_PTR = the word's place at $01-$3F:$8000
point:
    .a16
    ldx z:DP_AT
    lda a:r2m_at, x
    ora #$8000
    sta z:DP_PTR
    sep #$20
    .a8
    lda z:DP_BANK
    clc
    adc #R2M_FIRST
    sta z:DP_PTR + 2
    rep #$20
    .a16
    rts
cpu_lorom:
    .a16
    jsr point
    lda [DP_PTR]
    rts
cpu_line:                           ; $40 + bank / 2; an even bank is the lower half
    .a16
    jsr point
    sep #$20
    .a8
    lsr z:DP_PTR + 2
    lda z:DP_PTR + 2
    php
    clc
    adc #$40
    plp                             ; C: the bank was odd
    sta z:DP_PTR + 2
    rep #$20
    .a16
    bcs :+
    lda z:DP_PTR
    and #$7FFF
    sta z:DP_PTR
:   lda [DP_PTR]
    rts
by_dma:                             ; two bytes, as the game streams: ROM -> WMDATA
    .a16
    jsr point
    lda #ES_R2M_DMA
    sta a:$2181
    lda z:DP_PTR
    sta a:$4302 + ES_D_R2M_UP_CH * 16
    lda #2
    sta a:$4305 + ES_D_R2M_UP_CH * 16
    sep #$20
    .a8
    stz a:$2183
    lda z:DP_PTR + 2
    sta a:$4304 + ES_D_R2M_UP_CH * 16
    stz a:$4300 + ES_D_R2M_UP_CH * 16
    lda #$80                        ; WMDATA
    sta a:$4301 + ES_D_R2M_UP_CH * 16
    lda #(1 << ES_D_R2M_UP_CH)
    sta a:$420B
    rep #$20
    .a16
    lda f:ES_R2M_DMA_LONG
    rts
gsu_line:
    .a16
    ldx z:DP_WANT
    lda f:OUT + R2M_BANKS * 8, x
    rts
gsu_lorom:
    .a16
    ldx z:DP_WANT
    lda f:OUT, x
    rts

; The GSU's part. It has ROM and RAM to itself meanwhile, so the 65816 waits in WRAM.
gsu_reads:
    .a16
    .i16
    ldx #0
:   lda f:read_bin, x
    sta f:ES_G_R2M_IMG_LONG, x
    inx
    inx
    cpx #ES_G_R2M_IMG_SIZE
    bcc :-
    lda #0
    tax
:   sta f:OUT, x                    ; (nothing of an earlier run)
    inx
    inx
    cpx #ES_G_R2M_OUT_SIZE
    bcc :-
    ldx #0
    sep #$20
    .a8
:   lda a:stub, x
    sta f:ES_R2M_STUB_LONG, x
    inx
    cpx #(stub_end - stub)
    bcc :-
    lda #$80
    sta a:$3037                     ; CFGR: no interrupt
    stz a:$3039                     ; CLSR: 10.7 MHz, the slower of the two
    stz a:$3038
    lda #ES_G_R2M_IMG_BANK
    sta a:$3034                     ; PBR
    lda #$18
    sta a:$303A                     ; SCMR: RON, RAN
    rep #$20
    .a16
    lda #ES_G_R2M_OUT
    sta a:$3014                     ; R10
    jsl ES_R2M_STUB_LONG
    rts
stub:
    .a16
    lda #RD_START
    sta a:$301E                     ; R15: go
    ldx #0
:   lda a:$3030
    and #$0020                      ; SFR: running?
    beq :+
    dex                             ; (or it never answers)
    bne :-
:   sep #$20
    .a8
    stz a:$303A                     ; both chips' memory is ours again
    rep #$20
    .a16
    rtl
stub_end:
.assert stub_end - stub <= ES_R2M_STUB_SIZE, error, "the wait outgrew its claim"

; ---- the picture ------------------------------------------------------------------------
show:
    .a16
    .i16
    sep #$20
    .a8
    lda #$80
    sta a:$2115
    rep #$20
    .a16
    lda #ES_V_R2M_CHR
    sta a:$2116
    ldx #0
:   lda f:fill_t0 + R2M_FONT, x
    sta a:$2118
    inx
    inx
    cpx #R2M_FONT_SIZE
    bcc :-
    lda #ES_V_R2M_MAP
    sta a:$2116
    ldx #ES_V_R2M_MAP_WORDS
:   stz a:$2118
    dex
    bne :-
    ldy #.loword(s_title)
    lda #(ES_V_R2M_MAP + 4 * 32 + 3)
    jsr text
    ldx #0
    stz z:DP_T                      ; anything wrong?
@line:
    .a16
    stx z:DP_WAY
    txa                             ; a line every second row
    xba
    lsr a
    lsr a
    lsr a
    clc
    adc #(ES_V_R2M_MAP + 8 * 32 + 3)
    ldy a:names, x
    jsr text
    ldx z:DP_WAY
    lda z:DP_BAD, x
    ora z:DP_T
    sta z:DP_T
    lda z:DP_BAD, x
    beq @fine
    ldy #.loword(s_bad)
    jsr say
    ldx z:DP_WAY
    lda z:DP_BAD, x
    lsr a
    lsr a
    lsr a
    lsr a
    jsr digit
    ldx z:DP_WAY
    lda z:DP_BAD, x
    jsr digit
    bra @next
@fine:
    .a16
    ldy #.loword(s_ok)
    jsr say
@next:
    .a16
    ldx z:DP_WAY
    inx
    inx
    cpx #(WAYS * 2)
    bcc @line
    ldy #.loword(s_pass)
    lda z:DP_T
    beq :+
    ldy #.loword(s_fail)
:   lda #(ES_V_R2M_MAP + 20 * 32 + 3)
    jsr text
    sep #$20
    .a8
    stz a:$2121
    ldx #.loword(green)
    lda z:DP_T + 1
    beq :+
    ldx #.loword(red)
:   lda a:0, x
    sta a:$2122
    lda a:1, x
    sta a:$2122
    ldx #0
:   lda a:inks, x
    sta a:$2122
    inx
    cpx #6
    bcc :-
    stz a:$2105
    lda #ES_V_R2M_MAP_SC_BASE
    sta a:$2107
    lda #ES_V_R2M_CHR_NBA
    sta a:$210B
    lda #1
    sta a:$212C
    lda #$0F
    sta a:$2100
:   bra :-

; A = a VRAM word address, Y = a string, 0 at its end; `say` goes on where the last ended
text:
    .a16
    sta a:$2116
say:
    .a16
    .i16
:   lda a:0, y
    and #$00FF
    beq :+
    sec
    sbc #32
    sta a:$2118
    iny
    bra :-
:   rts
digit:
    .a16
    and #15
    cmp #10
    bcc :+
    adc #6
:   clc
    adc #16
    sta a:$2118
    rts

names:   .word .loword(n0), .loword(n1), .loword(n2), .loword(n3), .loword(n4)
n0:      .asciiz "65816 $01-$3F "
n1:      .asciiz "65816 $40-$5F "
n2:      .asciiz "DMA TO WRAM   "
n3:      .asciiz "GSU $01-$3F   "
n4:      .asciiz "GSU $40-$5F   "
s_ok:    .asciiz "OK"
s_bad:   .asciiz "WRONG AT $"
s_title: .asciiz "SUPERFX IMAGE OF 2 MB"
s_pass:  .asciiz "ALL PASS"
s_fail:  .asciiz "FAILED"
green:   .word (12 << 5) | (6 << 10)
red:     .word 20
inks:    .word $7FFF, $7FFF, $7FFF
read_bin:
    .incbin "read.bin"
    .res ES_G_R2M_IMG_SIZE - (* - read_bin), 0

.repeat ES_R_R2M_FILL_CHUNKS, PI
.segment .sprintf("BANK%d", ES_R_R2M_FILL_T0_BANK + PI)
.ident(.sprintf("fill_t%d", PI)):
    .incbin "rom2m_fill.bin", PI * 32768, 32768
.assert ^.ident(.sprintf("fill_t%d", PI)) = .ident(.sprintf("ES_R_R2M_FILL_T%d_BANK", PI)), error, "fill chunk bank drifted"
.endrepeat
