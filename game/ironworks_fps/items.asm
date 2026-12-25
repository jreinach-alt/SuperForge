; =============================================================================
; items.asm - what lies about, the doors that ask for something, the switch, the slime
; =============================================================================
ITEM_NEAR = 34 * UNIT

items_load:
    .a16
    .i16
    ldx #(24 * 2 - 2)
:   stz a:US_I_ON, x
    dex
    dex
    bpl :-
    ldy #0
    ldx a:US_ZT + ZT_ITEMS
@one:
    .a16
    lda f:iwf_tab + 2, x
    sta z:FPW_X
    lda f:iwf_tab + 4, x
    sta z:FPW_Z
    phx
    jsr room_at
    jsr room_bit
    sta a:US_I_ON, y
    sta a:US_I_WAS, y
    pla
    clc
    adc #8
    tax
    iny
    iny
    tya
    lsr a
    cmp a:US_ZT + ZT_NITEMS
    bcc @one
    rts

; TICK: ok -- a step is 1/30 s on every console (clock, scenes/play.asm), not a display frame
items_step:
    .a16
    .i16
    lda a:US_ZT + ZT_NITEMS
    dec a
    asl a
    tax
@one:
    .a16
    lda a:US_I_ON, x
    and z:US_HERE
    beq @next
    phx
    txa
    asl a
    asl a
    adc a:US_ZT + ZT_ITEMS
    tax
    lda f:iwf_tab + 2, x
    sec
    sbc z:US_PX
    clc
    adc #ITEM_NEAR
    cmp #(2 * ITEM_NEAR)
    bcs @far
    lda f:iwf_tab + 4, x
    sec
    sbc z:US_PZ
    clc
    adc #ITEM_NEAR
    cmp #(2 * ITEM_NEAR)
    bcs @far
    lda f:iwf_tab + 6, x            ; and on this floor
    asl a
    asl a
    asl a
    asl a
    asl a
    sec
    sbc z:US_PY
    clc
    adc #(48 * UNIT)
    cmp #(96 * UNIT)
    bcs @far
    lda f:iwf_tab + 0, x
    asl a
    tax
    jsr (item_gives, x)
    bcs @far                        ; no use for it now
    plx
    stz a:US_I_ON, x
    bra @next
@far:
    .a16
    plx
@next:
    .a16
    dex
    dex
    bpl @one
    rts

item_gives:
    .word give_health, give_big, give_tacks, give_charges, give_key, give_breaker

; US_T = how much more, US_K = at most; A = what there is -> A = the sum; C = 1: full already
more:
    .a16
    .i16
    cmp z:US_K
    bcs @x
    adc z:US_T
    cmp z:US_K
    bcc @x
    lda z:US_K
    clc
@x: .a16
    rts

give_health:
    .a16
    .i16
    lda #25
    ldx #HP_FULL
    bra give_hp
give_big:
    .a16
    .i16
    lda #100
    ldx #HP_MOST
give_hp:
    .a16
    .i16
    sta z:US_T
    stx z:US_K
    lda a:US_HP
    jsr more
    bcs :+
    sta a:US_HP
    SAY IW_T_GOT_HEALTH
    SND health_get
    clc
:   rts
give_tacks:
    .a16
    .i16
    lda #50
    sta z:US_T
    lda #TACKS_MOST
    sta z:US_K
    lda a:US_TACKS
    jsr more
    bcs :+
    sta a:US_TACKS
    SAY IW_T_GOT_TACKS
    SND ammo_get
    clc
:   rts
give_charges:
    .a16
    .i16
    lda #8
    sta z:US_T
    lda #CHARGES_MOST
    sta z:US_K
    lda a:US_CHARGES
    jsr more
    bcs :+
    sta a:US_CHARGES
    SAY IW_T_GOT_CHARGES
    SND ammo_get
    clc
:   rts
give_key:
    .a16
    .i16
    lda #1
    sta a:US_KEY
    SAY IW_T_GOT_KEY
    SND key_get
    clc
    rts
give_breaker:
    .a16
    .i16
    lda #8
    sta z:US_T
    lda #CHARGES_MOST
    sta z:US_K
    lda a:US_CHARGES
    jsr more
    sta a:US_CHARGES
    lda a:US_GUNS
    ora #2
    sta a:US_GUNS
    lda a:US_GUN
    bne :+
    jsr weapon_swap
:   SAY IW_T_GOT_BREAKER
    SND gun_get
    clc
    rts

