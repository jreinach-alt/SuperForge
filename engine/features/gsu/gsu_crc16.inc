; =============================================================================
; gsu_crc16.inc — the GSU canvases' self-check CRC, shared by `gsu` (the BG
; canvas) and `gsu_obj` (the sprite atlas)
; =============================================================================
; CRC-16/XMODEM (poly $1021, init 0), table-driven. Each canvas feature keeps
; its own running-CRC word and its own copy of the table (the two features
; never share a scene: both own the GSU), and expands these two macros. One
; definition, so the two self-checks cannot drift apart, and the tests'
; Python CRC is one implementation for both.

; WIDTH-RISK: entry A8 I16 with the byte in A; exit A8 I16. Toggles only the
; A width (rep/sep #$20) around the table index; X is the 16-bit index.
; `crc` is the DP word holding the running CRC, `tab` the table's label.
.macro GSU_CRC16_BYTE crc, tab
    eor z:crc + 1                   ; the index: byte ^ crc_hi
    rep #$20
    .a16
    and #$00FF
    asl a
    tax
    sep #$20
    .a8
    lda z:crc                       ; crc = (crc << 8) ^ table[index]
    eor f:tab + 1, x
    sta z:crc + 1
    lda f:tab, x
    sta z:crc
.endmacro

; The 256-word table, built by the assembler (no hand-typed constants). Emit
; it after the caller's own label, in the caller's data segment.
.macro GSU_CRC16_TABLE
    .local poly, c
    poly = (1 << 12) | (1 << 5) | 1
    c .set 0
    .repeat 256, I
        c .set I << 8
        .repeat 8
            .if c & (1 << 15)
                c .set ((c << 1) ^ poly) & ((1 << 16) - 1)
            .else
                c .set (c << 1) & ((1 << 16) - 1)
            .endif
        .endrepeat
        .word c
    .endrepeat
.endmacro
