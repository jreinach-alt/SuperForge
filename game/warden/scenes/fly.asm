; =============================================================================
; scenes/fly.asm - the flight: pad -> camera -> display list, once a picture
; =============================================================================
; Route poses and collision are generated together by tools/gen_warden.py.
; TICK: ok -- movement is per PICTURE (two display frames: 30 a second, 25 on a
; PAL console), so a PAL flight is 17% slower: a demo, not a game to be timed.
.scope fly
.include "engine_state_fly.inc"     ; GENERATED - this scene's map
.include "blank_bands.asm"
.include "sffx_cockpit.asm"

enter:
    .a16
    .i16
    stz z:US_ARMED
    stz z:US_PAD
    stz z:US_YAW
    stz z:US_PITCH
    stz z:US_ROUTE
    stz z:US_MANUAL
    stz z:US_SHOT
    stz z:US_SHOTS
    stz z:US_BLOCKS
    stz z:US_WHIFFS
    stz z:US_HITS
    stz z:US_HURT
    stz z:US_GLOW
    lda #5
    sta z:US_HP
    stz z:US_VTURN
    stz z:US_VLOOK
    stz z:US_VFWD
    stz z:US_VSIDE
    stz z:US_VRISE
    stz z:US_DRAWN
COCKPIT_LONG = SF_SFFX_DATA_LONG + HALL_FRAME - SF_SFFX_DATA
    lda #^COCKPIT_LONG
    ldy #.loword(COCKPIT_LONG)
    jmp sfv_arm

exit:
    .a16
    .i16
    lda z:ES_SFV_PROB
    sta f:US_RPT_LONG + HR_PROB
    lda z:ES_SFV_SHOWN
    sta f:US_RPT_LONG + HR_SHOWN
    lda f:ES_SFV_DIAG_LONG + SFV_D_SLOW
    sta f:US_RPT_LONG + HR_SLOW
    lda f:ES_SFV_DIAG_LONG + SFV_D_LATE
    sta f:US_RPT_LONG + HR_LATE
    lda f:ES_SFV_DIAG_LONG + SFV_D_FAILS
    sta f:US_RPT_LONG + HR_FAILS
    lda f:ES_SFV_DIAG_LONG + SFV_D_WORST
    sta f:US_RPT_LONG + HR_WORST
    lda f:ES_SFV_DIAG_LONG + SFV_D_ERROR
    sta f:US_RPT_LONG + HR_ERROR
    lda f:ES_SFV_DIAG_LONG + SFV_D_END + 0
    sta f:US_RPT_LONG + HR_NMI
    lda f:ES_SFV_DIAG_LONG + SFV_D_END + 4
    sta f:US_RPT_LONG + HR_END
    lda f:ES_SFV_DIAG_LONG + SFV_D_PART2
    sta f:US_RPT_LONG + HR_PART2
    lda f:ES_SFV_DIAG_LONG + SFV_D_GATE
    sta f:US_RPT_LONG + HR_GATE
    jsr sfv_verify
    sta f:US_RPT_LONG + HR_DIFF
    jmp sfv_disarm

tick:
    .a16
    .i16
    lda z:US_ARMED
    bne @running
    ; ---- the first tick (never enter: a scene switch masks the IRQ after it)
    inc z:US_ARMED
    jsr sfv_start
    lda #SFV_V_BOTTOM
    jsr irq_arm_v
    sep #$20
    .a8
    lda #((1 << 7) | (1 << 5) | 1)  ; NMI + V-IRQ + auto-joypad
    sta a:$4200
    rep #$20
    .a16
@running:
    .a16
.ifdef SFFX_WAIT_SIM                ; a test twin: stop the chip in the middle of
    lda z:ES_SFV_GO                 ;   picture 19 or later, or find that it broke
    cmp #20                         ;   off, and store as soon as sffx_store will
    bcc @broken
    jsr sffx_poll
    bcc @broken                     ; between two pictures: another tick
    jsr sffx_abort
    jsr @store
    jsr sffx_go_sim                 ; GO as soon as that is allowed
    jsr sfv_start                   ; and from the first picture again
    bra @tested
@broken:
    .a16
    lda z:ES_SFV_PROB
    beq @tested
    jsr @store
    bra @tested
