; =============================================================================
; warden.asm - the boss: it goes its round, charges, says so, and shoots where the player is going
; =============================================================================
; It hovers on a path of its own (TB_ROUND, about the middle of its floor), so it needs no
; floor, no walls and no way. At half its health the armour goes: it is faster, and three orbs
; leave it at once.
MIDDLE_X   = 384 * UNIT
MIDDLE_Z   = (96 << 3) * UNIT
CHARGE_IN  = 31                     ; steps a charge takes: its sound is as long
AIM_AT     = 23                     ; ...the step in which it takes aim: from here on, dodge
ORB_FAST   = 15 * UNIT
DRIFT      = 3 << 8                 ; places of its round a step
FALLS_IN   = 130                    ; steps from its death to the result

warden_health: .word 900, 1400, 2000
warden_rests:  .word 62, 48, 36     ; steps between two charges, by skill

warden_does:
    .word actor_rest, actor_rest, warden_sleep, warden_goes, warden_charges, warden_shoots, warden_reels, warden_falls, actor_rest

; What lies on its floor comes back every 20 seconds, but not the repairs: nobody runs dry for good
warden_store:
    .a16
    .i16
    lda a:US_ZONE
    beq @x
    dec a:US_REFILL
    bne @x
    lda #REFILL_IN
    sta a:US_REFILL
    lda a:US_ZT + ZT_NITEMS
    dec a
    asl a
    tax
@one:
    .a16
    phx
    txa
    asl a
    asl a
    adc a:US_ZT + ZT_ITEMS
    tax
    lda f:iwf_tab + 0, x
    plx
    cmp #(I_TACKS / 2)
    bcc :+
    lda a:US_I_WAS, x
    sta a:US_I_ON, x
:   dex
    dex
    bpl @one
@x: .a16
    rts
REFILL_IN = 20 * 30

warden_leads: .word lead_some, lead_all, lead_all

; as it is loaded
warden_new:
    .a16
    .i16
    lda #(20 * 30)
    sta a:US_REFILL
    stz a:US_SIGN
    stz a:US_ROUND
    stz a:US_RAGE
    stz a:US_UNSEEN
    lda f:US_OPT_LONG + OPT_SKILL
    asl a
    tax
    lda f:warden_health, x
    sta a:US_FULL
    rts

; it waits until the player has come in
warden_sleep:
    .a16
    .i16
    ldx z:US_ME
    lda a:US_FULL
    sta a:US_A_HP, x
    jsr warden_moves
    lda z:US_PZ
    cmp #((60 << 3) * UNIT)
    bcc :+
    lda #A_WALK
    jsr actor_now
    SAY IW_T_WARDEN
    SND warden_sight
    lda #Song::warden
    jsr song_wanted
:   rts

; on its round; US_A_COOL counts to the next charge
warden_goes:
    .a16
    .i16
    ldx z:US_ME
    jsr warden_moves
    jsr warden_faces
    lda a:US_A_T, x
    and #3
    bne :+
    jsr actor_sees
:   phx
    lda f:US_OPT_LONG + OPT_SKILL
    asl a
    tax
    lda f:warden_rests, x
    plx
    ldy a:US_RAGE
    beq :+
    lsr a                           ; 5/8 of the time
    sta z:US_T
    lsr a
    lsr a
    clc
    adc z:US_T
:   cmp a:US_A_T, x
    bcs @x
    lda a:US_A_SEE, x
    beq @x                          ; the player is behind something: it goes on
    lda #A_WIND
    jsr actor_now
    lda #IW_T_CHARGE
    sta a:US_SIGN
    lda #SFX::warden_charge
    jmp sound_from
@x: .a16
    rts

warden_charges:
    .a16
    .i16
    ldx z:US_ME
    jsr warden_faces
    lda a:US_A_T, x
    cmp #AIM_AT
    bne :+
    lda #IW_T_DODGE                 ; it has taken aim
    sta a:US_SIGN
    phx                             ; at where the player will be who just runs on
    lda f:US_OPT_LONG + OPT_SKILL
    asl a
    tax
    lda z:US_MVX
    jsr (warden_leads, x)
    clc
    adc z:US_PX
    sta a:US_AIM
    lda z:US_MVZ
    jsr (warden_leads, x)
    clc
    adc z:US_PZ
    sta a:US_AIM + 2
    plx
    rts
