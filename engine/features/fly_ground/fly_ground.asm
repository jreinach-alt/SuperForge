; =============================================================================
; fly_ground.asm - the stream that keeps a Mode 7 ring filled (tools/alpenglow/way.py)
; =============================================================================
; One packet a picture: a byte, how many chunks; each chunk VMAIN, B-bus address (+ $80: words), VRAM word
; address, how many bytes, the bytes. $FF: it goes on where the next bank begins. Packet P may
; run once picture P is on screen and has to have run before P + 1 is.
FG_AT    = ES_FG_CTL + 0            ; u24 the next packet
FG_DONE  = ES_FG_CTL + 4            ; u16 packets that have run
FG_UNTIL = ES_FG_CTL + 6            ; u16 ... and how many may have: the picture being drawn
FG_LATE  = ES_FG_CTL + 8            ; u16 VBlanks that could not catch up
FG_NEXT  = $FF
FG_MOST  = 2                        ; packets a VBlank

; CONTRACT fg_arm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       X = the stream's address in its bank, A = the bank
;   out:      nothing has run, nothing may
;   clobbers: A, N, Z
;   tail:     rts
fg_arm:
    .a16
    .i16
    stx z:FG_AT
    sta z:FG_AT + 2
    stz z:FG_DONE
    stz z:FG_UNTIL
    stz z:FG_LATE
    rts

; CONTRACT fg_between
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      up to FG_MOST packets are in VRAM
;   clobbers: A, X, Y, N, Z, C, VMAIN, VMADD, fly_world's channel
;   assumes:  the NMI hook, a VBlank between two pictures, as fw_between
;   tail:     rts
fg_between:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "fg_between"
    ldx z:FG_DONE
    cpx z:FG_UNTIL
    bcs @out
    jsr fg_packet
    ldx z:FG_DONE
    cpx z:FG_UNTIL
    bcs @out
    jsr fg_packet
    ldx z:FG_DONE
    cpx z:FG_UNTIL
    bcs @out
    ldx z:FG_LATE
    inx
    stx z:FG_LATE
@out:
    .a8
    rts

; --- fg_packet: the next one. A8 I16. Clobbers A, X, Y. ------------------------------
fg_packet:
    .a8
    .i16
    ldy #0
    lda [FG_AT], y
    cmp #FG_NEXT
    bne :+
    inc z:FG_AT + 2                 ; the next bank, from its beginning
    ldx #ES_R_WAY_00_ADDR
    stx z:FG_AT
    lda [FG_AT], y
:   iny
    ; WIDTH-RISK: X counts chunks in 16 bits, A8 gives the low byte: the high one is cleared first
    xba
    lda #0
    xba
    tax
    beq @end
    lda z:FG_AT + 2
    sta a:FW_DREG + 4
@chunk:
    .a8
    lda [FG_AT], y
    sta a:$2115                     ; VMAIN: along a row, down a column, or tiles in the high bytes
    iny
    lda [FG_AT], y
    asl a                           ; bit 7: both bytes of a word, the panorama's
    pha
    lda #0
    rol a
    sta a:FW_DREG + 0               ; CHANNEL-LINT: ok — fly_world's channel: one register or two, one byte each
    pla
    lsr a
    sta a:FW_DREG + 1               ; CHANNEL-LINT: ok — VMDATAL or VMDATAH, as the packet says
    iny
    rep #$20
    .a16
    lda [FG_AT], y
    sta a:$2116
    iny
    iny
    lda [FG_AT], y
    sta a:FW_DREG + 5
    iny
    iny
    pha
    tya
    clc
    adc z:FG_AT
    sta a:FW_DREG + 2
    tya
    clc
    adc 1, s
    tay
    pla
    sep #$20
    .a8
    lda #(1 << ES_D_FW_UP_CH)
    sta a:$420B
    dex
    bne @chunk
@end:
    .a8
    rep #$20
    .a16
    tya
    clc
    adc z:FG_AT
    sta z:FG_AT
    inc z:FG_DONE
    sep #$20
    .a8
    rts