@store:
    .a16
    lda #2
    ldx #US_IRQS
    ldy #.loword(ES_X_SFX_LIST + SFFX_AREA - 2)
    jsr sffx_store
    bcs :+
    lda f:US_RPT_LONG + HR_REFUSED  ; (counts the stores that landed, here)
    inc a
    sta f:US_RPT_LONG + HR_REFUSED
:   rts
@tested:
    .a16
.endif
.ifdef SFV_LATE_SIM                 ; the test twin also asks for a store every
    lda #2                          ;   tick, into the list's unused last word
    ldx #US_IRQS
    ldy #.loword(ES_X_SFX_LIST + SFFX_AREA - 2)
    jsr sffx_store
    bcc :+
    lda f:US_RPT_LONG + HR_REFUSED  ; a job was running
    inc a
    sta f:US_RPT_LONG + HR_REFUSED
:
.endif
    lda z:ES_SFV_PROB               ; the result says which
    bne @leave
    lda z:ES_INP_PRESS
    and #JOY_START
    bne @leave
    jsr sfv_can_build
    bcs @text
    lda z:ES_INP_CUR
    sta z:US_PAD
    lda z:US_MANUAL
    bne @walk
    lda z:US_PAD
    and #(1 << 13)               ; SELECT takes the camera
    beq @tour
    lda z:US_ROUTE
    beq @tour
    inc z:US_MANUAL
@walk:
    jsr fly_step
    bra @submit
@tour:
    ldx z:US_ROUTE
    lda f:route_keys+0,x
    sta z:US_X
    lda f:route_keys+2,x
    sta z:US_XH
    lda f:route_keys+4,x
    sta z:US_ZL
    lda f:route_keys+6,x
    sta z:US_ZH
    lda f:route_keys+8,x
    sta z:US_Y
    lda f:route_keys+10,x
    sta z:US_YAW
    lda f:route_keys+12,x
    sta z:US_PITCH
    txa
    clc
    adc #14
    cmp #ROUTE_BYTES
    bcc :+
    lda #0
:   sta z:US_ROUTE
@submit:
    jsr warden_tick
    jsr note_seen
    lda z:ES_SFV_GO
    and #1
    jsr sffx_dl_begin
    jsr fly_list
    jsr sffx_dl_end
    jsr sfv_submit
@text:
    .a16
    jmp cockpit
@leave:
    .a16
    sep #$20
    .a8
    SM_SWITCH "FLY", "STATUS"
    rep #$20
    .a16
    rts

; =============================================================================
; the step
; =============================================================================
; a velocity goes a quarter of the way to where the pad wants it
.macro FLY_AXIS vel, plus, minus, amount
    .local neg, go
    lda z:US_PAD
    bit #minus
    bne neg
    and #plus
    beq go
    lda #amount
    bra go
neg:
    .a16
    bit #plus                       ; both held: the plus side
    bne :+
    lda #.loword(-(amount))
    bra go
:   lda #amount
go:
    .a16
    ldx #vel
    jsr ease
.endmacro

; In: A = the speed wanted, X = the velocity's DP address. Clobbers A
ease:
    .a16
    .i16
    sta z:US_T
    sec
    sbc z:0, x
    clc
    adc #3
    cmp #7                          ; within 3: there
    bcs :+
    lda z:US_T
    sta z:0, x
    rts
:   sec
    sbc #3
    cmp #(1 << 15)
    ror a
    cmp #(1 << 15)
    ror a
    clc
    adc z:0, x
    sta z:0, x
    rts

