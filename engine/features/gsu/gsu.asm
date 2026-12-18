; =============================================================================
; gsu.asm — SuperFX (GSU-2) runtime: canvas layer, start, collect + band copy
; =============================================================================
; See feature.toml for the bus hand-off and the forced-blank band. Included
; inside the scene's scope (its VRAM claims are scene-scoped symbols).
;
; GSU I/O ports ($3000-$34FF) are granted by the gsu_ram claim (no_literals
; io_allowed); during GO only SFR ($3030), SCMR ($303A) and VCR are reachable
; from the 65816 — every other write is ignored by the chip (fullsnes "GSU
; I/O Map"), so nothing below touches them while GSU_BUSY is set.

GSU_CTL_BUSY    = ES_GSU_CTL + 0    ; u8: a job is (or was) running
GSU_CTL_CLSR    = ES_GSU_CTL + 1    ; u8: 0 = 10.74 MHz, 1 = 21.48 MHz
GSU_CTL_SHOWN   = ES_GSU_CTL + 2    ; u16: frames copied to VRAM, ever
GSU_CTL_WTICK   = ES_GSU_CTL + 4    ; u16: VBlanks in the current fps window
GSU_CTL_WSHOWN  = ES_GSU_CTL + 6    ; u16: frames copied in the window
GSU_CTL_FPS     = ES_GSU_CTL + 8    ; u16: frames copied in the last window
GSU_CTL_BAND    = ES_GSU_CTL + 10   ; u16: the scanline the last band copy
                                    ; ended on (OPVCT, read after the DMA)

GSU_FPS_WINDOW  = 60                ; VBlanks per fps window (1 s on NTSC)
GSU_SCMR_RAN    = $08               ; SCMR: Game Pak RAM to the GSU
GSU_SFR_GO      = $20               ; SFR low byte: GO
GSU_CFGR_IRQOFF = $80               ; CFGR: STOP raises no 65816 IRQ (MS0 = 0)
GSU_BLANK_TILE  = ES_G_GSU_CANVAS_BUF_BYTES / 32  ; the tile after the canvas tiles
GSU_CANVAS_LINE = 72                ; first display line of the canvas: below
                                    ; the band's measured end (docs/gsu.md)
GSU_CANVAS_VOFS = (256 - GSU_CANVAS_LINE) & $FF

GSU_REGS = $4300 + ES_D_GSU_COPY_CH * 16

; --- gsu_arm: the GSU's static registers + the BG1 canvas layer ------------
; CONTRACT gsu_arm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      CFGR (IRQ masked), CLSR (from GSU_CTL_CLSR), PBR = the RAM
;             bank, SCBR = the canvas; BG1 map = the PLOT column order
;             (rows 16..31 -> the blank tile), the blank tile zeroed,
;             BG1SC / BG12NBA / BG1HOFS / BG1VOFS
;   clobbers: A, X, Y, N, Z, C
;   assumes:  scene enter: forced blank, NMI masked, GSU stopped
;   tail:     rts
gsu_arm:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "gsu_arm"
    sep #$20
    .a8
    lda #GSU_CFGR_IRQOFF
    sta a:$3037                     ; CFGR
    lda z:GSU_CTL_CLSR
    sta a:$3039                     ; CLSR
    lda #ES_G_GSU_CANVAS_BANK
    sta a:$3034                     ; PBR: programs run from Game Pak RAM
    lda #ES_G_GSU_CANVAS_SCBR0
    sta a:$3038                     ; SCBR
    lda #ES_G_GSU_CANVAS_SCMR
    sta a:$303A                     ; SCMR: shape, RAN = RON = 0
    lda #$80
    sta a:$2115                     ; VMAIN: +1 word after the high byte
    ; ---- the blank tile (16 words) ----------------------------------------
    rep #$20
    .a16
    lda #(ES_V_GSU_CHR + GSU_BLANK_TILE * 16)
    sta a:$2116
    ldx #16
@zt:
    stz a:$2118
    dex
    bne @zt
    ; ---- the map: (col c, row r) = c * COL_TILES + r, r < COL_TILES -------
    lda #ES_V_GSU_MAP
    sta a:$2116
    ldy #0                          ; row
@row:
    ldx #0                          ; column
@cell:
    cpy #ES_G_GSU_CANVAS_COL_TILES
    bcs @blank
    txa
    asl a
    asl a
    asl a
    asl a                           ; c x 16 = c x COL_TILES (asserted below)
    sta z:GSU_CTL_BAND             ; scratch: the first band copy overwrites it
    tya
    clc
    adc z:GSU_CTL_BAND
    bra @put
@blank:
    lda #GSU_BLANK_TILE
@put:
    sta a:$2118
    inx
    cpx #32
    bne @cell
    iny
    cpy #32
    bne @row
    ; ---- BG1 registers ------------------------------------------------------
    sep #$20
    .a8
    lda #ES_V_GSU_MAP_SC_BASE
    sta a:$2107                     ; BG1SC
    lda #ES_V_GSU_CHR_NBA
    sta a:$210B                     ; BG12NBA: BG1 = the canvas
    stz a:$210D                     ; BG1HOFS (write-twice)
    stz a:$210D
    lda #GSU_CANVAS_VOFS
    sta a:$210E                     ; BG1VOFS: canvas row 0 at line 72
    stz a:$210E
    rep #$20
    .a16
    rts
.assert ES_G_GSU_CANVAS_COL_TILES = 16, error, "gsu_arm's map loop assumes a 128-high canvas"

; --- gsu_run_sync: run one job to STOP (scene enter only) ------------------
; CONTRACT gsu_run_sync
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       X = the job's program counter (a GSU_* label)
;   out:      the job ran to STOP; RAN cleared (the RAM is the 65816's)
;   clobbers: A, N, Z
;   assumes:  gsu_arm ran; NMI masked (it polls, it does not wait)
;   tail:     rts
gsu_run_sync:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "gsu_run_sync"
    sep #$20
    .a8
    lda #(ES_G_GSU_CANVAS_SCMR | GSU_SCMR_RAN)
    sta a:$303A
    stx a:$301E                     ; R15; the high byte ($301F) sets GO
@wait:
    lda a:$3030
    and #GSU_SFR_GO
    bne @wait
    lda #ES_G_GSU_CANVAS_SCMR
    sta a:$303A                     ; RAN = 0
    rep #$20
    .a16
    rts

; --- gsu_start: start a job (NMI hook, after gsu_nmi_collect) ---------------
; CONTRACT gsu_start
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   in:       X = the job's program counter
;   out:      GO set, GSU_CTL_BUSY = 1, the clock from GSU_CTL_CLSR
;   clobbers: A, N, Z
;   assumes:  the GSU is stopped (GSU_CTL_BUSY = 0) — writes to its other
;             registers are ignored while GO = 1; the job's parameters are
;             already in Game Pak RAM
;   tail:     rts
gsu_start:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "gsu_start"
    lda z:GSU_CTL_CLSR
    sta a:$3039                     ; CLSR (L/R toggles it live)
    lda #ES_G_GSU_CANVAS_SCBR0
    sta a:$3038
    lda #(ES_G_GSU_CANVAS_SCMR | GSU_SCMR_RAN)
    sta a:$303A
    stx a:$301E                     ; GO
    lda #1
    sta z:GSU_CTL_BUSY
    rts

; --- gsu_nmi_collect: a finished job -> VRAM, inside the forced-blank band --
; CONTRACT gsu_nmi_collect
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      C = 1: the job had STOPped and its bitmap was copied (the
;             display is forced blank until the hook calls sm_blank_release);
;             C = 0: nothing copied (idle, or still running — the old
;             picture stays). The fps window advanced
;   clobbers: A, X, N, Z, C, VMAIN, VMADD, DMA channel ES_D_GSU_COPY_CH
;   assumes:  FIRST thing in sm_nmi_hook (the band must start in VBlank)
;   tail:     rts
gsu_nmi_collect:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "gsu_nmi_collect"
    rep #$20
    .a16
    inc z:GSU_CTL_WTICK
    lda z:GSU_CTL_WTICK
    cmp #GSU_FPS_WINDOW
    bcc @win
    stz z:GSU_CTL_WTICK
    lda z:GSU_CTL_WSHOWN
    sta z:GSU_CTL_FPS
    stz z:GSU_CTL_WSHOWN
@win:
    .a16
    sep #$20
    .a8
    lda z:GSU_CTL_BUSY
    beq @none
    lda a:$3030
    and #GSU_SFR_GO
    bne @none                       ; still drawing: keep the old picture
    stz z:GSU_CTL_BUSY
    lda #ES_G_GSU_CANVAS_SCMR
    sta a:$303A                     ; RAN = 0: the RAM is the 65816's
    jsr sm_blank_force              ; the band starts here, in VBlank
    lda #$80
    sta a:$2115
    rep #$20
    .a16
    lda #ES_V_GSU_CHR
    sta a:$2116
    ldx #ES_G_GSU_CANVAS
    stx a:GSU_REGS + 2              ; A1T
    ldx #ES_G_GSU_CANVAS_BUF_BYTES
    stx a:GSU_REGS + 5              ; DAS (single-shot: armed per copy)
    sep #$20
    .a8
    lda #ES_G_GSU_CANVAS_BANK
    sta a:GSU_REGS + 4              ; A1B
    lda #ES_D_GSU_COPY_DMAP
    sta a:GSU_REGS + 0
    lda #ES_D_GSU_COPY_BBAD
    sta a:GSU_REGS + 1
    lda #(1 << ES_D_GSU_COPY_CH)
    sta a:$420B                     ; 16 KB: the CPU halts ~96 lines
    ; the band's real end, for the record (docs/gsu.md, tests): latch the
    ; counters and read OPVCT low then high
    lda a:$213F                     ; reset the OPVCT read flip-flop
    lda a:$2137                     ; SLHV: latch H/V
    lda a:$213D
    sta z:GSU_CTL_BAND
    lda a:$213D
    and #1
    sta z:GSU_CTL_BAND + 1
    rep #$20
    .a16
    inc z:GSU_CTL_SHOWN
    inc z:GSU_CTL_WSHOWN
    sep #$20
    .a8
    sec
    rts
@none:
    .a8
    clc
    rts

; --- gsu_copy_now: the bitmap -> VRAM once (scene enter) --------------------
; CONTRACT gsu_copy_now
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the canvas CHR in VRAM equals the bitmap in Game Pak RAM
;   clobbers: A, X, N, Z, VMAIN, VMADD, DMA channel ES_D_GSU_COPY_CH
;   assumes:  forced blank, GSU stopped, RAN = 0
;   tail:     rts
gsu_copy_now:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "gsu_copy_now"
    sep #$20
    .a8
    lda #$80
    sta a:$2115
    rep #$20
    .a16
    lda #ES_V_GSU_CHR
    sta a:$2116
    ldx #ES_G_GSU_CANVAS
    stx a:GSU_REGS + 2
    ldx #ES_G_GSU_CANVAS_BUF_BYTES
    stx a:GSU_REGS + 5
    sep #$20
    .a8
    lda #ES_G_GSU_CANVAS_BANK
    sta a:GSU_REGS + 4
    lda #ES_D_GSU_COPY_DMAP
    sta a:GSU_REGS + 0
    lda #ES_D_GSU_COPY_BBAD
    sta a:GSU_REGS + 1
    lda #(1 << ES_D_GSU_COPY_CH)
    sta a:$420B
    rep #$20
    .a16
    rts
