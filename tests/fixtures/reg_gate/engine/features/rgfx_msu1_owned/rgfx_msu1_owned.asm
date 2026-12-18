; reg-gate fixture (SILENT): every MSU-1 write rides the MSU1 claim.
.p816
rgfx_msu1_owned_play:
    sep #$20
    .a8
    stz $2007                   ; control: stop
    lda #1
    sta $2004                   ; track lo
    stz $2005                   ; track hi — opens the track
    lda #$FF
    sta $2006                   ; volume
    lda #$03
    sta $2007                   ; play + repeat
    rts