; TICK: ok -- once a PICTURE, not a frame; the header says what PAL does to it
fly_step:
    .a16
    .i16
    FLY_AXIS US_VTURN, JOY_RIGHT, JOY_LEFT, FLY_TURN
    FLY_AXIS US_VLOOK, JOY_Y, JOY_A, FLY_LOOK
    FLY_AXIS US_VFWD, JOY_UP, JOY_DOWN, FLY_SPEED
    FLY_AXIS US_VSIDE, JOY_R, JOY_L, FLY_SPEED
    FLY_AXIS US_VRISE, JOY_X, JOY_B, FLY_RISE
    lda z:US_YAW
    clc
    adc z:US_VTURN
    sta z:US_YAW
    lda z:US_PITCH
    clc
    adc z:US_VLOOK
    HALL_CLAMP -FLY_LOOK_MAX, FLY_LOOK_MAX
    sta z:US_PITCH
    lda z:US_Y
    clc
    adc z:US_VRISE
    HALL_CLAMP FLY_YMIN, FLY_YMAX
    sta z:US_Y
    lda z:US_YAW
    jsr sffx_sin
    sta z:US_S
    lda z:US_YAW
    jsr sffx_cos
    sta z:US_C
    ; Signed 8.8 velocity added to the wider map coordinate.
    lda z:US_XH
    pha
    lda z:US_X
    pha
    SFFX_MUL14 z:US_S, z:US_VFWD
    sta z:US_T
    SFFX_MUL14 z:US_C, z:US_VSIDE
    clc
    adc z:US_T
    ldx #0
    cmp #(1 << 15)
    bcc :+
    dex
:   clc
    adc z:US_X
    sta z:US_X
    txa
    adc z:US_XH
    sta z:US_XH
    jsr blocked
    pla
    plx
    bcs :+
    sta z:US_X
    stx z:US_XH
:   ; ---- z ----------------------------------------------------------------------
    lda z:US_ZH
    pha
    lda z:US_ZL
    pha
    SFFX_MUL14 z:US_S, z:US_VSIDE
    sta z:US_T
    SFFX_MUL14 z:US_C, z:US_VFWD
    sec
    sbc z:US_T                      ; the way along z, signed
    ldx #0
    cmp #(1 << 15)
    bcc :+
    dex                             ; X = its sign, 16 bits
:   clc
    adc z:US_ZL
    sta z:US_ZL
    txa
    adc z:US_ZH
    sta z:US_ZH
    jsr blocked
    pla
    plx
    bcs :+
    sta z:US_ZL
    stx z:US_ZH
:   rts

; Two independent axis tests allow sliding along a solid wall.
blocked:
    .a16
    lda z:US_XH
    cmp #2
    bcs @no
    lda z:US_ZH
    cmp #2
    bcs @no
    lda z:US_ZL
    xba
    and #$00F0
    sta z:US_K
    lda z:US_ZH
    xba
    ora z:US_K
    asl a
    asl a
    asl a
    sta z:US_T
    lda z:US_X
    xba
    and #$00F0
    sta z:US_K
    lda z:US_XH
    xba
    ora z:US_K
    lsr a
    lsr a
    lsr a
    lsr a
    ora z:US_T
    tax
    lda f:walk_grid,x
    and #1
    cmp #1
    rts
@no:
    clc
    rts

