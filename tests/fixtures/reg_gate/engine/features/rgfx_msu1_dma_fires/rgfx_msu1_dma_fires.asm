; reg-gate fixture (FIRES): a rogue DMA sourced at the MSU-1 data port.
.p816
RGFX_ROGUE_REGS = $4300 + ES_D_RGFX_ROGUE_CH * 16
rgfx_msu1_dma_fires_go:
    rep #$10
    .i16
    ldx #$2001                  ; L7: A1T = the data port, by literal
    stx a:RGFX_ROGUE_REGS + 2
    ldx #ES_H_FMV_VQ_SRC        ; L9: A1T = another claim's port source
    stx a:RGFX_ROGUE_REGS + 2
    rts
