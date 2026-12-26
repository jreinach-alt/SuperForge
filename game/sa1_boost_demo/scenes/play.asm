; =============================================================================
; play scene — sparks round a wandering attractor, drawn by the update CPU
; =============================================================================
; Four routines, two CPUs:
;   enter    S-CPU, forced blank: CHR, CGRAM, BG/OBJ registers, the HUD frame
;   init     THE UPDATE CONTRACT (engine/features/boost): every update-state
;            word written before it is read, on whichever CPU runs updates
;   update   THE UPDATE CONTRACT: input, the boot sweep, the physics, the OAM
;            image — the whole per-frame game
;   present  S-CPU, after an update is published: the HUD's counters
;   hud      S-CPU, every tick: one HUD value per frame, published or not, so
;            the boost / SA-1 diagnostic fields keep updating on a stall
; `update` and `init` see only update state (page `z:` words, block `a:`
; arrays under DB = the block's bank) and call only bst_mul_q8: on the
; boosted build they run on the SA-1, which can reach nothing else.
.scope play
.include "engine_state_play.inc"    ; GENERATED — this scene's map

TXT_ATTR = (7 << 10) | (1 << 13)    ; BG3 palette 7, priority
HUD_ROW_TITLE = 1
HUD_ROW_BOARD = 2
HUD_ROW_DG1   = 4                   ; boosted: FLAG / WAIT (sa1 diagnostics)
HUD_ROW_DG2   = 5                   ; boosted: REFUSED / SKIP / STOP
HUD_ROW_N     = 23
HUD_ROW_UPS   = 24
HUD_ROW_BEST  = 25
HUD_ROW_HELP  = 27
HUD_VAL_C     = 26
HUD_LBL_C     = 2

HUD_SLOT = ES_SBD_HUD + 0
HUD_PUBS = ES_SBD_HUD + 2
HUD_T0   = ES_SBD_HUD + 4
HUD_UPS  = ES_SBD_HUD + 6
HUD_N    = ES_SBD_HUD + 8
HUD_BEST = ES_SBD_HUD + 10
.if ::SF_BOOST
HUD_SLOTS = 8                       ; n, ups, best + five diagnostic fields
.else
HUD_SLOTS = 3
.endif

; Update-state words, read by the S-CPU's present through the page's S-CPU
; address (the page is S-CPU DP on the plain build, I-RAM on the boosted).
PG_N    = SF_BOOST_PAGE + US_N
PG_BEST = SF_BOOST_PAGE + US_BEST

; =============================================================================
; enter — S-CPU, forced blank + NMI masked (scene_mgr contract)
; =============================================================================
enter:
    .a16
    .i16
    sep #$20
    .a8
    ; ---- CGRAM: backdrop + the HUD palette + four OBJ palettes ------------
    lda #ES_C_SBD_BG_PAL
    sta a:$2121
    lda #$42                    ; backdrop: deep blue ($0842)
    sta a:$2122
    lda #$08
    sta a:$2122
    lda #ES_C_TEXT_PAL
    sta a:$2121
    stz a:$2122                 ; 0: transparent
    stz a:$2122
    stz a:$2122                 ; 1: black (glyph shadow)
    stz a:$2122
    lda #$B5                    ; 2: grey
    sta a:$2122
    lda #$56
    sta a:$2122
    lda #$FF                    ; 3: white
    sta a:$2122
    lda #$7F
    sta a:$2122
    lda #ES_C_SBD_OBJ_PAL
    sta a:$2121
    ldx #0
@pal:
    .a8
    lda f:obj_pal, x
    sta a:$2122
    inx
    cpx #(ES_C_SBD_OBJ_PAL_WORDS * 2)
    bcc @pal
    ; ---- OBJ CHR (four tiles) -------------------------------------------
    lda #$80
    sta a:$2115                 ; VMAIN: word increment after the high byte
    rep #$20
    .a16
    lda #ES_V_SBD_OBJ_CHR
    sta a:$2116
    ldx #0
@chr:
    .a16
    lda f:obj_chr, x
    sta a:$2118
    inx
    inx
    cpx #(ES_V_SBD_OBJ_CHR_WORDS * 2)
    bcc @chr
    sep #$20
    .a8
    lda #ES_V_SBD_OBJ_CHR_OBSEL_BASE
    sta a:$2101                 ; OBSEL: 8x8 / 16x16, the claim's CHR base
    lda #ES_V_TEXT_MAP_SC_BASE
    sta a:$2109                 ; BG3SC
    lda #ES_V_TEXT_CHR_NBA
    sta a:$210C                 ; BG34NBA
    stz a:$2111                 ; BG3HOFS (write-twice)
    stz a:$2111
    stz a:$2112                 ; BG3VOFS
    stz a:$2112
    lda #$09
    sta a:$2105                 ; BGMODE 1, BG3 priority high
    lda #$14
    sta a:$212C                 ; TM: BG3 + OBJ
    rep #$20
    .a16
    ldx #ES_V_TEXT_CHR
    ldy #.loword(font_bin)
    lda #^font_bin
    jsr text_upload_font
    lda #TXT_ATTR
    ldx #ES_V_TEXT_MAP
    ldy #ES_V_TEXT_MAP_WORDS
    jsr text_clear_map
    ; ---- the static HUD -------------------------------------------------
    lda #TXT_ATTR
    sta z:ES_TXT_TMP
    sep #$20
    .a8
    lda #^s_title
    sta z:ES_TXT_PTR + 2        ; every string shares the RODATA bank
    rep #$20
    .a16
    lda #.loword(s_title)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_TITLE * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_board)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_BOARD * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_n)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_N * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_ups)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_UPS * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_best)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_BEST * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_help)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_HELP * 32 + HUD_LBL_C)
    jsr puts
.if ::SF_BOOST
    lda #.loword(s_dg1)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_DG1 * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_dg2)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_DG2 * 32 + HUD_LBL_C)
    jsr puts
.endif
    ; ---- the present half's own state (S-CPU DP) ------------------------
    stz z:HUD_SLOT
    stz z:HUD_PUBS
    stz z:HUD_UPS
    stz z:HUD_N
    stz z:HUD_BEST
    lda a:ES_SM_FRAME
    sta z:HUD_T0
    rts

puts:
    .a16
    .i16
    sta z:ES_TXT_PTR
    jmp text_puts

exit:
    .a16
    .i16
    rts

; --- tick: the S-CPU's half of the frame -------------------------------------
; boost_frame's carry (C set = the SA-1 failed: nothing started, nothing
; published) needs no branch here: boost has stopped itself, and the HUD
; below shows why on every frame from now on.
tick:
    .a16
    .i16
    jsr boost_frame
    jmp hud