; =============================================================================
; the list. X = the cursor throughout
; =============================================================================
fly_list:
    .a16
    .i16
    SFFX_CMD_FRAME HALL_W, HALL_H, 0
    ; a hit reddens the frame (the two side bars and the text line's paper), never
    ; the picture: palettes that differ from HALL_PAL in words 0 and 2 alone
    phx
    lda z:US_GLOW
    asl a
    asl a
    tax
    lda f:hit_table,x
    sta z:ES_SFX_PTR
    lda f:hit_table+2,x
    sta z:ES_SFX_PTR+2
    plx
    SFFX_CMD_PTR SFFX_PALETTE,0,0
    lda z:ES_SFV_GO
    bne :+
    SFFX_CMD SFFX_CALL, 0, 0, HALL_SETUP    ; what the chip then keeps
:   ; ---- the flames' phase ------------------------------------------------------
    lda z:ES_SFV_GO
    and #(3 << 2)
    phx
    tax
    lda f:flames, x
    sta z:ES_SFX_PTR
    lda f:flames + 2, x
    sta z:ES_SFX_PTR + 2
    plx
    SFFX_CMD_PTR SFFX_MATERIAL, 8, HALL_FLAME_W
    ; ---- the camera ----------------------------------------------------------------
    SFFX_CMD SFFX_LIGHT, 100, 0, HALL_SUN
    SFFX_CMD SFFX_FOG, 0, 0, HALL_FOG
    lda z:US_YAW
    sta z:SFFX_YAW
    lda z:US_PITCH
    sta z:SFFX_PITCH
    ldy #0
    lda z:US_X
    sta z:SFFX_POSX
    lda z:US_XH
    sta z:SFFX_POSX + 2
    lda z:US_Y
    sta z:SFFX_POSY
    stz z:SFFX_POSY + 2
    lda z:US_ZL
    sta z:SFFX_POSZ
    lda z:US_ZH
    sta z:SFFX_POSZ + 2
    jsr sffx_mtx_view
    SFFX_CMD_PTR SFFX_VIEW, 0, 0
    SFFX_CMD SFFX_CALL,0,0,HALL_ARENA
    jsr warden_draw
    SFFX_CMD SFFX_DRAW, 0, 0, 0
    rts

flames:
    .dword HALL_FLAME0, HALL_FLAME1, HALL_FLAME2, HALL_FLAME3
    HALL_BAY_TABLES
    .include "combat.inc"

; =============================================================================
; the cockpit's figures: health, the warning, hits; in the pillars pictures a second and
; how close the upload came to the picture's first line. Map words, once a picture
; =============================================================================
; Two rows of cells are live. With a bar (SFV_COCKPIT = 8) they are the picture's last,
; of which only the pillars' plates are used, and the bar; without one the picture's last
; two, clear where nothing stands
.if ::SFV_COCKPIT = 0
BAR_HP    = 2 * 2                   ; byte offsets into a row (tools/gen_warden_frame.py)
BAR_WORD  = 12 * 2
BAR_LAMPS = BAR_LOW + 12 * 2
BAR_HITS  = BAR_LOW + 0 * 2
BAR_PACE  = BAR_LOW + 30 * 2
BAR_MS    = 30 * 2
.else
BAR_HP    = 3 * 2
BAR_WORD  = BAR_LOW + 9 * 2
BAR_LAMPS = BAR_LOW + 17 * 2
BAR_HITS  = BAR_LOW + 27 * 2
BAR_PACE  = 0 * 2
BAR_END   = 30 * 2
.endif
BAR_LOW   = 64                      ; the second row
BAR_PIPS  = 5
CLEAR     = 0                       ; the warning's three states, 16 B of words each
CHARGE    = 1
DODGE     = 2

; what the bar will say when the picture being built is up. Clobbers A, X
note_seen:
    .a16
    .i16
    lda z:ES_SFV_GO
    jsr seen_at
    lda z:US_GLOW                   ; the frame's red, in the high byte
    xba
    ora z:US_HP
    sta f:US_SEEN_LONG + 0, x
    lda z:US_HITS
    sta f:US_SEEN_LONG + 2, x
    lda z:US_SHOT
    sta f:US_SEEN_LONG + 4, x
    lda z:US_CYCLE
    sta f:US_SEEN_LONG + 6, x
    rts

; A = a picture's number -> X = its place in US_SEEN. Clobbers A
seen_at:
    .a16
    .i16
    and #3
    asl a
    asl a
    asl a
    tax
    rts

cockpit:
    .a16
    .i16
    lda z:ES_SFV_TEXTON             ; the last rows still wait
    bne @out
    lda z:ES_SFV_SHOWN
    cmp z:US_DRAWN
    bne :+
@out:
    .a16
    rts
:   sta z:US_DRAWN
    dec a                           ; the picture that is up
    jsr seen_at
    lda f:US_SEEN_LONG + 0, x
    pha                             ; WIDTH-RISK: A16 push, pulled where it is used
    and #$00FF
    sta z:US_S                      ; health
    pla
    and #$FF00
    sta z:US_K                      ; not 0: the frame is red
    lda f:US_SEEN_LONG + 2, x
    pha                             ; WIDTH-RISK: A16 pushes, A16 pulls: hits,
    lda f:US_SEEN_LONG + 4, x
    pha                             ;   the shot,
    lda f:US_SEEN_LONG + 6, x
    pha                             ;   the cycle
.if ::SFV_COCKPIT = 0
    ; ---- the last row clear, or with the red edge of a hit -----------------------------
    lda z:US_K
    beq :+
    lda #2
:   tax
    lda f:cell_edge, x
    sta z:US_C
    ldx #(28 * 2)                   ; the picture's 28 cells
:   sta f:ES_SFV_TEXT_LONG + BAR_LOW + BAR_HP - 2, x
    dex
    dex
    bne :-
.endif
    ; ---- health: a lamp a point, red when two or fewer are left ---------------------
    ldy #0                          ; Y = the lamp
    ldx #BAR_HP
@pip:
    .a16
    lda #0
    cpy z:US_S
    bcs :+
    lda z:US_S
    cmp #3
    lda #(1 * 2)
    bcs :+
    lda #(2 * 2)
:   phx
    tax
    lda f:cell_bead, x
    plx
    sta f:ES_SFV_TEXT_LONG + BAR_LOW, x
    inx
    inx
    iny
    cpy #BAR_PIPS
    bcc @pip
    ; ---- the warning: US_K lamps of eight in US_C's colour ----------------------------
    stz z:US_K
    stz z:US_C
    ply                             ; the cycle
    pla                             ; the shot. 48 .. 17: on its way to where you were
    cmp #17
    bcc @charge
    ldx #DODGE
    stx z:US_C
    sta z:US_T
    lda #(48 + 4)
    sec
    sbc z:US_T
    lsr a
    lsr a
    sta z:US_K
    bra @warn
@charge:
    .a16
    tya                             ; 20 .. 31: the chest lights up
    sec
    sbc #20
    cmp #12
    bcs @warn
    sta z:US_K
    lsr a
    lsr a
    eor #$FFFF
    sec
    adc z:US_K                      ; n - n / 4
    sta z:US_K
    lda #CHARGE
    sta z:US_C
@warn:
    .a16
    lda z:US_C
    asl a
    asl a
    asl a
    asl a
    tax
    ldy #0
:   lda f:cell_warning, x
    phx
    tyx
    sta f:ES_SFV_TEXT_LONG + BAR_WORD, x
    plx
    inx
    inx
    iny
    iny
    cpy #16
    bcc :-
    lda z:US_C
.if ::SFV_COCKPIT = 0
    beq @numbers                    ; no warning, no lamps: the scene is clear
.endif
    asl a
    tax
    lda f:cell_segment, x
    sta z:US_S                      ; lit
    lda f:cell_segment
    sta z:US_T                      ; dark
    ldx #0
    ldy #0
@segment:
    .a16
    cpy z:US_K
    lda z:US_S
    bcc :+
    lda z:US_T
:   sta f:ES_SFV_TEXT_LONG + BAR_LAMPS, x
    inx
    inx
    iny
    cpy #8
    bcc @segment
    ; ---- the numbers ----------------------------------------------------------------------
@numbers:
    .a16
    pla
    cmp #100
    bcc :+
    lda #99
:   ldx #(BAR_HITS + 2)
    jsr put_digit
    jsr put_digit
.if ::SFV_COCKPIT = 0
    lda f:ES_SFV_DIAG_LONG + SFV_D_CLOCKS
    jsr sffx_hundredths
    ldx #(BAR_MS + 2)               ; whole ms: the hundredths are written over
    jsr put_digit
    jsr put_digit
    ldx #(BAR_MS + 2)
.else
    lda f:ES_SFV_DIAG_LONG + SFV_D_END + 4  ; the line the last write was over, at worst
    ldx #(BAR_END + 2)
.endif
    jsr put_digit
    jsr put_digit
    lda f:ES_SFV_DIAG_LONG + SFV_D_RATE
    ldx #(BAR_PACE + 2)
    jsr put_digit
    jsr put_digit
    lda #1
    sta z:ES_SFV_TEXTON
    rts

; A's last digit at X; out: A = A / 10, X one cell to the left. The two rows have their
; own digits: the panel's edge runs through the tiles
put_digit:
    .a16
    .i16
    sta z:US_T
    sta a:SFFX_MULA
    lda #((25 << 8) + 154)            ; 6,554 = 65,536 / 10, up
    sta a:SFFX_MULB
    lda a:SFFX_MULR + 2             ; A / 10, right below 16,384
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    asl a
    asl a
    adc 1, s
    asl a                           ; x 10
    eor #$FFFF
    sec
    adc z:US_T                      ; the rest
    asl a
    phx                             ; WIDTH-RISK: I16 push, I16 pull
    cpx #BAR_LOW
    tax
    lda f:cell_digit_lo, x
    bcs :+
    lda f:cell_digit_hi, x
:   plx
    sta f:ES_SFV_TEXT_LONG, x
    dex
    dex
    pla
    rts

    COCKPIT_CELLS
.endscope