; ---- a door that does not open by itself. X = its row, Y = the door x 2; the player is near --
door_asks:
    .a16
    .i16
    lda z:US_N
    bit #DOOR_KEY
    beq :+
    lda a:US_KEY
    bne @opens
    lda #IW_T_NEED_KEY
    bra @no
:   bit #DOOR_SWITCHED
    beq @hidden
    lda a:US_SWITCH
    bne @opens
    lda #IW_T_NEED_SWITCH
@no:
    .a16
    sta z:US_T                      ; it says so when it is tried: USE, or walked against
    lda z:US_PRESS
    and #JOY_A
    bne :+
    lda z:US_PBF
    and #(FPW_B_HITX | FPW_B_HITZ)
    beq @x
    lda a:US_MSGT
    bne @x
:   lda z:US_T
    jsr say
    SND door_locked
@x: .a16
    rts
@hidden:
    .a16
    lda z:US_PRESS                  ; a wall that is none: USE finds it
    and #JOY_A
    beq @x
    lda a:FPW_D_STATE, y
    bne @x
    inc a:US_SECRETS
    SAY IW_T_SECRET
    SND secret
@opens:
    .a16
    tyx
    jsr fpw_door_open
    bcc @x
door_sounds:
    .a16
    .i16
    SND door_open
    rts

; ---- the switch on the wall ----------------------------------------------------------------
SWITCH_NEAR = 72 * UNIT
; TICK: ok -- a step is 1/30 s on every console (clock, scenes/play.asm), not a display frame
switch_step:
    .a16
    .i16
    lda z:US_PRESS
    and #JOY_A
    beq @x
    lda a:US_SWITCH
    bne @x
    lda a:US_ZT + ZT_SWX
    beq @x
    sec
    sbc z:US_PX
    clc
    adc #SWITCH_NEAR
    cmp #(2 * SWITCH_NEAR)
    bcs @x
    lda a:US_ZT + ZT_SWZ
    sec
    sbc z:US_PZ
    clc
    adc #SWITCH_NEAR
    cmp #(2 * SWITCH_NEAR)
    bcs @x
    lda #1
    sta a:US_SWITCH
    SAY IW_T_GATE
    SND switch
@x: .a16
    rts

; ---- where the player stands: slime, the lift ------------------------------------------------
; TICK: ok -- a step is 1/30 s on every console (clock, scenes/play.asm), not a display frame
ground_step:
    .a16
    .i16
    lda a:US_OUCH
    beq :+
    dec a:US_OUCH
:   lda a:US_SINK
    beq :+
    dec a:US_SINK
:   lda z:US_PX
    sta z:FPW_X
    lda z:US_PZ
    sta z:FPW_Z
    jsr fpw_walk_at
    bcs @x
    lda z:US_PBF
    lsr a                           ; only with the feet on it
    bcc @x
    lda z:FPW_FL
    bit #FPW_EXIT
    bne @lift
    bit #FPW_HURT
    beq @x
    lda a:US_SINK
    bne @x
    lda #12
    sta a:US_SINK
    SND sizzle
    lda #HURT_SLIME
    jmp player_hurt
@lift:
    .a16
    SND lift
    lda #LEAD_NEXT
    jmp leave
@x: .a16
    rts

; the walk's own sounds
walk_foot:
    .a16
    .i16
    lda z:US_BOB
    bmi :+
    SND step_a
    rts
:   SND step_b
    rts
walk_landed:
    .a16
    .i16
    lda z:FPW_VY
    cmp #.loword(-(7 * UNIT))       ; not off a kerb
    bcs :+
    SND land
    lda z:US_EYE                    ; the knees give
    sec
    sbc #(10 * UNIT)
    sta z:US_EYE
:   lda #0
    sta z:FPW_VY
    rts

; not through a machine
walk_bodies:
    .a16
    .i16
    lda z:FPW_BX
    clc
    adc z:FPW_VX
    sta z:FPW_X
    lda z:FPW_BZ
    clc
    adc z:FPW_VZ
    sta z:FPW_Z
    ldy #0
@one:
    .a16
    ldx a:US_LIVE, y
    bmi @x
    iny
    iny
    lda a:US_A_X, x
    sta z:US_DX
    lda a:US_A_Z, x
    sta z:US_DZ
    jsr crowds
    bcc @one
    stz z:FPW_VX
    stz z:FPW_VZ
@x: .a16
    rts
