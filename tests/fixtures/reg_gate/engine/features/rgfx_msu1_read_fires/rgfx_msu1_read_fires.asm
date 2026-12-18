; reg-gate fixture (FIRES): undeclared MSU-1 data-port reads, four spellings.
.p816
RGFX_PEEK = $2001
rgfx_msu1_read_fires_peek:
    sep #$20
    .a8
    lda a:$2001                 ; L7: the data port
    lda a:RGFX_PEEK             ; L8: by alias
    lda f:$002000 + 1           ; L9: long bank-0 form, folded offset
    ldx #0
    lda a:$2000, x              ; L11: indexed from status — reaches $2001
    lda a:$2002                 ; ID byte: moves nothing, stays open
    rts