; =============================================================================
; init — THE UPDATE CONTRACT. Every update-state word, written before read.
; =============================================================================
; Spark i starts at ((i*29) & 127) + 64, ((i*41) & 127) + 48 px, with velocity
; (((i*13) & 63) - 32) * 8 and (((i*7) & 63) - 32) * 8 (1/128 px units).
init:
    .a16
    .i16
    lda #SBD_N0
    sta z:US_N
    stz z:US_UPD
    stz z:US_SWEEP
    stz z:US_OKRUN
    stz z:US_BEST
    lda #SBD_COARSE
    sta z:US_STEP
    stz z:US_DRAWN + 0
    stz z:US_DRAWN + 2
    lda #(SBD_SETTLE * 2)       ; the first dt spans the boot: ignore it
    sta z:US_SETTLE
    stz z:US_AX
    stz z:US_AY
    stz z:US_I
    stz z:US_CNT
    stz z:US_SUB
    stz z:US_T
    ldx #0
    ldy #0                      ; Y = i
@obj:
    .a16
    tya
    jsr mul29                   ; (i * 29) & 127, + 64 px, in 1/128 px
    and #127
    clc
    adc #64
    jsr to_q7
    sta a:US_PX, x
    tya
    jsr mul41
    and #127
    clc
    adc #48
    jsr to_q7
    sta a:US_PY, x
    tya
    jsr mul13
    and #63
    sec
    sbc #32
    asl a
    asl a
    asl a
    sta a:US_VX, x
    tya
    jsr mul7
    and #63
    sec
    sbc #32
    asl a
    asl a
    asl a
    sta a:US_VY, x
    iny
    inx
    inx
    cpx #(SBD_MAX * 2)
    bcc @obj
    rts

; small constant multiplies (A16; A = i < 128, no overflow): shift-adds
to_q7:                          ; A * 128
    .a16
    xba
    lsr a
    rts
mul7:
    .a16
    sta z:US_T
    asl a
    asl a
    asl a
    sec
    sbc z:US_T
    rts
mul13:
    .a16
    sta z:US_T
    asl a
    adc z:US_T                  ; 3 (C clear: i < 128)
    asl a
    asl a                       ; 12
    adc z:US_T                  ; 13
    rts
