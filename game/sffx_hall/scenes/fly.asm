; =============================================================================
; scenes/fly.asm - the flight: pad -> camera -> display list, once a picture
; =============================================================================
; fly_step and fly_list are repeated in tools/gen_sffx_hall.py (Fly,
; picture_list) in the same integers: tests/test_sffx_hall.py compares the lists
; this writes into cart RAM with that file's, byte for byte.
; TICK: ok -- movement is per PICTURE (two display frames: 30 a second, 25 on a
; PAL console), so a PAL flight is 17% slower: a demo, not a game to be timed.
.scope fly
.include "engine_state_fly.inc"     ; GENERATED - this scene's map
.include "blank_bands.asm"
.include "sffx_view.asm"

enter:
    .a16
    .i16
    stz z:US_ARMED
    stz z:US_PAD
    stz z:US_YAW
    stz z:US_PITCH
    stz z:US_X
    lda #FLY_START_Y
    sta z:US_Y
    lda #FLY_START_Z
    sta z:US_ZL
    stz z:US_ZH
    stz z:US_VTURN
    stz z:US_VLOOK
    stz z:US_VFWD
    stz z:US_VSIDE
    stz z:US_VRISE
    stz z:US_DRAWN
    lda #^font_bin
    ldy #.loword(font_bin)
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
    jsr fly_step
    lda z:ES_SFV_GO
    and #1
    jsr sffx_dl_begin
    jsr fly_list
    jsr sffx_dl_end
    jsr sfv_submit
@text:
    .a16
    jmp text_line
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
    ; ---- x, unless a pillar is there --------------------------------------------
    lda z:US_X
    pha                             ; WIDTH-RISK: A16 pushes, A16 pulls below
    SFFX_MUL14 z:US_S, z:US_VFWD
    clc
    adc z:US_X
    sta z:US_X
    SFFX_MUL14 z:US_C, z:US_VSIDE
    clc
    adc z:US_X
    HALL_CLAMP -FLY_XMAX, FLY_XMAX
    sta z:US_X
    jsr blocked
    pla
    bcs :+
    sta z:US_X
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
    bmi @low
    bne :+
    lda z:US_ZL
    cmp #FLY_ZMIN
    bcs @in
@low:
    .a16
    lda #FLY_ZMIN
    sta z:US_ZL
    stz z:US_ZH
    bra @in
:   cmp #.hiword(FLY_ZMAX)
    bcc @in
    bne @high
    lda z:US_ZL
    cmp #.loword(FLY_ZMAX)
    bcc @in
@high:
    .a16
    lda #.loword(FLY_ZMAX)
    sta z:US_ZL
    lda #.hiword(FLY_ZMAX)
    sta z:US_ZH
@in:
    .a16
    jsr blocked
    pla
    plx
    bcs :+
    sta z:US_ZL
    stx z:US_ZH
:   rts

; Is the camera inside a pillar's clearance? Out: C = 0: yes. Clobbers A
blocked:
    .a16
    .i16
    lda z:US_X
    bpl :+
    eor #$FFFF                      ; |x >> 8| of a negative x is this >> 8, + 1
    xba
    and #$00FF
    inc a
    bra :++
:   xba
    and #$00FF
:   sec
    sbc #(FLY_PILLAR_X - FLY_CLEAR + 1)
    cmp #(2 * FLY_CLEAR - 1)
    bcs @clear
    lda z:US_ZL
    xba
    and #$007F                      ; its place in the bay
    sec
    sbc #(64 - FLY_CLEAR + 1)
    cmp #(2 * FLY_CLEAR - 1)
@clear:
    .a16
    rts

; =============================================================================
; the list. X = the cursor throughout
; =============================================================================
fly_list:
    .a16
    .i16
    SFFX_CMD_FRAME HALL_W, HALL_H, 0
    SFFX_CMD SFFX_PALETTE, 0, 0, HALL_PAL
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
    bpl :+
    dey
:   sty z:SFFX_POSX + 2
    lda z:US_Y
    sta z:SFFX_POSY
    stz z:SFFX_POSY + 2
    lda z:US_ZL
    sta z:SFFX_POSZ
    lda z:US_ZH
    sta z:SFFX_POSZ + 2
    jsr sffx_mtx_view
    SFFX_CMD_PTR SFFX_VIEW, 0, 0
    ; ---- the bays: how much of each, by its distance from the camera's ------------
    lda z:US_ZL
    asl a
    lda z:US_ZH
    rol a
    sta z:US_T                      ; the camera's bay
    stz z:US_K
@bay:
    .a16
    lda z:US_K
    sec
    sbc z:US_T
    bpl :+
    eor #$FFFF
    inc a
:   phx
    ldx #(hall_near - hall_near)
    cmp #2
    bcc :+
    ldx #(hall_mid - hall_near)
    cmp #FLY_MID
    bcc :+
    ldx #(hall_far - hall_near)
