; =============================================================================
; newspace.asm — the extra 2 MB of the ExHiROM map, read on the console
; =============================================================================
; Linked with the committed config (vendor/rom/exhirom_6m.cfg) and finished
; by the two post-link steps (tools/exhirom_post.py, then
; tools/fix_checksum.py), so it boots the way a game does: the RESET vector
; is fetched from bank $00, which is the ROM0 MIRROR, and its first long jump
; lands in the code bank at $80.
;
; Three 16-byte blobs sit in the new region at its first byte (window 32,
; file $400000, CPU $40:0000), its middle (window 48, file $500000, CPU
; $50:0000) and its last 16 bytes (window 31, file $5FFFF0, CPU $1F:FFF0 —
; and $5F:FFF0, the same bytes through the 64 KB bank). The program copies
; each one into work RAM twice, by the CPU (long reads) and by GP-DMA (the
; window's bank as A1B), plus a ROM0 table read with DB = 0 (bank $00: the
; mirror), and writes "DONE". tests/test_exhirom.py compares every copy
; with the file.
;
; $7F:0000 + 16 * k, k = 0..3: CPU reads of FIRST, MIDDLE, LAST ($1F), LAST ($5F)
; $7F:0040 + 16 * k, k = 0..3: the same four by DMA
; $7F:0080: ROMTAB read with DB = 0; $7F:0100: "DONE"
.p816
.smart

.define SF_HDR_TITLE "SUPERFORGE XSPACE"
SF_HDR_TITLE_SET = 1
.import SF_LD_MAP_MODE
SF_HDR_MAP_MODE = SF_LD_MAP_MODE
.include "header.inc"

LAST_HI = $5FFFF0                       ; window 31's tail, through bank $5F

.segment "BANK32"
FIRST:  .byte "XS FIRST $400000"
.segment "BANK48"
MIDDLE: .byte "XS MIDDL $500000"
.segment "BANK31"
        .res $8000 - 16, $EE
LAST:   .byte "XS LAST! $5FFFF0"

.segment "RODATA"
ROMTAB: .byte "ROM0 VIA BANK 00"

.segment "CODE"
NMI_STUB:
NMI:
    rti

RESET:
    sei
    clc
    xce
    jml go                              ; bank $00 (the mirror) -> $80
go:
    rep #$30
    .a16
    .i16
    ldx #$1FFF
    txs
    lda #$0000
    tcd
    ldx #$0000
@cpu:
    .a16
    .i16
    lda f:FIRST, x
    sta f:$7F0000, x
    lda f:MIDDLE, x
    sta f:$7F0010, x
    lda f:LAST, x
    sta f:$7F0020, x
    lda f:LAST_HI, x
    sta f:$7F0030, x
    lda a:ROMTAB, x                     ; DB = 0: bank $00, the ROM0 mirror
    sta f:$7F0080, x
    inx
    inx
    cpx #16
    bcc @cpu

    sep #$20
    .a8
    lda #$00
    sta a:$4300                         ; DMAP: A -> B, one register
    lda #$80
    sta a:$4301                         ; BBAD: WMDATA
    ldy #$0000
@dma:
    .a8
    .i16
    tya
    asl
    asl
    asl
    asl
    clc
    adc #$40
    sta a:$2181                         ; WMADD = $7F:0040 + 16 * k
    stz a:$2182
    lda #$01
    sta a:$2183
    rep #$20
    .a16
    tya
    asl
    tax
    lda f:src_lo, x
    sta a:$4302                         ; A1T
    lda #16
    sta a:$4305                         ; DAS, re-armed per transfer
    sep #$20
    .a8
    lda f:src_bank, x
    sta a:$4304                         ; A1B
    lda #$01
    sta a:$420B                         ; MDMAEN
    iny
    cpy #4
    bcc @dma

    rep #$20
    .a16
    lda #$4F44                          ; "DO"
    sta f:$7F0100
    lda #$454E                          ; "NE"
    sta f:$7F0102
    stp

; the four DMA sources: word address, then the bank (a word apart)
src_lo:
    .word .loword(FIRST), .loword(MIDDLE), .loword(LAST), .loword(LAST_HI)
src_bank:
    .word ^FIRST, ^MIDDLE, ^LAST, ^LAST_HI