mul29:
    .a16
    sta z:US_T
    asl a
    asl a
    asl a
    asl a
    asl a                       ; 32
    sec
    sbc z:US_T
    sbc z:US_T                  ; C still set: 32 - 1 - 1 ...
    sbc z:US_T                  ; = 29
    rts
mul41:
    .a16
    sta z:US_T
    asl a
    asl a
    asl a
    asl a
    asl a                       ; 32
    clc
    adc z:US_T
    sta z:US_I                  ; borrowed (init only): 33
    lda z:US_T
    asl a
    asl a
    asl a                       ; 8
    clc
    adc z:US_I                  ; 41
    rts

; =============================================================================
; update — THE UPDATE CONTRACT. One frame of the game.
; =============================================================================
update:
    .a16
    .i16
    jsr upd_input
    jsr upd_sweep
    jsr upd_attractor
    ; ---- the sparks --------------------------------------------------------
    stz z:US_I
    ldx #0                      ; X = i * 2 (the arrays)
    ldy z:ES_BST_OBUF           ; Y = this image's next OAM entry
    lda z:US_N
    sta z:US_CNT
@obj:
    .a16
    ; this spark's own target: the attractor plus an offset from its index,
    ; x + ((37 i) & 127) - 64, y + ((22 i) & 63) - 32, so the field spreads
    ; over a patch instead of collapsing onto one point. 37 is odd, so the
    ; 128 x offsets are all different: every spark has its own target
    ; (US_I = 2 i; US_T and US_TX are free until the target is stored)
    lda z:US_I
    lsr a
    sta z:US_T                  ; i
    asl a
    asl a
    sta z:US_TX                 ; 4 i
    asl a
    asl a
    asl a                       ; 32 i
    clc
    adc z:US_TX                 ; 36 i
    adc z:US_T                  ; 37 i (no carry: i < 128)
    and #$007F
    clc
    adc z:US_AX
    sec
    sbc #64
    sta z:US_TX
    lda z:US_I
    asl a
    asl a
    asl a                       ; 16 i
    clc
    adc z:US_I
    adc z:US_I
    adc z:US_I                  ; 22 i
    and #$003F
    clc
    adc z:US_AY
    sec
    sbc #32
    sta z:US_TY
    lda #SBD_SUBSTEPS
    sta z:US_SUB
@sub:
    .a16
    ; ---- x: v = mul(v + mul(d << 4, K), DAMP); p += v, reflected ----------
    lda a:US_PX, x
    asl a
    xba
    and #$00FF                  ; p >> 7: pixels
    sta z:US_T
    lda z:US_TX
    sec
    sbc z:US_T                  ; d
    asl a
    asl a
    asl a
    asl a
    ldx #SBD_K
    jsr bst_mul_q8
    ldx z:US_I
    clc
    adc a:US_VX, x
    ldx #SBD_DAMP
    jsr bst_mul_q8
    ldx z:US_I
    sta a:US_VX, x
    clc
    adc a:US_PX, x
    bpl @xn
    lda #0
    bra @xclamp
@xn:
    .a16
    cmp #(SBD_XMAX + 1)
    bcc @xok
    lda #SBD_XMAX
@xclamp:
    .a16
    sta a:US_PX, x
    lda a:US_VX, x
    eor #$FFFF
    inc a
    sta a:US_VX, x
    bra @xdone
@xok:
    .a16
    sta a:US_PX, x
@xdone:
    .a16
    ; ---- y: the same ---------------------------------------------------------
    lda a:US_PY, x
    asl a
    xba
    and #$00FF
    sta z:US_T
    lda z:US_TY
    sec
    sbc z:US_T
    asl a
    asl a
    asl a
    asl a
    ldx #SBD_K
    jsr bst_mul_q8
    ldx z:US_I
    clc
    adc a:US_VY, x
    ldx #SBD_DAMP
    jsr bst_mul_q8
    ldx z:US_I
    sta a:US_VY, x
    clc
    adc a:US_PY, x
    bpl @yn
    lda #0
    bra @yclamp
@yn:
    .a16
    cmp #(SBD_YMAX + 1)
    bcc @yok
    lda #SBD_YMAX
@yclamp:
    .a16
    sta a:US_PY, x
    lda a:US_VY, x
    eor #$FFFF
    inc a
    sta a:US_VY, x
    bra @ydone
@yok:
    .a16
    sta a:US_PY, x
@ydone:
    .a16
    dec z:US_SUB
    beq :+
    jmp @sub
    ; ---- the OAM entry: x, y, tile (speed class), attr (palette i & 3) ---
