; reg-gate fixture (FIRES): an undeclared MSU-1 volume write.
.p816
rgfx_msu1_fires_poke:
    sep #$20
    .a8
    lda #$40
    sta $2006                   ; MSU-1 volume — no MSU1 claim here
    rts