:   cmp #CHARGE_IN
    bcc @x
    lda #A_ATTACK
    jsr actor_now
    lda #SFX::warden_shot
    jsr sound_from
    jsr warden_orb
    lda a:US_RAGE
    beq @x
    ; ---- and one to each side of it: a third of the way across --------------------------
    lda a:US_AIM
    pha                             ; WIDTH-RISK: A16 pushes, A16 pulls
    lda a:US_AIM + 2
    pha
    ldx z:US_ME
    HALF_DIFF a:US_AIM, {a:US_A_X, x}, z:US_DX
    HALF_DIFF a:US_AIM + 2, {a:US_A_Z, x}, z:US_DZ
    lda z:US_DX                     ; (a third of the whole = 2/3 of a half: take 1/2 + 1/8)
    jsr warden_third
    sta z:US_N
    lda z:US_DZ
    jsr warden_third
    sta z:US_YY
    lda 3, s
    clc
    adc z:US_YY
    sta a:US_AIM
    lda 1, s
    sec
    sbc z:US_N
    sta a:US_AIM + 2
    jsr warden_orb
    lda 3, s
    sec
    sbc z:US_YY
    sta a:US_AIM
    lda 1, s
    clc
    adc z:US_N
    sta a:US_AIM + 2
    jsr warden_orb
    pla
    pla
@x: .a16
    rts
warden_third:
    .a16
    .i16
    ASR16
    sta z:US_T
    ASR16
    ASR16
    clc
    adc z:US_T
    rts

; an orb from its chest to US_AIM, at the height of the player's. Clobbers A, X, Y
warden_orb:
    .a16
    .i16
    ldx z:US_ME
    lda a:US_A_YAW, x
    jsr sffx_sin
    .repeat 5
    ASR16
    .endrepeat
    clc
    adc a:US_A_X, x
    sta z:FPW_X
    lda a:US_A_YAW, x
    jsr sffx_cos
    .repeat 5
    ASR16
    .endrepeat
    clc
    adc a:US_A_Z, x
    sta z:FPW_Z
    lda a:US_A_Y, x
    sta z:FPW_Y
    lda a:US_AIM
    sta z:FPW_RX
    lda a:US_AIM + 2
    sta z:FPW_RZ
    lda z:US_PY
    clc
    adc #(44 * UNIT)
    sta z:FPW_RY
    lda z:US_N
    pha                             ; WIDTH-RISK: A16 pushes, A16 pulls
    lda z:US_YY
    pha
    lda #ORB_FAST
    sta z:US_K
    jsr launch
    pla
    sta z:US_YY
    pla
    sta z:US_N
    rts

warden_shoots:
    .a16
    .i16
    ldx z:US_ME
    stz a:US_SIGN
    jsr warden_faces
    lda a:US_A_T, x
    cmp #14
    bcc :+
    lda #A_WALK
    jsr actor_now
:   rts

; the armour goes
warden_reels:
    .a16
    .i16
    ldx z:US_ME
    lda a:US_A_T, x
    cmp #40
    bcc :+
    lda #A_WALK
    jmp actor_now
:   and #15
    bne :+
    jmp warden_bursts
:   rts

; Its end is the reward, so it is seen: while a pillar hides it, it drifts on along its round, three seconds
; at most; and the player's eyes follow it
warden_falls:
    .a16
    .i16
    ldx z:US_ME
    stz a:US_SIGN
    HALF_DIFF {a:US_A_X, x}, z:US_PX, z:US_DX
    HALF_DIFF {a:US_A_Z, x}, z:US_PZ, z:US_DZ
    jsr heading
    sec
    sbc z:US_YAW
    ASR16
    ASR16
    ASR16
    clc
    adc z:US_YAW
    sta z:US_YAW
    lda a:US_UNSEEN
    cmp #90
    bcs @here
    jsr actor_looks
    bcc @here
    inc a:US_UNSEEN
    dec a:US_A_T, x                 ; (its time stands still meanwhile)
    lda a:US_ROUND
    clc
    adc #DRIFT
    sta a:US_ROUND
    jmp warden_moves
@here:
    .a16
    lda a:US_A_Y, x                 ; it comes down
    cmp #(36 * UNIT)
    bcc :+
    sbc #UNIT
    sta a:US_A_Y, x
:   lda a:US_A_T, x
    cmp #70
    bcs :+
    and #15
    bne :+
    jsr warden_bursts
    ldx z:US_ME
:   lda a:US_A_T, x
    cmp #FALLS_IN
    bcc :+
    lda #A_DEAD
    jsr actor_now
    lda z:US_STEPS
    sta a:US_TIME + 2
    lda #Song::victory
    jsr song_wanted
    lda #MODE_END
    jmp set_mode