:   lda a:US_PX, x
    asl a
    xba
    and #$00FF
    sta z:US_T                  ; x pixel
    lda a:US_PY, x
    asl a
    and #$FF00                  ; y pixel, in the high byte
    ora z:US_T
    sta a:ES_BST_OAM, y         ; bytes 0-1: X, Y
    lda a:US_VX, x
    bpl :+
    eor #$FFFF
    inc a
:   sta z:US_T
    lda a:US_VY, x
    bpl :+
    eor #$FFFF
    inc a
:   clc
    adc z:US_T                  ; |vx| + |vy|
    xba
    and #$00FF                  ; >> 8: the speed class
    cmp #3
    bcc :+
    lda #3
:   sta z:US_T                  ; tile
    txa
    and #6                      ; (i & 3) * 2 = the palette field
    ora #$30                    ; priority 3
    xba
    ora z:US_T
    sta a:ES_BST_OAM + 2, y     ; bytes 2-3: tile, attr
    iny
    iny
    iny
    iny
    inx
    inx
    stx z:US_I
    dec z:US_CNT
    beq :+
    jmp @obj
    ; ---- park what this image drew last time and no longer does ----------
:   ldx #0
    lda z:ES_BST_OBUF
    beq :+
    ldx #2                      ; image 1's drawn count
:   lda z:US_DRAWN, x
    asl a
    asl a
    clc
    adc z:ES_BST_OBUF
    sta z:US_T                  ; the end of last time's entries
    lda z:US_N
    sta z:US_DRAWN, x
@park:
    .a16
    cpy z:US_T
    bcs @parked
    lda #SBD_PARK
    sta a:ES_BST_OAM, y
    lda #0
    sta a:ES_BST_OAM + 2, y
    iny
    iny
    iny
    iny
    bra @park
@parked:
    .a16
    inc z:US_UPD
    rts

; --- upd_input: the D-pad edits the count (and ends the boot sweep) ---------
upd_input:
    .a16
    .i16
    lda z:US_N
    sta z:US_T                  ; the count before
    lda z:ES_BST_PRESS
    bit #JOY_UP
    beq :+
    inc z:US_N
:   bit #JOY_DOWN
    beq :+
    dec z:US_N
:   bit #JOY_R
    beq :+
    pha
    lda z:US_N
    clc
    adc #8
    sta z:US_N
    pla
:   bit #JOY_L
    beq :+
    lda z:US_N
    sec
    sbc #8
    sta z:US_N
:   lda z:US_N                  ; clamp to 1..SBD_MAX (signed: L can undershoot)
    bmi @lo
    beq @lo
    cmp #(SBD_MAX + 1)
    bcc @ok
    lda #SBD_MAX
    bra @set
@lo:
    .a16
    lda #1
@set:
    .a16
    sta z:US_N
@ok:
    .a16
    lda z:US_N
    cmp z:US_T
    beq @same
    lda #1
    sta z:US_SWEEP              ; the player took over: the sweep ends
    lda #SBD_SETTLE
    sta z:US_SETTLE
    stz z:US_OKRUN
@same:
    .a16
    rts

; --- upd_sweep: find the largest n whose every update holds one frame -------
; COARSE: n climbs by SBD_COARSE while each count holds SBD_HOLD updates (one
; attractor period) at one frame each. The first miss, or reaching SBD_MAX,
; starts FINE at the last coarse count that held. FINE confirms each count
; over SBD_CONFIRM updates (three periods): held -> it is the best, n + 1;
; missed with nothing confirmed yet -> n - 1; missed after a confirmation ->
; the sweep ends on the best. The count a cost that varies with the sparks'
; state can still drop a frame at is thereby stepped down, not reported.
; dt is the S-CPU's count of frames between the last two update starts, i.e.
; how long the PREVIOUS update took, rounded up to frames.
upd_sweep:
    .a16
    .i16
    lda z:US_SWEEP
    bne @out
    lda z:US_SETTLE
    beq :+
    dec z:US_SETTLE
    rts
:   lda z:ES_BST_DT
    cmp #1
    bne @missed
    inc z:US_OKRUN
    lda z:US_STEP
    cmp #1
    beq @fine_hold
    lda z:US_OKRUN
    cmp #SBD_HOLD
    bcc @out
    ; ---- coarse: n held one period
    jsr @next
    lda z:US_N
    sta z:US_BEST
    cmp #SBD_MAX
    bcs @to_fine                ; at the cap: confirm it
    clc
    adc #SBD_COARSE
    cmp #(SBD_MAX + 1)
    bcc :+
    lda #SBD_MAX
