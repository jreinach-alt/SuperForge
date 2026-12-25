; SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
; The chip's registers, detection and cart header (docs/SPEC_REGS.md).
SFX_CTRL   = $7000
SFX_STATUS = $7001
SFX_ERROR  = $7002
SFX_LIST   = $7004
SFX_MULA   = $7010
SFX_MULB   = $7012
SFX_MULR   = $7014
SFX_PERF   = $7020
SFX_ID     = $70F0
SFX_PROBE  = $70F4

SFX_GO     = $01
SFX_ABORT  = $02
SFX_RESET  = $80
SFX_BUSY   = $01

; Chip clocks to wait after ABORT, after RESET, or after first reading any error, before the 65816 writes cart RAM: a write of
; the chip's may still be on its way (SPEC_GP section 7, with the number's derivation).
SFX_ABORT_WAIT = 256

; Waits that long. A8, I16; clobbers X. A turn is over 96 chip clocks from any memory.
.macro SFX_AFTER_ABORT
    .local turn
    ldx #SFX_ABORT_WAIT / 96 + 1
turn:
    dex
    bne turn
.endmacro
SFX_ERR    = $40

; 21 characters of name, then the vectors: SFX_HEADER "NAME", nmi, irq, reset, stub
.macro SFX_HEADER name, nmi, irq, reset, stub
    .segment "HEADER"
    .byte "SF"                      ; maker
    .byte "SFXD"                    ; game code
    .res 7, 0
    .byte $07                       ; expansion RAM: 128 KB mapped
    .byte 0
    .byte $53                       ; sub-type: our chip
    .assert .strlen(name) = 21, error, "the name is 21 characters"
    .byte name
    .byte $20                       ; LoROM, slow
    .byte $F4                       ; a chip of its own + RAM, no battery ($F5: with one)
    .byte $0D                       ; ROM size, patched by the image builder
    .byte $00                       ; no plain SRAM
    .byte $01, $33, $00             ; USA, extended header, version
    .word $FFFF, $0000              ; complement, checksum: patched
    .segment "VECTORS"
    .word 0, 0, stub, stub, stub, nmi, 0, irq
    .word 0, 0, stub, 0, stub, stub, reset, stub
    .segment "CODE"
.endmacro

; Z set when the chip answers. Nothing is written but PROBE. A8.
.macro SFX_DETECT
    .local no, out
    lda a:SFX_ID
    cmp #'S'
    bne no
    lda a:SFX_ID+1
    cmp #'F'
    bne no
    lda a:SFX_ID+2
    cmp #'X'
    bne no
    lda #$5A
    sta a:SFX_PROBE
    lda a:SFX_PROBE
    cmp #$A5
    bne no
    lda #$C3
    sta a:SFX_PROBE
    lda a:SFX_PROBE
    cmp #$3C
    bra out
no: lda #1                          ; Z clear
out:
.endmacro
