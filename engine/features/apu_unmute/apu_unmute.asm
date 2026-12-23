; =============================================================================
; apu_unmute.asm - take the S-DSP off mute through the sound CPU's boot loader
; =============================================================================
; Why: feature.toml. How: the boot ROM (IPL) stores any block the S-CPU sends
; at any address below $FFC0, so a two-byte block at $00F2 is one DSP write:
; byte 0 lands on DSPADDR ($F2), byte 1 on DSPDATA ($F3). The protocol is
; fullsnes' "SNES APU Main CPU Communication Port" and its IPL disassembly:
;
;   ready   $2140/$2141 read $AA/$BB
;   block   $2142/3 = address, $2141 = 1, $2140 = kick; wait for the echo.
;           The first kick is $CC. A later one must exceed the last index by
;           at least 2 and not be 0: after a two-byte block, 3.
;   byte n  $2141 = the byte, $2140 = n; wait for the echo
;   jump    as a block, with $2141 = 0. To $FFC0, the loader's own first
;           instruction (documented practice): it starts again, "ready".
;
; Every port write is 8 bits wide: fullsnes warns that a 16-bit write to
; $2140 can corrupt $2143.
;
; Every wait is bounded. The first echo that does not come ends the routine:
; a console whose sound CPU is dead plays the film silent, it does not hang.

APU_KICK_FIRST = $CC
APU_KICK_NEXT  = 3

; --- apu_unmute: volumes 0, then FLG = $A0 -------------------------------------
; CONTRACT apu_unmute
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      C = 0: the DSP is off mute with every volume at 0, and the sound
;             CPU is back in its boot loader. C = 1: it did not answer in
;             time (a quarter to half a second), and nothing more was sent
;   clobbers: A, X, Y, N, Z, C
;   assumes:  once, from MAIN's boot block, NMI and IRQ off (an interrupted
;             transfer may miss an echo), the sound CPU still in its loader
;   tail:     rts
apu_unmute:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "apu_unmute"
    sep #$20
    .a8
    jsr apu_ready
    bcs @done
    ldx #0
@write:                             ; one DSP register a turn
    .a8
    lda #$F2
    sta a:$2142
    stz a:$2143
    lda #1
    sta a:$2141
    lda #APU_KICK_FIRST
    cpx #0
    beq :+
    lda #APU_KICK_NEXT
:   jsr apu_say
    bcs @done
    lda f:apu_dsp, x
    sta a:$2141
    lda #0
    jsr apu_say                     ; -> $F2, the register's number
    bcs @done
    lda f:apu_dsp + 1, x
    sta a:$2141
    lda #1
    jsr apu_say                     ; -> $F3, its value
    bcs @done
    inx
    inx
    cpx #APU_DSP_BYTES
    bcc @write
    lda #$C0                        ; jump to $FFC0: the loader, from its top
    sta a:$2142
    lda #$FF
    sta a:$2143
    stz a:$2141
    lda #APU_KICK_NEXT
    jsr apu_say
    bcs @done
    jsr apu_ready
@done:
    .a8
    rep #$20                        ; C is kept
    .a16
    rts

; Silence first, sound path second: FLG is last, so nothing the volumes held
; at power-on is ever heard.
apu_dsp:
    .byte $0C, 0                    ; MVOLL
    .byte $1C, 0                    ; MVOLR
    .byte $2C, 0                    ; EVOLL
    .byte $3C, 0                    ; EVOLR
    .byte $6C, $A0                  ; FLG: b7 voices in reset, b5 echo writes
APU_DSP_BYTES = * - apu_dsp         ;   off, b6 = 0 the amplifier NOT muted

; --- apu_say: A to $2140, then its echo ----------------------------------------
; In: A8/I16, DB=0. Out: C = 0 echoed, C = 1 timed out. Clobbers Y; A, X kept.
apu_say:
    .a8
    .i16
    sta a:$2140
    ldy #0                          ; 65,536 looks, about a quarter second
@look:
    .a8
    cmp a:$2140
    beq @echoed
    dey
    bne @look
    sec
    rts
@echoed:
    .a8
    clc
    rts

; --- apu_ready: the loader's $AA/$BB -------------------------------------------
; In: A8/I16, DB=0. Out: C = 0 ready, C = 1 timed out. Clobbers A, Y; X kept.
apu_ready:
    .a8
    .i16
    ldy #0
@look:
    .a8
    lda a:$2140
    cmp #$AA
    bne @not
    lda a:$2141
    cmp #$BB
    beq @ready
@not:
    .a8
    dey
    bne @look
    sec
    rts
@ready:
    .a8
    clc
    rts