:   stx z:US_C
    lda z:US_K
    asl a
    asl a
    clc
    adc z:US_C
    tax
    lda f:hall_near, x
    sta z:ES_SFX_PTR
    lda f:hall_near + 2, x
    sta z:ES_SFX_PTR + 2
    plx
    SFFX_CMD_PTR SFFX_CALL, 0, 0
    inc z:US_K
    lda z:US_K
    cmp #FLY_BAYS
    bcc @bay
    SFFX_CMD SFFX_CALL, 0, 0, HALL_ENDS
    ; ---- the sky, round the camera (its position is still in the block) -------------
    SFFX_CMD SFFX_FOG, 0, 0, HALL_NOFOG
    lda #0
    jsr sffx_mtx_yaw
    SFFX_CMD_PTR SFFX_MODEL, 0, 0
    SFFX_CMD SFFX_CALL, 0, 0, HALL_NIGHT
    ; ---- the crystal ------------------------------------------------------------------
    stz z:SFFX_POSX
    stz z:SFFX_POSX + 2
    lda #(FLY_GEM_Y << 8)
    sta z:SFFX_POSY
    stz z:SFFX_POSY + 2
    lda #.loword(FLY_GEM_Z << 8)
    sta z:SFFX_POSZ
    lda #.hiword(FLY_GEM_Z << 8)
    sta z:SFFX_POSZ + 2
    lda z:ES_SFV_GO
    sta a:SFFX_MULA
    lda #420
    sta a:SFFX_MULB
    lda a:SFFX_MULR
    jsr sffx_mtx_yaw
    SFFX_CMD_PTR SFFX_MODEL, 0, 0
    SFFX_CMD SFFX_CALL, 0, 0, HALL_GEM
    ; ---- three splinters round it --------------------------------------------------------
    lda z:ES_SFV_GO
    sta a:SFFX_MULA
    lda #300
    sta a:SFFX_MULB
    lda a:SFFX_MULR
    sta z:US_T
    stz z:US_K
@splinter:
    .a16
    lda z:US_T
    jsr sffx_sin
    ldy #0
    cmp #(1 << 15)
    bcc :+
    dey
:   ror a                           ; the sign back in: / 2
    sta z:SFFX_POSX
    sty z:SFFX_POSX + 2
    lda z:US_T
    asl a
    jsr sffx_sin
    cmp #(1 << 15)
    ror a
    cmp #(1 << 15)
    ror a
    cmp #(1 << 15)
    ror a
    clc
    adc #(FLY_GEM_Y << 8)
    sta z:SFFX_POSY
    lda z:US_T
    jsr sffx_cos
    ldy #0
    cmp #(1 << 15)
    bcc :+
    dey
:   ror a
    clc
    adc #.loword(FLY_GEM_Z << 8)
    sta z:SFFX_POSZ
    tya
    adc #.hiword(FLY_GEM_Z << 8)
    sta z:SFFX_POSZ + 2
    lda z:US_T
    asl a
    eor #$FFFF
    inc a
    jsr sffx_mtx_yaw
    SFFX_CMD_PTR SFFX_MODEL, 0, 0
    SFFX_CMD SFFX_CALL, 0, 0, HALL_SHARD
    lda z:US_T
    clc
    adc #((85 << 8) + 85)                 ; a third of a turn
    sta z:US_T
    inc z:US_K
    lda z:US_K
    cmp #3
    bcs :+
    jmp @splinter
:   SFFX_CMD SFFX_DRAW, 0, 0, 0
    rts

flames:
    .dword HALL_FLAME0, HALL_FLAME1, HALL_FLAME2, HALL_FLAME3
    HALL_BAY_TABLES

; =============================================================================
; the text line: "22.93MS MAX24.91 30/S L00 OK"
; =============================================================================
T_CHAR = SFV_T_ATTR | (SFV_FONT_TILE - 32)
.macro FLY_CELL col
    sta f:ES_SFV_TEXT_LONG + (SFV_COL0 + (col)) * 2
.endmacro

text_line:
    .a16
    .i16
    lda z:ES_SFV_TEXTON             ; the last one still waits
    bne @out
    lda z:ES_SFV_SHOWN
    cmp z:US_DRAWN
    bne :+
@out:
    .a16
    rts
:   sta z:US_DRAWN
    ldx #0                          ; the words
    ldy #0
:   lda f:line_text, x
    and #$00FF
    clc
    adc #T_CHAR
    phx
    tyx
    sta f:ES_SFV_TEXT_LONG + SFV_COL0 * 2, x
    plx
    iny
    iny
    inx
    cpx #28
    bcc :-
    lda f:ES_SFV_DIAG_LONG + SFV_D_CLOCKS
    ldx #((SFV_COL0 + 0) * 2)
    jsr put_ms
    lda f:ES_SFV_DIAG_LONG + SFV_D_WORST
    ldx #((SFV_COL0 + 11) * 2)
    jsr put_ms
    lda f:ES_SFV_DIAG_LONG + SFV_D_RATE
    ldx #((SFV_COL0 + 17) * 2)
    jsr put_two
    lda f:ES_SFV_DIAG_LONG + SFV_D_LATE
    ldx #((SFV_COL0 + 23) * 2)
    jsr put_two
    ; ---- "OK" only while it is ----------------------------------------------------
    lda f:ES_SFV_DIAG_LONG + SFV_D_LATE
    ora f:ES_SFV_DIAG_LONG + SFV_D_FAILS
    ora f:ES_SFV_DIAG_LONG + SFV_D_SLOW
    beq :+
    lda #T_CHAR + 'N'
    FLY_CELL 26
    lda #T_CHAR + 'O'
    FLY_CELL 27
:   lda #1
    sta z:ES_SFV_TEXTON
    rts

; A = clocks / 1,024 -> "nn.nn" at line offset X. Clobbers A, X, US_T
put_ms:
    .a16
    .i16
    jsr sffx_hundredths
    inx
    inx
    inx
    inx
    inx
    inx
    inx
    inx
    jsr put_digit
    jsr put_digit
    dex                             ; the point
    dex
    jsr put_digit
    bra put_digit
; A = 0..99 at X
put_two:
    .a16
    .i16
    inx
    inx
    jsr put_digit
; A's last digit at X; out: A = A / 10, X one cell to the left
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
    clc
    adc #T_CHAR + '0'
    sta f:ES_SFV_TEXT_LONG, x
    dex
    dex
    pla
    rts

line_text:
    .byte "00.00MS MAX00.00 00/S L00 OK"
.endscope
