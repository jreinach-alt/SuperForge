; reg-gate fixture (SILENT): every MSU-1 write, data-port read and data-port
; DMA source rides the MSU1 claim.
.p816
RGFX_MSU_DATA = $2001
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
    lda a:$2000                 ; status
    lda a:$2001                 ; a data byte
    lda a:RGFX_MSU_DATA
    rep #$10
    .i16
    ldx #$2001                  ; a DMA source
    rts
