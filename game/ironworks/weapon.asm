; =============================================================================
; weapon.asm - what is in the hands, and what a shot does
; =============================================================================
; TICK: ok -- a step is 1/30 s on every console (clock, scenes/play.asm), not a display frame
weapon_step:
    .a16
    .i16
    lda a:US_TACKS                  ; the tacker presses a few of its own: never quite empty
    cmp #TACKS_OWN
    bcs :+
    lda z:US_STEPS
    and #15
    bne :+
    inc a:US_TACKS
:
    lda a:US_NOISE
    beq :+
    dec a:US_NOISE
:   lda a:US_GT
    cmp #200
    bcs :+
    inc a:US_GT
:   lda a:US_SWAP
    beq @hold
    dec a:US_SWAP
    lda a:US_SWAP
    cmp #(SWAP_STEPS / 2)
    bne :+
    lda a:US_GUN                    ; out of sight: the other one
    eor #GUN_B
    sta a:US_GUN
    lda #B_PERIOD
    sta a:US_GT
:   rts
@hold:
    .a16
    lda z:US_PRESS
    and #JOY_SELECT
    beq :+
    lda a:US_GUNS
    cmp #3
    bne :+
    jmp weapon_swap
:   lda a:US_GUN
    bne @breaker
    ; ---- the tacker: as long as the button is held -------------------------------------
    lda z:US_PAD
    and #JOY_B
    beq @x
    lda a:US_GT
    cmp #T_PERIOD
    bcc @x
    lda a:US_TACKS
    beq @dry
    dec a:US_TACKS
    SND shot_t
    jsr shot_made
    jmp shoot_line
@breaker:
    .a16
    lda a:US_GT
    cmp #11
    bne :+
    SND load_b
:   lda z:US_PAD
    and #JOY_B
    beq @x
    lda a:US_GT
    cmp #B_PERIOD
    bcc @x
    lda a:US_CHARGES
    beq @dry
    dec a:US_CHARGES
    SND shot_b
    jsr shot_made
    jmp shoot_cone
@dry:
    .a16
    lda z:US_PRESS
    and #JOY_B
    beq @x
    SND dry
    lda a:US_GUNS                   ; the other one, if there is something in it
    cmp #3
    bne @x
    lda a:US_TACKS
    ora a:US_CHARGES
    bne weapon_swap
@x: .a16
    rts

weapon_swap:
    .a16
    .i16
    lda #SWAP_STEPS
    sta a:US_SWAP
    rts

shot_made:
    .a16
    .i16
    stz a:US_GT
    inc a:US_SHOTS
    lda #8
    sta a:US_NOISE
    rts

; the player's place in the ray's words, at the height of the hands: what a machine is hit by
shot_from:
    .a16
    .i16
    lda z:US_PX
    sta z:FPW_X
    lda z:US_PZ
    sta z:FPW_Z
    lda z:US_EYE
    sec
    sbc #(6 * UNIT)
    sta z:FPW_Y
    rts

; X = a machine: is it in front? Out: C = 0: yes; US_D = how far ahead, US_K = how far aside
; (half coordinates). Clobbers A, US_T, US_DX, US_DZ
ahead:
    .a16
    .i16
    lda a:US_A_STATE, x             ; (one that fell in this very step)
    cmp #A_DIE
    jcs @no
    lda a:US_A_BIT, x
    and z:US_VIS
    jeq @no
    HALF_DIFF {a:US_A_X, x}, z:US_PX, z:US_DX
    HALF_DIFF {a:US_A_Z, x}, z:US_PZ, z:US_DZ
    SFFX_MUL14 z:US_DX, z:US_S
    sta z:US_T
    SFFX_MUL14 z:US_DZ, z:US_C
    clc
    adc z:US_T
    sta z:US_D
    bmi @no
    cmp #SHOT_FAR
    bcs @no
    SFFX_MUL14 z:US_DZ, z:US_S
    sta z:US_T
    SFFX_MUL14 z:US_DX, z:US_C
    sec
    sbc z:US_T
    ABS16
    sta z:US_K
    lda a:US_A_KIND, x              ; the Warden is wider
    cmp #WARDEN
    bne :+
    lda z:US_K
    sec
    sbc #(20 * UNIT / 2)
    bpl @wide
    lda #0
@wide:
    .a16
    sta z:US_K
:   clc
    rts
@no:
    .a16
    sec
    rts

bits:                               ; room -> its bit
    .repeat 16, i
    .word 1 << i
    .endrepeat

; X = a machine: a clear line to it? C = 0: yes. X kept
clear_to:
    .a16
    .i16
    phx
    jsr shot_from
    lda a:US_A_X, x
    sta z:FPW_RX
    lda a:US_A_Z, x
    sta z:FPW_RZ
    jsr actor_middle
    sta z:FPW_RY
    jsr fpw_ray_to
    plx
    rts