:   sta z:US_N
@out:
    .a16
    rts
@fine_hold:
    .a16
    lda z:US_OKRUN
    cmp #SBD_CONFIRM
    bcc @out
    ; ---- fine: n confirmed
    jsr @next
    lda z:US_N
    sta z:US_BEST
    cmp #SBD_MAX
    bcs @done
    inc z:US_N
    rts
@missed:
    .a16
    jsr @next
    lda z:US_STEP
    cmp #1
    beq @fine_miss
    lda z:US_BEST               ; coarse miss: confirm from the last held
    bne @to_fine
    lda #1
@to_fine:
    .a16
    sta z:US_N
    stz z:US_BEST               ; nothing confirmed yet
    lda #1
    sta z:US_STEP
    rts
@fine_miss:
    .a16
    lda z:US_BEST
    beq :+
    sta z:US_N                  ; back to the last confirmed count
    bra @done
:   lda z:US_N                  ; nothing confirmed: one count lower
    dec a
    bne :+
    lda #1                      ; (n = 1 is the floor: report it)
    sta z:US_BEST
    sta z:US_N
    bra @done
:   sta z:US_N
    rts
@done:
    .a16
    lda #1
    sta z:US_SWEEP
    rts
; restart the run counter and ignore the next few updates
@next:
    .a16
    stz z:US_OKRUN
    lda #SBD_SETTLE
    sta z:US_SETTLE
    rts

; --- upd_attractor: two triangle waves (the phase is per update) ------------
upd_attractor:
    .a16
    .i16
    lda z:US_UPD
    asl a
    asl a                       ; 4 * upd: x repeats every 64 updates, y
    jsr tri                     ;   every 128 (SBD_HOLD covers a period)
    clc
    adc #64
    sta z:US_AX
    lda z:US_UPD
    asl a
    clc
    adc #64
    jsr tri
    clc
    adc #48
    sta z:US_AY
    rts
; A & 255 -> its triangle: u < 128 ? u : 255 - u
tri:
    .a16
    and #$00FF
    cmp #128
    bcc :+
    eor #$00FF
:   rts

; =============================================================================
; present — S-CPU, after an update is published (A16 I16 DB=0 D=0)
; =============================================================================
; Counts the publish and copies the two counts the HUD shows out of the
; update state (the page: I-RAM on the boosted build). Only here, while no
; update runs: the HUD itself runs every frame, update or not.
present:
    .a16
    .i16
    inc z:HUD_PUBS
    lda a:PG_N
    sta z:HUD_N
    lda a:PG_BEST
    sta z:HUD_BEST
    rts

; =============================================================================
; hud — S-CPU, every tick (A16 I16 DB=0 D=0): one HUD value per call
; =============================================================================
; Updates per real second: publishes counted over a region refresh-worth of
; frames (60 NTSC, 50 PAL). Then the round robin: n, ups, best, and on the
; boosted build the five diagnostic fields, in hex, straight from WRAM:
; sa1's FLAG / WAIT / REFUSED (docs/notes/sa1.md §9) and boost's SKIP / STOP.
hud:
    .a16
    .i16
    lda a:ES_SM_FRAME
    sec
    sbc z:HUD_T0
    ldx #60
    ldy z:ES_RGN_PAL
    beq :+
    ldx #50
:   stx z:ES_TXT_PTR            ; borrowed scratch (no string in flight)
    cmp z:ES_TXT_PTR
    bcc @slot
    lda z:HUD_PUBS
    sta z:HUD_UPS
    stz z:HUD_PUBS
    lda a:ES_SM_FRAME
    sta z:HUD_T0
@slot:
    .a16
    lda #TXT_ATTR
    sta z:ES_TXT_TMP
    lda z:HUD_SLOT
    inc a
    cmp #HUD_SLOTS
    bcc :+
    lda #0
:   sta z:HUD_SLOT
    asl a
    tax
    jmp (hud_slot_tab, x)

hud_slot_tab:
    .word hud_n, hud_ups, hud_best
.if ::SF_BOOST
    .word hud_flag, hud_wait, hud_ref, hud_skip, hud_stop
.endif

hud_n:
    .a16
    lda z:HUD_N
    ldx #(ES_V_TEXT_MAP + HUD_ROW_N * 32 + HUD_VAL_C)
    bra hud_dec
hud_ups:
    .a16
    lda z:HUD_UPS
    ldx #(ES_V_TEXT_MAP + HUD_ROW_UPS * 32 + HUD_VAL_C)
    bra hud_dec
