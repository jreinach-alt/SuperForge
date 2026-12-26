; Bank-mapping probe: for every CPU bank (except $7E/$7F) read the 4-byte
; window marker at bank:$F000 and store it at $7F:0000 + bank*4.
.p816
.smart
.segment "CODE"
reset:
    sei
    clc
    xce
    jml go
go:
    rep #$30
    .a16
    .i16
    lda #$0000
    tcd
    ldx #$1FFF
    txs
    lda #$F000
    sta $00
    stz $02
    ldx #$0000
loop:
    .a8
    sep #$20
    .a8
    lda $02
    cmp #$7E
    bcc doit
    cmp #$80
    bcc skip
doit:
    .a8
    rep #$20
    .a16
    ldy #$0000
    lda [$00],y
    sta f:$7F0000,x
    ldy #$0002
    lda [$00],y
    sta f:$7F0002,x
skip:
    .a8
    rep #$20
    .a16
    inx
    inx
    inx
    inx
    sep #$20
    .a8
    inc $02
    bne loop
    rep #$20
    .a16
    lda #$4F44
    sta f:$7F0800
    lda #$454E
    sta f:$7F0802
    stp