; the last machine, x 2, in X: the loops run down from it
last_actor:
    .a16
    .i16
    lda a:US_ZT + ZT_NACTORS
    dec a
    asl a
    tax
    rts

; the tacker: the nearest machine that is nearly straight ahead, or the wall
shoot_line:
    .a16
    .i16
    lda #$FFFF
    sta z:US_ME
    lda #SHOT_FAR
    sta z:US_YY
    ldy #0
@look:
    .a16
    ldx a:US_LIVE, y
    bmi @looked
    iny
    iny
    jsr ahead
    bcs @look
    lda z:US_D                      ; a little help, wider far away: 1 in 32
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    clc
    adc #(22 * UNIT / 2)
    cmp z:US_K
    bcc @look
    lda z:US_D
    cmp z:US_YY
    bcs @look
    sta z:US_YY
    stx z:US_ME
    bra @look
@looked:
    .a16
    ldx z:US_ME
    bmi @wall
    jsr clear_to
    bcs @wall
    lda #T_DAMAGE
    jmp actor_hurt
@wall:
    .a16
    stz z:US_N
    jmp shoot_wall

; US_N = an angle off the middle: a spark where that line ends. It runs from the eye through the
; aiming mark, so the spark lies on the mark however far the wall is; a pixel of scatter round it
shoot_wall:
    .a16
    .i16
    jsr shot_from
    jsr eye_height                  ; as the picture has it, with the walk's bob
    lda z:US_K
    sta z:FPW_Y
    jsr random
    and #127
    sec
    sbc #64
    clc
    adc z:US_YAW
    clc
    adc z:US_N
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    jsr sffx_sin
    .repeat 5
    ASR16
    .endrepeat
    sta z:FPW_RX
    pla
    jsr sffx_cos
    .repeat 5
    ASR16
    .endrepeat
    sta z:FPW_RZ
    jsr random
    and #7
    sec
    sbc #(IW_MARK_FALL + 4)
    sta z:FPW_RY
    lda #64
    jsr fpw_ray_go
    bcc @x                          ; into the distance
    jsr fpw_ray_near
    lda #FXK_SPARK
    jsr flare
    jsr random
    and #3
    bne @x
    SND ric
@x: .a16
    rts

CONE_FAR  = 330 * UNIT / 2
CONE_SIDE = 13 * 100                ; the outer two sparks: 7 degrees off
; the breaker: all that stands in the cone, less the farther
shoot_cone:
    .a16
    .i16
    stz z:US_N                      ; how many it met
    ldy #0
@look:
    .a16
    ldx a:US_LIVE, y
    bmi @looked
    iny
    iny
    phy                             ; WIDTH-RISK: I16 push, pulled at @next
    jsr ahead
    bcs @next
    lda z:US_D
    lsr a
    lsr a
    lsr a
    clc
    adc #(24 * UNIT / 2)
    cmp z:US_K
    bcc @next
    lda z:US_D                      ; how much: 90 close, 4 less every 16 units
    cmp #CONE_FAR
    bcs @next
    pha                             ; WIDTH-RISK: A16 push, pulled on both arms
    jsr clear_to
    pla
    bcs @next
    xba
    and #$00FF
    asl a
    asl a
    sta z:US_T
    lda #90
    sec
    sbc z:US_T
    inc z:US_N
    jsr actor_hurt
@next:
    .a16
    ply
    bra @look
@looked:
    .a16
    lda z:US_N
    bne :+
    stz z:US_N
    jsr shoot_wall
:   lda #CONE_SIDE
    sta z:US_N
    jsr shoot_wall
    lda #.loword(-CONE_SIDE)
    sta z:US_N
    jmp shoot_wall

; ---- the player is hit --------------------------------------------------------------------
HURT_BOLT  = 0                      ; rows of hurt_by: easy, normal, hard
HURT_CLAW  = 6
HURT_SLIME = 12
HURT_ORB   = 18
HURT_SLAM  = 24
hurt_by:
    .word 5, 8, 14
    .word 8, 13, 22
    .word 3, 5, 8
    .word 9, 15, 22
    .word 14, 24, 34

; A = HURT_*. Clobbers A, X
player_hurt:
    .a16
    .i16
    sta z:US_T
    lda f:US_OPT_LONG + OPT_SKILL
    asl a
    clc
    adc z:US_T
    tax
    lda z:US_MODE
    cmp #MODE_PLAY
    bne @x
    lda #RED_STEPS
    sta a:US_GLOW
    lda a:US_HP
    sec
    sbc f:hurt_by, x
    beq @dead
    bmi @dead
    sta a:US_HP
    lda a:US_OUCH
    bne @x
    lda #12
    sta a:US_OUCH
    SND hurt
@x: .a16
    rts
@dead:
    .a16
    stz a:US_HP
    inc a:US_DEATHS
    SND die
    lda #MODE_DEAD
    jmp set_mode