:   rts

; an explosion somewhere on it
warden_bursts:
    .a16
    .i16
    jsr random
    and #(64 * UNIT - 1)
    sec
    sbc #(32 * UNIT)
    clc
    adc a:US_A_X, x
    sta z:FPW_X
    jsr random
    and #(64 * UNIT - 1)
    sec
    sbc #(32 * UNIT)
    clc
    adc a:US_A_Y, x
    sta z:FPW_Y
    lda a:US_A_Z, x
    sta z:FPW_Z
    lda #FXK_BURST
    jmp flare

; an eighth of the way to its place on the round. X kept
warden_moves:
    .a16
    .i16
    lda a:US_RAGE
    beq :+
    lda #80
:   clc
    adc #128                        ; once round in 17 seconds, then in 10
    adc a:US_ROUND
    sta a:US_ROUND
    phx
    xba
    and #$00FF
    asl a
    asl a
    asl a
    tax
    lda f:TB_ROUND + 0, x
    clc
    adc #MIDDLE_X
    sta z:US_DX
    lda f:TB_ROUND + 2, x
    clc
    adc #MIDDLE_Z
    sta z:US_DZ
    lda f:TB_ROUND + 4, x
    plx
    sec
    sbc a:US_A_Y, x
    ASR16
    ASR16
    ASR16
    clc
    adc a:US_A_Y, x
    sta a:US_A_Y, x
    lda z:US_DX
    sec
    sbc a:US_A_X, x
    ASR16
    ASR16
    ASR16
    clc
    adc a:US_A_X, x
    sta a:US_A_X, x
    lda z:US_DZ
    sec
    sbc a:US_A_Z, x
    ASR16
    ASR16
    ASR16
    clc
    adc a:US_A_Z, x
    sta a:US_A_Z, x
    rts

warden_faces:
    .a16
    .i16
    jsr actor_gap
    jsr heading
    jmp actor_turns

; X = it, A = how hard it is hit. The bar over the picture's edge shows what is left
warden_hurt:
    .a16
    .i16
    sta z:US_T
    lda a:US_A_STATE, x
    cmp #A_SLEEP
    beq @x                          ; not yet
    cmp #A_PAIN
    beq @x
    lda a:US_A_HP, x
    sec
    sbc z:US_T
    sta a:US_A_HP, x
    beq @dies
    bmi @dies
    asl a                           ; half of it gone?
    cmp a:US_FULL
    bcs @hit
    lda a:US_RAGE
    bne @hit
    inc a:US_RAGE
    stz a:US_SIGN
    lda #A_PAIN
    jsr actor_now
    lda #2                          ; two commands for the band: main.asm sends them
    sta f:US_WILDER_LONG
    lda #SFX::warden_phase
    jmp sound_from
@hit:
    .a16
    jsr random
    and #3
    bne @x
    lda #SFX::warden_pain
    jmp sound_from
@dies:
    .a16
    stz a:US_A_HP, x
    lda #A_DIE
    jsr actor_now
    inc a:US_KILLS
    stz a:US_SIGN
    phx
    ldx #(SHOTS_MAX * 2 - 2)        ; what still flies goes out with it
:   stz a:US_S_T, x
    dex
    dex
    bpl :-
    plx
    lda #SFX::warden_die
    jmp sound_from
@x: .a16
    rts

; X = it -> A = its pose x 4: tools/gen_iwf.py, POSE_WARDEN
warden_pose:
    .a16
    .i16
    lda a:US_A_STATE, x
    cmp #A_WIND
    bne :+
    lda #16
    bra @rage
:   cmp #A_ATTACK
    bne :+
    lda #17
@rage:
    .a16
    ldy a:US_RAGE
    beq @four
    clc
    adc #(23 - 16)
    bra @four
:   cmp #A_PAIN
    bne :+
    lda #18
    bra @four
:   cmp #A_DIE
    bcc @hovers
    bne :+
    lda a:US_A_T, x                 ; 19..22
    lsr a
    lsr a
    lsr a
    lsr a
    cmp #4
    bcc :++
:   lda #3
:   clc
    adc #19
    bra @four
@hovers:
    .a16
    lda z:US_STEPS
    lsr a
    lsr a
    and #7
    ldy a:US_RAGE
    beq @four
    clc
    adc #8
@four:
    .a16
    asl a
    asl a
    rts