hud_best:
    .a16
    lda z:HUD_BEST
    ldx #(ES_V_TEXT_MAP + HUD_ROW_BEST * 32 + HUD_VAL_C)
hud_dec:
    .a16
    phx
    jsr bcd16
    plx
    jmp text_queue_hex4
.if ::SF_BOOST
; the diagnostic fields: raw hex (codes and counts), cells per s_dg1 / s_dg2
hud_flag:
    .a16
    lda a:SA1_DG_FLAGS
    ldx #(ES_V_TEXT_MAP + HUD_ROW_DG1 * 32 + HUD_LBL_C + 5)
    jmp text_queue_hex4
hud_wait:
    .a16
    lda a:SA1_DG_WAIT
    ldx #(ES_V_TEXT_MAP + HUD_ROW_DG1 * 32 + HUD_LBL_C + 16)
    jmp text_queue_hex4
hud_ref:
    .a16
    lda a:SA1_DG_BUSY
    ldx #(ES_V_TEXT_MAP + HUD_ROW_DG1 * 32 + HUD_LBL_C + 26)
    jmp text_queue_hex4
hud_skip:
    .a16
    lda z:BST_SKIP
    ldx #(ES_V_TEXT_MAP + HUD_ROW_DG2 * 32 + HUD_LBL_C + 5)
    jmp text_queue_hex4
hud_stop:
    .a16
    lda z:BST_STOP
    ldx #(ES_V_TEXT_MAP + HUD_ROW_DG2 * 32 + HUD_LBL_C + 16)
    jmp text_queue_hex4
.endif

; --- bcd16: A (< 10000) as packed BCD (double-dabble, decimal-mode adds) ---
bcd16:
    .a16
    .i16
    sta z:ES_TXT_PTR
    lda #0
    ldx #16
    sed
@bit:
    .a16
    asl z:ES_TXT_PTR
    pha
    adc 1, s
    ply
    dex
    bne @bit
    cld
    rts

.segment "RODATA"
s_title: .byte "SPARKS  BOOST DEMO", 0
.if ::SF_BOOST
s_board: .byte "SA-1 BOARD, UPDATE ON THE SA-1", 0
.else
s_board: .byte "PLAIN CART, UPDATE ON THE SNES", 0
.endif
s_n:     .byte "SPARKS", 0
s_ups:   .byte "UPDATES PER SECOND", 0
s_best:  .byte "MOST AT FULL RATE", 0
s_help:  .byte "UP/DOWN +-1   L/R +-8", 0
.if ::SF_BOOST
; values at label column + 5 / 16 / 26 (hud_flag ... hud_stop)
s_dg1:   .byte "FLAG ----  WAIT ----  REF ----", 0
s_dg2:   .byte "SKIP ----  STOP ----", 0
.endif

; OBJ palettes 0-3 (BGR555): transparent, dim, mid, bright.
obj_pal:
    .word $0000, $0119, $021F, $7BFF, 0,0,0,0, 0,0,0,0, 0,0,0,0   ; gold
    .word $0000, $0014, $011F, $6F7F, 0,0,0,0, 0,0,0,0, 0,0,0,0   ; red
    .word $0000, $3200, $53E0, $7FFB, 0,0,0,0, 0,0,0,0, 0,0,0,0   ; cyan
    .word $0000, $4010, $7C1F, $7F9F, 0,0,0,0, 0,0,0,0, 0,0,0,0   ; magenta

; OBJ tiles 0-3 (4bpp): the spark at four sizes, slowest first.
obj_chr:
    ; tile 0
    .byte $00, $00, $00, $00, $00, $00, $18, $18, $18, $18, $00, $00, $00, $00, $00, $00
    .byte $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00
    ; tile 1
    .byte $00, $00, $00, $00, $00, $10, $10, $38, $00, $10, $00, $00, $00, $00, $00, $00
    .byte $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00
    ; tile 2
    .byte $00, $00, $10, $00, $28, $10, $54, $38, $28, $10, $10, $00, $00, $00, $00, $00
    .byte $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00
    ; tile 3
    .byte $10, $00, $00, $10, $28, $10, $92, $7C, $28, $10, $00, $10, $10, $00, $00, $00
    .byte $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00, $00
obj_chr_end:
.assert obj_chr_end - obj_chr = ES_V_SBD_OBJ_CHR_WORDS * 2, error, "sbd: obj_chr size"
.segment "CODE"
.endscope
