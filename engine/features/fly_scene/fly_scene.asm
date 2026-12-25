; =============================================================================
; fly_scene.asm - the 65816 side of the scene renderer (see feature.toml)
; =============================================================================
; Needs ag_data.inc (tools/alpenglow/build.py), scene.inc (tools/gsu/asm.py)
; and, from the game, FS_HAZE_BANK, FS_HAZE_OFF, FS_HAZE_BLACK.
;
; THE GAME'S SIDE:
;   tick:  jsr fs_begin FIRST. C = 1: a picture just went up; write the next
;          input block (ES_FS_STAGE: FI_*) and FS_SHIFT / FS_PANX / FS_HAZE
;          / FS_BARS, then jsr fs_go; work; jsr fs_draw. C = 0: just work
;   NMI:   jsr fs_nmi first
;   IRQ:   the vector is fs_irq; FS_NMITIMEN is the NMITIMEN value to run with

; ---- a slot ----------------------------------------------------------------
FS_IAB   = FI_ROWS * 8              ; [top, ptr][FS_SPAN rows, ptr][rest, ptr] 0
FS_ICD   = FS_IAB + 10
FS_IMODE = FS_ICD + 10              ; [top, sky][1, floor] 0
FS_ITM   = FS_IMODE + 6             ; TM and TS: [bar, off][top - bar, sky][FS_NEARS, floor][FS_SPAN less those, floor][rest, floor][1, off] 0
FS_NEARS = 12                       ; the floor's first lines, an entry of their own
FS_ICOL  = FS_ITM + 20              ; [bar, black][top - bar - 2, off][7 haze rows, ptr][the 8th, longer the more it leans, ptr][the others, ptr][rest, off][1, black] 0
FS_REGS  = FS_ICOL + 24             ; M7X M7Y, a recorded picture?, how far its sky lies behind ICOL, the panorama's HOFS, VOFS (its first column's), CGWSEL
FS_IBG   = FS_REGS + 14             ; BG1's two scrolls: [to the floor, the panorama's][1, the floor's] 0
FS_OPT   = FS_IBG + 12              ; a word a column behind the first: how far down it shows
FS_ISKY  = FS_OPT + 64              ; a recorded picture's sky, instead of ICOL: [bar, black][FS_SKYS rows, ptr][rest, the last one][1, black] 0
FS_SKYS  = 96
FS_IWIN  = FS_ISKY + 14             ; the window: [to the floor, none][FS_EDGES lines, left and right][1, none] 0
FS_EDGES = 26                       ; lines the land's slanted edge can take
FS_RISES = 9                        ; ... and above its middle, at most (scene_ref.py, RISES)
FS_COLS  = 32
FS_OPT_ON = (1 << 14) | (1 << 13)   ; the offset is for BG2 and BG1
FS_SLOT  = ES_FS_SLOTS_SIZE / 2
FS_SPAN  = 96
; FS_OPT_MAP, the game's: the VRAM word of four rows of a tilemap that BG3 has and nobody shows
; FS_FOOT, the game's: lines the floor is seen later than its matrix begins; the far country's foot stands there
FS_ALL   = FS_BOTV - FS_SEAM        ; floor lines at level flight
.assert FS_IWIN + 4 + FS_EDGES * 2 + 4 <= FS_SLOT, error, "fly_scene: a slot outgrew its claim"
.assert FS_ALL - FS_TILT > FS_SPAN && FS_ALL + FS_TILT <= FI_ROWS, error, "fly_scene: the horizon's reach does not fit the tables"
.assert FI_BYTES <= ES_FS_STAGE_SIZE && ES_FS_STAGE_SIZE = ES_G_FS_IN_SIZE, error, "fly_scene: the input block and its claims disagree"
.assert FSJ_ORG = ES_G_FS_IMG && FSJ_SIZE <= ES_G_FS_IMG_SIZE && FSJ_SIZE <= ES_R_FS_BIN_SIZE, error, "scene.gsu does not fit its claims"
FS_S      = ES_FS_SLOTS_LONG
FS_CART   = ES_G_FS_IMG_BANK << 16
FS_REPEAT = 1 << 7
FS_SKY_MODE = 2                     ; Mode 2: BG1 (sky) < sun, moon < BG2 (ranges), each column at a height of its own
FS_SKY_TM = $13
FS_TAPE_MODE = 1                    ; ... and Mode 1 for a recorded picture: BG1 (rock) in front of BG2, the sky is the backdrop
FS_TAPE_FAR = 80
FS_TAPE_LOW = 16
FS_FLOOR_MODE = 7
FS_FLOOR_TM = $11
FS_VBL    = 225                     ; VBlank's first line
FS_QUIET  = 60                      ; the last line a copy may start on beside HDMA
.assert FS_QUIET + 4 < FS_SEAM - FS_TILT - 2, error, "fly_scene: a copy could meet the floor's HDMA"

; ---- control ----------------------------------------------------------------
FS_STATE = ES_FS_CTL + 0            ; u8 1: the draw job has been started
FS_AGE   = ES_FS_CTL + 1            ; u8 VBlanks since the last picture went up
FS_FLIP  = ES_FS_CTL + 2            ; u8 1: the band copied one, 2: the tick has it
FS_PART2 = ES_FS_CTL + 3            ; u8 KB still to copy, in the upper bar
FS_LIVE  = ES_FS_CTL + 4            ; u8 the slot on screen
FS_ROWSN = ES_FS_CTL + 5            ; u8 1: the next slot's rows wait in the cart
FS_SHIFT = ES_FS_CTL + 6            ; s16 lines the horizon is down
FS_PANX  = ES_FS_CTL + 8            ; u16 the panorama's scroll
FS_HAZE  = ES_FS_CTL + 10           ; u16 this hour's haze table
FS_SLOTP = ES_FS_CTL + 12           ; u16 the slot being built
FS_N     = ES_FS_CTL + 14           ; u16 its floor lines
FS_AIMU  = ES_FS_CTL + 16           ; s16 the aim point, quarter camera px: right
FS_AIMD  = ES_FS_CTL + 18           ; s16 ahead
FS_HALT  = ES_FS_CTL + 20           ; u16 non-zero: never start the GSU
FS_ERR   = ES_FS_CTL + 22           ; u16 1: a job did not stop
FS_SHOWN = ES_FS_CTL + 24           ; u16 pictures shown, ever
FS_LATE  = ES_FS_CTL + 26           ; u16 bands that found the picture unfinished
FS_BAND  = ES_FS_CTL + 28           ; u16 bands that began too late to copy
FS_TAPED = ES_FS_CTL + 32           ; u8 not 0: the picture on screen is a recorded one (the game's fs_nmi_wait writes it). Not behind a
                                    ;   pointer: FS_XPS + 2 is written with 16 bits, and that cleared it before every step of the hour
FS_END2  = ES_FS_CTL + 34           ; u16 ... and the one in the upper bar
FS_BARS  = ES_FS_CTL + 36           ; u16 lines the black bars have closed in, above and below
FS_VLINE = ES_FS_CTL + 38           ; u16 the line the band's copy begins on (fs_band_at)
FS_VID   = ES_FS_CTL + 40           ; u16 1: a recorded picture on BG1 instead of the floor
FS_VOFS  = ES_FS_CTL + 42           ; u16 ... its map's scroll
FS_XN    = ES_FS_CTL + 44           ; u16 more copies for this picture's band, x 8: FS_XQ
FS_XPAL  = ES_FS_CTL + 46           ; u16 1: and 64 colours for the floor's place, from FS_XPS
FS_XPS   = ES_FS_CTL + 60           ; u24 where they are (4 bytes: the bank goes in with 16 bits)
FS_XPI   = ES_FS_CTL + 66           ; u24 and 32 more behind them (0: none; 4 bytes, as above)
FS_DONE  = ES_FS_CTL + 70           ; u16 KB x 1024 the band did copy: the upper bar goes on there
FS_SKY   = ES_FS_CTL + 64           ; u16 the sky's table of a recorded picture, in FS_HAZE_BANK
FS_SUB   = ES_FS_CTL + 48           ; u16 not 0: TS over the floor << 8 | TS over the sky. Sprites of OBJ palettes
                                    ;   4-7 are then ADDED to what is behind them; FS_HAZE has to be one made for it
FS_XQ    = ES_FS_XQ_LONG            ; 6 x: from (3 B, 0), bytes, to (VRAM word)
FS_VBYTES = ES_G_FS_CANVAS          ; in the cart: colours and bytes of the recorded picture; what
FS_VMAP   = ES_G_FS_CANVAS + FI_VMAP            ;   the GSU makes of them (scene.gsu, `video`)
FS_VTILES = ES_G_FS_CANVAS + FI_VTILES
FS_VON    = ES_G_FS_TILES + FI_VON
FS_VMAP_B = 1 << 10
FS_ROLL  = ES_FS_CTL + 50           ; u16 the panorama leans: its first column's height, 8.8 px,
FS_ROLLS = ES_FS_CTL + 52           ; s16 and what each column has more
FS_FOR   = ES_FS_CTL + 54           ; scratch
FS_RISE  = ES_FS_CTL + 56           ; u16 lines the floor begins higher than its middle, because it leans
FS_TOP   = ES_FS_CTL + 58           ; u16 the line its matrix begins on
FS_HELD  = ES_FS_CTL + 30           ; u16 pictures not shown because a tile was missing

FS_NMITIMEN = (1 << 7) | (1 << 5) | 1       ; NMI, V-timer IRQ, auto-joypad
FS_RAN     = $08                    ; SCMR: the RAM is the GSU's
FS_GOBIT   = $20                    ; SFR low: GO
FS_SCMR    = ES_G_FS_CANVAS_SCMR
FS_PART1   = 7                      ; KB the band copies before the NMI
FS_WM_IN   = $80                    ; DMAP: B-bus -> A-bus, one register
FS_WMDATA  = $80                    ; BBAD: WMDATA
FS_OAMDATA = $04                    ; BBAD: OAMDATA
FS_DREG    = $4300 + ES_D_FS_COPY_CH * 16
; TICK: ok - a bound on a hung job, in VBlanks, not a pace.
FS_LIMIT_AGE = 40
.assert ((ES_SM_REARM_MASK >> ES_D_FS_COPY_CH) & 1) = 0, error, "fly_scene: the copy channel carries HDMA"

; WIDTH-RISK: entry A8 I16; exit A8 I16. A channel shadow's fixed half.
.macro FS_CHAN ch, dmap, bbad, dasb
    lda #dmap
    sta f:ES_SM_HDMA_LONG + ch * 16 + 0
    lda #bbad
    sta f:ES_SM_HDMA_LONG + ch * 16 + 1
    lda #ES_FS_SLOTS_BANK
    sta f:ES_SM_HDMA_LONG + ch * 16 + 4
    .ifnblank dasb
    lda #dasb
    sta f:ES_SM_HDMA_LONG + ch * 16 + 7
    .endif
.endmacro
; WIDTH-RISK: entry A8 I16; exit A8 I16. A PPU word port from a slot word.
.macro FS_PORT port, at
    lda f:FS_S + FS_REGS + at, x
    sta a:port
    lda f:FS_S + FS_REGS + at + 1, x
    sta a:port
.endmacro

; CONTRACT fs_arm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the program in Game Pak RAM, an empty canvas, both slots' fixed
;             bytes, the five channels' shadows, OBSEL, the V-timer's line, all
;             sprites hidden, the control words zero
;   clobbers: A, X, Y, N, Z, C
;   assumes:  scene enter: forced blank, NMI and IRQ masked; the caller sets
;             FS_HALT afterwards when the power rule says so
;   tail:     rts
fs_arm:
    rep #$20                        ; resync after the macro definitions
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fs_arm"
    ldx #(ES_FS_CTL_SIZE - 2)
:   stz z:ES_FS_CTL, x
    dex
    dex
    bpl :-
    lda #0
    ldx #(ES_FS_SLOTS_SIZE - 2)
:   sta f:FS_S, x
    dex
    dex
    bpl :-
    ldx #(ES_FS_STAGE_SIZE - 2)
:   sta f:ES_FS_STAGE_LONG, x
    dex
    dex
    bpl :-
    sep #$20
    .a8
    stz a:$3030                     ; SFR = 0: stopped, code cache empty
    stz a:$3031
    lda #$80
    sta a:$3037                     ; CFGR: no STOP interrupt, MS0 = 0
    lda #1
    sta a:$3039                     ; 21.48 MHz
    lda #ES_G_FS_CANVAS_BANK
    sta a:$3034                     ; PBR
    lda #ES_G_FS_CANVAS_SCBR0
    sta a:$3038
    lda #FS_SCMR
    sta a:$303A                     ; RAN = RON = 0
    lda #(ES_V_FS_CHR >> 13)
    sta a:$2101                     ; OBSEL: 8 / 16 px, name table 1 right behind 0
    rep #$20
    .a16
    lda #FS_BOTV
    jsr fs_band_at
    ldx #0
:   lda f:fs_bin, x
    sta f:FS_CART + FSJ_ORG, x
    inx
    inx
    cpx #ES_R_FS_BIN_SIZE           ; (what the game keeps behind the program too)
    bcc :-
    ldx #0
    lda #0
:   sta f:FS_CART + ES_G_FS_CANVAS, x
    inx
    inx
    cpx #ES_G_FS_CANVAS_BUF_BYTES
    bcc :-
    ldx #0
    jsr fs_fixed
    ldx #FS_SLOT
    jsr fs_fixed
    sep #$20
    .a8
    stz a:$2102
    stz a:$2103
    ldx #128
:   stz a:$2104
    lda #FI_HIDE
    sta a:$2104
    stz a:$2104
    stz a:$2104
    dex
    bne :-
    ldx #32
:   stz a:$2104
    dex
    bne :-
    FS_CHAN ES_H_FSAB_CH, ES_H_FSAB_DMAP, ES_H_FSAB_BBAD, ES_FS_SLOTS_BANK
    FS_CHAN ES_H_FSCD_CH, ES_H_FSCD_DMAP, ES_H_FSCD_BBAD, ES_FS_SLOTS_BANK
    FS_CHAN ES_H_BGM_CH, ES_H_BGM_DMAP, ES_H_BGM_BBAD
    FS_CHAN ES_H_TMI_CH, ES_H_TMI_DMAP, ES_H_TMI_BBAD
    FS_CHAN ES_H_FSCOL_CH, ES_H_FSCOL_DMAP, ES_H_FSCOL_BBAD, FS_HAZE_BANK
    FS_CHAN ES_H_FSBG_CH, ES_H_FSBG_DMAP, ES_H_FSBG_BBAD
    FS_CHAN ES_H_FSWIN_CH, ES_H_FSWIN_DMAP, ES_H_FSWIN_BBAD
    lda #2                          ; window 1 masks BG1 inside it ...
    sta a:$2123
    lda #1                          ; ... on both screens (the sky is BG1 too: over the floor there is no window)
    sta a:$212E
    sta a:$212F
    stz a:$2130                     ; CGWSEL: math with the fixed colour
    stz a:$211A                     ; M7SEL: the plane repeats
    rep #$20
    .a16
    rts

; CONTRACT fs_band_at
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = the first line below the picture: where the band's copy begins
;   clobbers: A, N, Z
;   assumes:  not while the beam is between the old line and the new one
;   tail:     rts
fs_band_at:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fs_band_at"
    sta z:FS_VLINE
    inc a                           ; VTIME: content line L is internal line L + 1
    sta a:$4209
    rts

; the bytes of slot X that no view changes. A16 I16. Clobbers A.
fs_fixed:
    .a16
    .i16
    txa
    clc
    adc #ES_FS_SLOTS
    sta f:FS_S + FS_IAB + 1, x
    sta f:FS_S + FS_IAB + 4, x
    adc #(FS_SPAN * 4)
    sta f:FS_S + FS_IAB + 7, x
    adc #((FI_ROWS - FS_SPAN) * 4)
    sta f:FS_S + FS_ICD + 1, x
    sta f:FS_S + FS_ICD + 4, x
    adc #(FS_SPAN * 4)
    sta f:FS_S + FS_ICD + 7, x
    lda #((FS_SKY_MODE << 8) | FS_SEAM)
    sta f:FS_S + FS_IMODE + 0, x
    lda #((FS_FLOOR_MODE << 8) | 1)
    sta f:FS_S + FS_IMODE + 2, x
    lda #0                          ; [bar, nothing, nothing]: fs_go has the counts and what TS is
    sta f:FS_S + FS_ITM + 0, x
    sta f:FS_S + FS_ITM + 2, x
    sta f:FS_S + FS_ITM + 16, x
    sta f:FS_S + FS_ITM + 18, x
    lda #FS_SKY_TM
    sta f:FS_S + FS_ITM + 4, x
    lda #((FS_FLOOR_TM << 8) | FS_NEARS)
    sta f:FS_S + FS_ITM + 6, x
    lda #0
    sta f:FS_S + FS_ITM + 8, x
    lda #FS_FLOOR_TM
    sta f:FS_S + FS_ITM + 10, x
    sta f:FS_S + FS_ITM + 13, x
    lda #1                          ; [1, the floor's scroll] 0
    sta f:FS_S + FS_IBG + 5, x
    lda #0
    sta f:FS_S + FS_IBG + 10, x
    lda #1                          ; [1, nothing, nothing]
    sta f:FS_S + FS_ITM + 15, x
    lda #FS_HAZE_BLACK
    sta f:FS_S + FS_ICOL + 1, x
    sta f:FS_S + FS_ICOL + 19, x
    lda #FS_HAZE_OFF
    sta f:FS_S + FS_ICOL + 4, x
    sta f:FS_S + FS_ICOL + 16, x
    lda #1                          ; no window: its left end is right of its right one
    sta f:FS_S + FS_IWIN + 1, x
    sta f:FS_S + FS_IWIN + 4 + FS_EDGES * 2 + 1, x
    sep #$20
    .a8
    sta f:FS_S + FS_IWIN + 4 + FS_EDGES * 2, x
    lda #0
    sta f:FS_S + FS_IWIN + 4 + FS_EDGES * 2 + 3, x
    lda #(FS_REPEAT | FS_SPAN)
    sta f:FS_S + FS_IAB + 3, x
    sta f:FS_S + FS_ICD + 3, x
    lda #(FS_REPEAT | 7)
    sta f:FS_S + FS_ICOL + 6, x
    lda #(FS_REPEAT | (FS_HAZE_ROWS - 8))
    sta f:FS_S + FS_ICOL + 12, x
    lda #1
    sta f:FS_S + FS_ICOL + 18, x
    rep #$20
    .a16
    rts

; CONTRACT fs_line
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      X = the scanline now
;   clobbers: A, N, Z
;   assumes:  no interrupt that reads the counters too can come in between
;   tail:     rts
fs_line:
    .a8
    .i16
    lda a:$213F
    lda a:$2137                     ; latch H/V
    lda a:$213D
    xba
    lda a:$213D
    and #1
    xba
    ; WIDTH-RISK: tax moves all 16 bits of C on purpose: B is line bit 8.
    tax
    rts

; CONTRACT fs_begin
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      C = 1: a picture went up in this VBlank; the rest of its tiles is
;             copied, the screen on again, the GSU idle: start the next one
;   clobbers: A, X, N, Z
;   assumes:  first thing in the tick
;   tail:     rts
fs_begin:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fs_begin"
    sep #$20
    .a8
    lda z:FS_FLIP
    cmp #2
    beq :+
    rep #$20
    .a16
    clc
    rts
:   .a8
    stz z:FS_FLIP
    lda z:FS_PART2
    beq @up
    jsr sm_blank_force              ; (still VBlank, or the upper bar)
@w:
    .a8
    jsr fs_line                     ; not across line 0; then every HDMA channel
    beq @w                          ;   is idle until the bar ends
    cpx #FS_QUIET
    bcs @w
    lda z:FS_PART2
    asl a
    asl a
    xba
    lda #0                          ; KB x 1024
    ; WIDTH-RISK: tax moves all 16 bits of C on purpose: B x 256.
    tax
    stx a:FS_DREG + 5
    rep #$20
    .a16
    lda z:FS_DONE
    lsr a
    clc
    adc #ES_V_FS_CHR
    sta a:$2116
    lda z:FS_DONE
    clc
    adc #ES_G_FS_TILES
    sta a:FS_DREG + 2
    sep #$20
    .a8
    lda #ES_G_FS_TILES_BANK
    sta a:FS_DREG + 4
    lda #ES_D_FS_COPY_DMAP
    sta a:FS_DREG + 0
    lda #ES_D_FS_COPY_BBAD
    sta a:FS_DREG + 1
    lda #$80
    sta a:$2115
    lda #(1 << ES_D_FS_COPY_CH)
    sta a:$420B
    jsr sm_blank_release
    jsr fs_line
    cpx z:FS_END2
    bcc @up
    stx z:FS_END2
@up:
    .a8
    rep #$20
    .a16
    sec
    rts

; CONTRACT fs_go
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the input block is in the cart, the view job runs; this view's
;             slot has its counts and scroll values
;   clobbers: A, X, Y, N, Z, C
;   assumes:  fs_begin said C = 1; the block and FS_SHIFT / PANX / HAZE written
;   tail:     rts
fs_go:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fs_go"
    lda z:FS_HALT
    ora z:FS_ERR
    beq :+
    rts
:   lda z:FS_ROLLS                  ; its lean, 2,048 x the tangent: 128 px to the side is so much / 16
    bpl :+
    eor #$FFFF
    inc a
:   clc
    adc #15
    .repeat 4
    lsr a
    .endrepeat
    cmp #(FS_RISES + 1)
    bcc :+
    lda #FS_RISES
:   sta z:FS_RISE
    sta f:ES_FS_STAGE_LONG + FI_RISE
    clc
    adc #FS_ALL
    sec
    sbc z:FS_SHIFT
    sta z:FS_N
    sta f:ES_FS_STAGE_LONG + FI_LINES
    lda z:FS_SHIFT
    sta f:ES_FS_STAGE_LONG + FI_SHIFT
    lda z:FS_LIVE
    and #1
    eor #1
    beq :+
    lda #FS_SLOT
:   sta z:FS_SLOTP
    sep #$20
    .a8
@w:
    .a8
    jsr fs_line
    beq @w
    cpx #FS_QUIET
    bcs @w
    lda #ES_FS_STAGE_BANK & 1
    sta a:$2183
    ldx #ES_FS_STAGE
    stx a:$2181                     ; WMADD
    ldx #ES_G_FS_IN
    stx a:FS_DREG + 2
    ldx #FI_BYTES
    stx a:FS_DREG + 5
    lda #ES_G_FS_IN_BANK
    sta a:FS_DREG + 4
    lda #FS_WM_IN
    sta a:FS_DREG + 0               ; CHANNEL-LINT: ok — B-bus to A-bus through WMDATA, which has no claimable name
    lda #FS_WMDATA
    sta a:FS_DREG + 1               ; CHANNEL-LINT: ok — as above
    lda #(1 << ES_D_FS_COPY_CH)
    sta a:$420B
    ldx #ES_G_FS_IN
    stx a:$3002                     ; R1
    lda #(FS_SCMR | FS_RAN)
    sta a:$303A
    ldx #FSJ_VIEW
    stx a:$301E                     ; R15: GO
    rep #$20
    .a16
    ; ---- meanwhile: this view's counts and scroll values ------------------------
    ldx z:FS_SLOTP
    lda f:ES_FS_STAGE_LONG + FI_CAMX
    sta f:FS_S + FS_REGS + 0, x
    sec
    sbc #128
    sta f:FS_S + FS_IBG + 6, x
    lda f:ES_FS_STAGE_LONG + FI_CAMY
    sta f:FS_S + FS_REGS + 2, x
    sec
    sbc #FS_PIVOT
    sec
    sbc z:FS_SHIFT
    sta f:FS_S + FS_IBG + 8, x
    lda z:FS_PANX
    sta f:FS_S + FS_REGS + 8, x
    sta f:FS_S + FS_IBG + 1, x
    jsr fs_lean
    jsr fs_edge
    lda z:FS_HAZE
    sta f:FS_S + FS_ICOL + 7, x
    adc #14
    sta f:FS_S + FS_ICOL + 10, x
    adc #2
    sta f:FS_S + FS_ICOL + 13, x
    sep #$20
    .a8
    lda z:FS_RISE
    inc a
    sta f:FS_S + FS_ICOL + 9, x
    lda #FS_SEAM
    clc
    adc z:FS_SHIFT
    sec
    sbc z:FS_RISE
    sta f:FS_S + FS_IAB, x
    sta f:FS_S + FS_ICD, x
    clc
    adc #FS_FOOT
    sta f:FS_S + FS_IMODE, x
    sta f:FS_S + FS_IBG, x
    sta f:FS_S + FS_IWIN, x
    sec
    sbc #FS_TOPV
    sec
    sbc z:FS_BARS
    sta f:FS_S + FS_ITM + 3, x
    sbc #(2 + FS_FOOT)              ; the haze planes settle over the lines before the floor
    sta f:FS_S + FS_ICOL + 3, x
    lda #FS_TOPV
    clc
    adc z:FS_BARS
    sta f:FS_S + FS_ITM + 0, x
    sta f:FS_S + FS_ICOL + 0, x
    lda #(FS_SPAN - FS_FOOT - FS_NEARS)     ; the lower bar's lines come off here: the rest may be few
    sec
    sbc z:FS_BARS
    sta f:FS_S + FS_ITM + 9, x
    lda z:FS_N
    sec
    sbc #FS_SPAN
    sta f:FS_S + FS_ITM + 12, x
    clc
    adc #(FS_SPAN - FS_HAZE_ROWS + 2)
    sec
    sbc z:FS_BARS
    sec
    sbc z:FS_RISE
    sta f:FS_S + FS_ICOL + 15, x
    lda f:FS_S + FS_ITM + 12, x
    ora #FS_REPEAT
    sta f:FS_S + FS_IAB + 6, x
    sta f:FS_S + FS_ICD + 6, x
    ; ---- the sub screen: what light is added to -------------------------------------------------
    lda z:FS_SUB
    sta f:FS_S + FS_ITM + 5, x
    lda z:FS_SUB + 1
    sta f:FS_S + FS_ITM + 8, x
    sta f:FS_S + FS_ITM + 11, x
    sta f:FS_S + FS_ITM + 14, x
    beq :+
    lda #2                          ; CGWSEL: math with the sub screen
:   sta f:FS_S + FS_REGS + 12, x
    rep #$20
    .a16
    ldy #FS_HAZE_OFF
    lda z:FS_SUB
    beq :+
    ldy #FS_HAZE_LIT
:   tya
    sta f:FS_S + FS_ICOL + 4, x
    sta f:FS_S + FS_ICOL + 16, x
    sep #$20
    .a8
    ; ---- a recorded picture: Mode 1 to the last line, BG1 in front of ranges and sky -----------
    ldy #((FS_SKY_TM << 8) | FS_FLOOR_MODE)
    lda z:FS_VID
    beq :+
    ldy #(((FS_SKY_TM | 1) << 8) | FS_TAPE_MODE)
:   rep #$20
    .a16
    tya
    sep #$20
    .a8
    sta f:FS_S + FS_IMODE + 3, x
    xba
    sta f:FS_S + FS_ITM + 4, x
    lda z:FS_VID
    beq :+
    lda #FS_TAPE_MODE
    bra :++
:   lda #FS_SKY_MODE
:   sta f:FS_S + FS_IMODE + 1, x
    lda z:FS_VID
    sta f:FS_S + FS_REGS + 4, x     ; (the game's NMI hook: BG1's map and tiles)
    bne :+
    rep #$20
    .a16
    lda #0
    sta f:FS_S + FS_REGS + 6, x
    rts
:   .a8
    lda #FS_TOPV
    clc
    adc z:FS_BARS
    sta f:FS_S + FS_ISKY + 0, x
    lda #(FS_REPEAT | FS_SKYS)
    sta f:FS_S + FS_ISKY + 3, x
    lda #(FS_BOTV - FS_TOPV - FS_SKYS)
    sec
    sbc z:FS_BARS
    sec
    sbc z:FS_BARS
    sta f:FS_S + FS_ISKY + 6, x
    lda #1
    sta f:FS_S + FS_ISKY + 9, x
    lda #0
    sta f:FS_S + FS_ISKY + 12, x
    ; (TM the same way: ranges as far down as they can reach; what it takes for a floor is any number)
    lda #FS_TAPE_FAR
    sta f:FS_S + FS_ITM + 3, x
    lda #FS_TAPE_LOW
    sta f:FS_S + FS_ITM + 9, x
    lda #(FS_BOTV - FS_TOPV - FS_NEARS - FS_TAPE_FAR - FS_TAPE_LOW)
    sec
    sbc z:FS_BARS
    sec
    sbc z:FS_BARS
    sta f:FS_S + FS_ITM + 12, x
    lda #(FS_REPEAT | 1)
    sta f:FS_S + FS_IAB + 6, x
    sta f:FS_S + FS_ICD + 6, x
    rep #$20
    .a16
    lda #(FS_ISKY - FS_ICOL)
    sta f:FS_S + FS_REGS + 6, x
    lda #FS_HAZE_BLACK
    sta f:FS_S + FS_ISKY + 1, x
    sta f:FS_S + FS_ISKY + 10, x
    lda z:FS_SKY
    sta f:FS_S + FS_ISKY + 4, x
    clc
    adc #((FS_SKYS - 1) * 2)
    sta f:FS_S + FS_ISKY + 7, x
    lda #0                          ; (BG1's scroll and the floor's are the same ports)
    sta f:FS_S + FS_IBG + 1, x
    sta f:FS_S + FS_IBG + 6, x
    lda z:FS_VOFS
    sta f:FS_S + FS_IBG + 3, x
    sta f:FS_S + FS_IBG + 8, x
    rts

; --- fs_lean: the heights of the panorama's columns in slot X. The PPU leaves the first one alone: it has the
; register's. A16 I16. Clobbers A, Y, FS_FOR.
fs_lean:
    .a16
    .i16
    phx
    lda #(120 - FS_SEAM - FS_FOOT - 1)      ; the panorama's 120 rows end where the floor is seen
    sec
    sbc z:FS_SHIFT
    sta z:FS_FOR
    lda z:FS_ROLL
    jsr @px
    sta f:FS_S + FS_REGS + 10, x
    sta f:FS_S + FS_IBG + 3, x
    ldy #FS_COLS
    lda z:FS_ROLL
@col:
    .a16
    clc
    adc z:FS_ROLLS
    pha
    jsr @px
    ora #FS_OPT_ON
    sta f:FS_S + FS_OPT, x
    pla
    inx
    inx
    dey
    bne @col
    plx
    rts
@px:                                ; 8.8 -> px, signed, on the panorama's own height
    .a16
    xba
    and #$00FF
    cmp #$0080
    bcc :+
    ora #$FF00
:   clc
    adc z:FS_FOR
    rts

; --- fs_edge: the land's edge leans with the horizon: over it the floor is masked, and the backdrop is the
; haze's colour. Line J of FS_EDGES begins (RISE - J - 1/2) / tangent px beside the middle. A16 I16. Clobbers
; A, Y, FS_FOR, FS_TOP.
fs_edge:
    .a16
    .i16
    lda z:FS_ROLLS
    bne :+
    jmp @level
:   bpl :+
    eor #$FFFF
    inc a
:   tay
    lda #(1 << 15)
    sta a:$4204
    sep #$20
    .a8
    tya
    sta a:$4206
    rep #$20
    .a16
    phx                             ; (the divider wants 16 cycles)
    lda z:FS_RISE
    asl a
    dec a
    tay
    lda a:$4214                     ; px a line, x 16
    sta z:FS_FOR
    lsr a
    sta z:FS_TOP
    lda #(128 * 16)
@higher:                            ; half a line at a time to the first one's middle
    .a16
    clc
    adc z:FS_TOP
    dey
    bne @higher
    ldy #FS_EDGES
@line:
    .a16
    pha
    .repeat 4
    lsr a
    .endrepeat
    bit #(1 << 11)                  ; left of the screen: nothing is masked
    bne @none
    cmp #0
    beq @none
    cmp #256
    bcc :+
    lda #256
:   bit z:FS_ROLLS
    bmi @right
    dec a                           ; the left end 0, the right one X - 1
    xba
    bra @put
@right:                             ; mirrored: 256 - X to 255
    .a16
    eor #$FFFF
    sec
    adc #256
    ora #$FF00
    bra @put
@none:
    .a16
    lda #1
@put:
    .a16
    sta f:FS_S + FS_IWIN + 4, x
    inx
    inx
    pla
    bmi :+                          ; past the screen's end it stays: nearly level, a line more is 16 bits
    sec
    sbc z:FS_FOR
:   dey
    bne @line
    plx
    sep #$20
    .a8
    lda #(FS_REPEAT | FS_EDGES)
    sta f:FS_S + FS_IWIN + 3, x
    rep #$21
    .a16
    rts
@level:
    .a16
    sep #$20
    .a8
    lda #0                          ; the table ends behind its first entry
    sta f:FS_S + FS_IWIN + 3, x
    rep #$21                        ; (C = 0)
    .a16
    rts

; CONTRACT fs_bytes
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = bytes (even), X = where they are in bank ES_FS_VWRAM_BANK
;   out:      they stand in the cart where scene.gsu's `unpack` reads them
;   clobbers: A, X, Y, N, Z, C
;   assumes:  the GSU is idle (before fs_go), the upper bar's lines (as fs_go)
;   tail:     rts
fs_bytes:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fs_bytes"
    sta a:FS_DREG + 5
    stx a:$2181
    lda #FS_TAPE
    sta a:FS_DREG + 2
    sep #$20
    .a8
@w:
    .a8
    jsr fs_line
    beq @w
    cpx #FS_QUIET
    bcs @w
    lda #ES_FS_VWRAM_BANK & 1
    sta a:$2183
    lda #ES_G_FS_IMG_BANK
    sta a:FS_DREG + 4
    lda #FS_WM_IN
    sta a:FS_DREG + 0               ; CHANNEL-LINT: ok — B-bus to A-bus through WMDATA, as in fs_go
    lda #FS_WMDATA
    sta a:FS_DREG + 1               ; CHANNEL-LINT: ok — as above
    lda #(1 << ES_D_FS_COPY_CH)
    sta a:$420B
    rep #$20
    .a16
    rts

; CONTRACT fs_fetch
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = bytes, X = their address in ROM, Y = its bank
;   out:      they stand in ES_FS_VWRAM
;   clobbers: A, X, N, Z, C
;   assumes:  a tick between two pictures; waits for the upper bar's lines
;   tail:     rts
fs_fetch:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fs_fetch"
    sta a:FS_DREG + 5
    stx a:FS_DREG + 2
    ldx #ES_FS_VWRAM
    stx a:$2181
    sep #$20
    .a8
@w:
    .a8
    jsr fs_line
    beq @w
    cpx #FS_QUIET
    bcs @w
    lda #ES_FS_VWRAM_BANK & 1
    sta a:$2183
    rep #$20
    .a16
    tya
    sep #$20
    .a8
    sta a:FS_DREG + 4
    stz a:FS_DREG + 0               ; CHANNEL-LINT: ok — A-bus to WMDATA, one register
    lda #FS_WMDATA
    sta a:FS_DREG + 1               ; CHANNEL-LINT: ok — as above
    lda #(1 << ES_D_FS_COPY_CH)
    sta a:$420B
    rep #$20
    .a16
    rts

; --- fs_wait: until the job stops. A8 I16. Clobbers A, X. C = 1: it did not. -----
fs_wait:
    .a8
    .i16
    ldx #0
@p:
    .a8
    lda a:$3030
    and #FS_GOBIT
    beq @ok
    dex
    bne @p
    stz a:$3030
    ldx #1
    stx z:FS_ERR
    sec
    rts
@ok:
    .a8
    clc
    rts

; CONTRACT fs_draw
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the view job is over, its aim read (FS_AIMU / FS_AIMD), the draw
;             job runs; the slot's rows go up in the next VBlank
;   clobbers: A, X, N, Z, C
;   assumes:  after fs_go in the same tick
;   tail:     rts
fs_draw:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fs_draw"
    lda z:FS_HALT
    ora z:FS_ERR
    beq :+
    rts
:   sep #$20
    .a8
    jsr fs_wait
    lda #FS_SCMR
    sta a:$303A                     ; RAN = 0
    rep #$20
    .a16
    bcc :+
    rts
:   lda f:FS_CART + FO_AIM
    sta z:FS_AIMU
    lda f:FS_CART + FO_AIM + 2
    sta z:FS_AIMD
    sep #$20
    .a8
    lda #(FS_SCMR | FS_RAN)
    sta a:$303A
    ldx #FSJ_DRAW
    stx a:$301E
    lda #1
    sta z:FS_ROWSN
    sta z:FS_STATE
    rep #$20
    .a16
    rts

; CONTRACT fs_card
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      the view on screen keeps its sky; where the floor was, Mode 1 with BG1
;             alone, and BG1 over the sky too: words can stand anywhere
;   clobbers: A, X, N, Z
;   assumes:  the GSU has stopped for good; forced blank
;   tail:     rts
fs_card:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "fs_card"
    ldx #0
    lda z:FS_LIVE
    beq :+
    ldx #FS_SLOT
:   lda #FS_SKY_MODE
    sta f:FS_S + FS_IMODE + 3, x
    lda #%0111                      ; words, ranges, sky; no sprites
    sta f:FS_S + FS_ITM + 4, x
    lda #1
    sta f:FS_S + FS_ITM + 7, x
    sta f:FS_S + FS_ITM + 10, x
    sta f:FS_S + FS_ITM + 13, x
    rts

; CONTRACT fs_no_math
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      no colour math anywhere, whatever the haze left behind
;   clobbers: A, N, Z
;   assumes:  forced blank
;   tail:     rts
fs_no_math:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "fs_no_math"
    lda #%00110000
    sta a:$2130
    rts

; --- fs_irq: the first line below the picture ---------------------------------------
; WIDTH-RISK: interrupt entry - full push, explicit widths, full restore.
fs_irq:
    rep #$30
    .a16
    .i16
    pha
    phx
    phy
    phb
    phd
    lda #0
    tcd
    sep #$20
    .a8
    pha
    plb                             ; DB = 0
    lda a:$4211                     ; TIMEUP: bit 7 = the V-timer (clears)
    bpl @out
    lda z:FS_STATE
    beq @out
    lda z:FS_AGE
    cmp #2
    bcc @out                        ; its first frame: too early, always
    lda a:$3030
    and #FS_GOBIT
    beq @done
    ldx z:FS_LATE
    inx
    stx z:FS_LATE
@out:
    .a8
    rep #$30
    .a16
    .i16
    pld
    plb
    ply
    plx
    pla
    rti
@done:
    .a8
    lda z:ES_SM_NMI                 ; the frame is armed: this NMI finishes it
    beq @out
    jsr fs_line
    dex                             ; (it may be four lines late)
    dex
    dex
    dex
    cpx z:FS_VLINE
    bcc @go
    ldx z:FS_BAND
    inx
    stx z:FS_BAND
    bra @out
@go:
    .a8
    lda #FS_SCMR
    sta a:$303A                     ; RAN = 0
    lda f:FS_CART + FO_HDR + 6      ; cells that found no tile: a hole. The last
    beq :+                          ;   picture stays up and the next is begun
    stz z:FS_STATE
    stz z:FS_PART2
    stz z:FS_AGE                    ; (the coming NMI makes it 1, as after a flip)
    lda #2
    sta z:FS_FLIP
    ldx z:FS_HELD
    inx
    stx z:FS_HELD
    jmp @out
:   jsr sm_blank_force
    stz a:$420C                     ; no HDMA until the NMI core's re-arm
    stz z:FS_STATE
    lda #1
    sta z:FS_FLIP
    ; ---- 1 KB for every eight units: up to FS_PART1 now, the rest after line 0 ------
    lda f:FS_CART + FO_HDR
    clc
    adc #7
    lsr a
    lsr a
    lsr a
    bne :+
    lda #1
:   ldx z:FS_XN
    beq :+
    sta z:FS_PART2                  ; a band with more copies: the solids have to wait for the upper bar
    ldx #0
    stx z:FS_DONE
    lda #$80
    sta a:$2115
    lda #ES_D_FS_COPY_DMAP
    sta a:FS_DREG + 0
    lda #ES_D_FS_COPY_BBAD
    sta a:FS_DREG + 1
    jmp @more
:   cmp #(FS_PART1 + 1)
    bcc :+
    sbc #FS_PART1
    sta z:FS_PART2
    lda #FS_PART1
    bra :++
:   .a8
    stz z:FS_PART2
:   .a8
    asl a
    asl a
    xba
    lda #0
    ; WIDTH-RISK: tax moves all 16 bits of C on purpose: KB x 1024.
    tax
    stx z:FS_DONE
    stx a:FS_DREG + 5
    ldx #ES_G_FS_TILES
    stx a:FS_DREG + 2
    lda #ES_G_FS_TILES_BANK
    sta a:FS_DREG + 4
    lda #ES_D_FS_COPY_DMAP
    sta a:FS_DREG + 0
    lda #ES_D_FS_COPY_BBAD
    sta a:FS_DREG + 1
    lda #$80
    sta a:$2115
    ldx #ES_V_FS_CHR
    stx a:$2116
    lda #(1 << ES_D_FS_COPY_CH)
    sta a:$420B                     ; (the NMI waits for its end)
    jmp @out
@more:                              ; ---- several copies: the NMI has to wait for the last
    .a8
    jsr fs_nmi_wait                 ; (the game's: NMITIMEN is not ours)
    ldx #0
@x:
    .a8
    rep #$20
    .a16
    lda f:FS_XQ + 0, x
    sta a:FS_DREG + 2
    lda f:FS_XQ + 4, x
    sta a:FS_DREG + 5
    lda f:FS_XQ + 6, x
    sta a:$2116
    sep #$20
    .a8
    lda f:FS_XQ + 2, x              ; (the whole 24-bit address, always)
    sta a:FS_DREG + 4
    lda #(1 << ES_D_FS_COPY_CH)
    sta a:$420B
    inx
    inx
    inx
    inx
    inx
    inx
    inx
    inx
    cpx z:FS_XN
    bcc @x
    ldx #0
    stx z:FS_XN
    lda z:FS_XPAL
    beq :+
    stz z:FS_XPAL
    lda #32                         ; colours 32-95: the floor's, now the picture's
    sta a:$2121
    ldx z:FS_XPS
    stx a:FS_DREG + 2
    lda z:FS_XPS + 2
    sta a:FS_DREG + 4
    ldx #128
    stx a:FS_DREG + 5
    stz a:FS_DREG + 0               ; CHANNEL-LINT: ok — the same channel, to CGDATA: one register, one byte at a time
    lda #$22
    sta a:FS_DREG + 1               ; CHANNEL-LINT: ok — CGDATA; fly_world's cgram claims declare what it writes
    lda #(1 << ES_D_FS_COPY_CH)
    sta a:$420B
    ldx z:FS_XPI                    ; and 96-127, the ranges'
    beq :+
    stx a:FS_DREG + 2
    lda z:FS_XPI + 2
    sta a:FS_DREG + 4
    ldx #64
    stx a:FS_DREG + 5
    lda #(1 << ES_D_FS_COPY_CH)
    sta a:$420B
    ldx #0
    stx z:FS_XPI
:   .a8
@edge:                              ; not while VBlank begins: an NMI let go on that very line was lost
    .a8                             ;   (picture 3406 of the film stood three frames)
    jsr fs_line
    cpx #(FS_VBL - 2)
    bcc :+
    cpx #(FS_VBL + 1)
    bcc @edge
:   jsr fs_nmi_come                 ; an NMI that waited comes now
    jmp @out

; CONTRACT fs_nmi
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      C = 1: the band copied a picture: its sprites are in OAM and its
;             view on screen from line 0. C = 0: the frame between two; the next
;             view's rows are in their slot
;   clobbers: A, X, Y, N, Z, WMADD, the two copy channels
;   assumes:  the NMI hook, first. After C = 1 nothing may copy until fs_begin has run
;   tail:     rts
fs_nmi:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "fs_nmi"
    lda z:FS_AGE
    cmp #FS_LIMIT_AGE
    bcs :+
    inc z:FS_AGE
:   lda z:FS_FLIP
    cmp #1
    beq @flip
    jmp @between
@flip:
    .a8
    inc z:FS_FLIP
    lda #1
    sta z:FS_AGE
    ldx z:FS_SHOWN
    inx
    stx z:FS_SHOWN
    ldx #0
    stx a:$2102                     ; OAMADD
    ldx #ES_G_FS_OAM
    stx a:FS_DREG + 2
    lda #ES_G_FS_OAM_BANK
    sta a:FS_DREG + 4
    ldx #(128 * 4 + 32)
    stx a:FS_DREG + 5
    stz a:FS_DREG + 0               ; CHANNEL-LINT: ok — to OAMDATA, one register; the oam claim declares it
    lda #FS_OAMDATA
    sta a:FS_DREG + 1               ; CHANNEL-LINT: ok — as above
    lda #(1 << ES_D_FS_COPY_CH)
    sta a:$420B
    ; ---- the other slot, from line 0 on ---------------------------------------------
    ldx #0
    lda z:FS_LIVE
    eor #1
    sta z:FS_LIVE
    beq :+
    ldx #FS_SLOT
:   rep #$20
    .a16
    txa
    clc
    adc #(ES_FS_SLOTS + FS_IAB)
    sta f:ES_SM_HDMA_LONG + ES_H_FSAB_CH * 16 + 2
    adc #(FS_ICD - FS_IAB)
    sta f:ES_SM_HDMA_LONG + ES_H_FSCD_CH * 16 + 2
    adc #(FS_IMODE - FS_ICD)
    sta f:ES_SM_HDMA_LONG + ES_H_BGM_CH * 16 + 2
    adc #(FS_ITM - FS_IMODE)
    sta f:ES_SM_HDMA_LONG + ES_H_TMI_CH * 16 + 2
    adc #(FS_ICOL - FS_ITM)
    tay
    adc f:FS_S + FS_REGS + 6, x     ; (0, or how far on FS_ISKY is)
    sta f:ES_SM_HDMA_LONG + ES_H_FSCOL_CH * 16 + 2
    tya
    adc #(FS_IBG - FS_ICOL)
    sta f:ES_SM_HDMA_LONG + ES_H_FSBG_CH * 16 + 2
    adc #(FS_IWIN - FS_IBG)
    sta f:ES_SM_HDMA_LONG + ES_H_FSWIN_CH * 16 + 2
    sep #$20
    .a8
    FS_PORT $211F, 0                ; M7X
    FS_PORT $2120, 2                ; M7Y
    FS_PORT $210F, 8                ; the ranges
    FS_PORT $2110, 10
    stz a:$2111                     ; BG3 is only its table of heights: this slot's two rows of the map
    stz a:$2111
    lda z:FS_LIVE
    asl a
    asl a
    asl a
    asl a
    sta a:$2112
    stz a:$2112
    lda f:FS_S + FS_REGS + 12, x
    sta a:$2130
    sec
    rts
@between:
    .a8
    lda z:FS_ROWSN
    bne :+
    jmp @no
:
    stz z:FS_ROWSN
    lda #FS_SCMR
    sta a:$303A                     ; the draw job waits at its next RAM access
    lda #ES_FS_SLOTS_BANK & 1
    sta a:$2183
    lda #ES_G_FS_WORK_BANK
    sta a:FS_DREG + 4
    stz a:FS_DREG + 0               ; CHANNEL-LINT: ok — A-bus to WMDATA, one register
    lda #FS_WMDATA
    sta a:FS_DREG + 1               ; CHANNEL-LINT: ok — as above
    rep #$20
    .a16
    lda z:FS_N
    asl a
    asl a
    tay
    lda z:FS_SLOTP
    clc
    adc #ES_FS_SLOTS
    sta a:$2181
    ldx #FO_ROWS_AB
    stx a:FS_DREG + 2
    sty a:FS_DREG + 5
    sep #$20
    .a8
    lda #(1 << ES_D_FS_COPY_CH)
    sta a:$420B
    rep #$20
    .a16
    lda z:FS_SLOTP
    clc
    adc #(ES_FS_SLOTS + FI_ROWS * 4)
    sta a:$2181
    ldx #FO_ROWS_CD
    stx a:FS_DREG + 2
    sty a:FS_DREG + 5
    sep #$20
    .a8
    lda #(1 << ES_D_FS_COPY_CH)
    sta a:$420B
    lda #(FS_SCMR | FS_RAN)
    sta a:$303A
    ; ---- the panorama's heights: into the two rows of BG3's map that are not in use
    ldx #(FS_COLS * 2)
    stx a:FS_DREG + 5
    lda #ES_FS_SLOTS_BANK
    sta a:FS_DREG + 4
    lda #ES_D_FS_COPY_DMAP
    sta a:FS_DREG + 0
    lda #ES_D_FS_COPY_BBAD
    sta a:FS_DREG + 1
    lda #$80
    sta a:$2115
    rep #$20
    .a16
    lda z:FS_SLOTP
    clc
    adc #(ES_FS_SLOTS + FS_OPT)
    sta a:FS_DREG + 2
    lda z:FS_SLOTP
    beq :+
    lda #64                         ; (a slot's rows: one of zeros, one of heights)
:   clc
    adc #(FS_OPT_MAP + 32)
    sta a:$2116
    sep #$20
    .a8
    lda #(1 << ES_D_FS_COPY_CH)
    sta a:$420B
@no:
    .a8
    clc
    rts
