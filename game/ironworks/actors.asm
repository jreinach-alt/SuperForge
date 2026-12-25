; =============================================================================
; actors.asm - the machines: asleep, on their way, striking, hurt, down
; =============================================================================
; X = the machine's number x 2 wherever nothing else is said; US_ME holds it too.
ACTOR_TURN = 15 * 250               ; 1/65,536 of a turn: 21 degrees each time it thinks
AWAKE_MOST = 7
WAKE_FAR   = 14400                  ; 900 units, in half coordinates
CLAW_REACH = 62 * UNIT / 2
CLAW_HITS  = 78 * UNIT / 2
KEEP_FAR   = 380 * UNIT / 2         ; a riveter stops walking up to the player here
FLANK_FROM = 170 * UNIT / 2
FLANK      = 24 << 8                ; 34 degrees
KEEP_NEAR  = 150 * UNIT / 2         ; ...and backs away from here

speeds:     .word 224, 140          ; by kind: 7 and 4.4 units a step (the player walks 7.5, runs 11.5)
health:     .word 90, 60
winds:      .word 9, 12            ; steps between the sign and the blow
said_sight: .word SFX::stoker_sight, SFX::riveter_sight
said_pain:  .word SFX::stoker_pain, SFX::riveter_pain
said_die:   .word SFX::stoker_die, SFX::riveter_die

; the zone's machines, as the level has them for this skill
actors_load:
    .a16
    .i16
    lda f:US_OPT_LONG + OPT_SKILL
    asl a
    tax
    lda f:bits, x
    sta z:US_K                      ; easy 1, normal 2, hard 4
    ldy #0
    ldx a:US_ZT + ZT_ACTORS
@one:
    .a16
    lda f:iwf_tab + 0, x
    asl a
    sta a:US_A_KIND, y
    lda f:iwf_tab + 2, x
    sta a:US_A_X, y
    sta z:FPW_X
    lda f:iwf_tab + 4, x
    sta a:US_A_Z, y
    sta z:FPW_Z
    lda f:iwf_tab + 6, x
    sta a:US_A_YAW, y
    lda f:iwf_tab + 8, x
    and z:US_K
    beq :+
    lda f:iwf_tab + 10, x
    beq :+
    lda #A_WAIT
    bra @state
:   lda f:iwf_tab + 8, x
    and z:US_K
    beq @state                      ; A_NONE
    lda #A_SLEEP
@state:
    .a16
    sta a:US_A_STATE, y
    cmp #1
    lda a:US_MACHINES
    adc #0
    sta a:US_MACHINES
    lda #0
    sta a:US_A_VY, y
    sta a:US_A_T, y
    sta a:US_A_COOL, y
    sta a:US_A_SEE, y
    sta a:US_A_WAY, y
    sta a:US_A_VX, y
    sta a:US_A_VZ, y
    sta a:US_A_TURN, y
    lda #FPW_B_GROUND
    sta a:US_A_BF, y
    phx
    lda a:US_A_KIND, y
    tax
    cpx #WARDEN
    bcs :+
    lda f:health, x
    sta a:US_A_HP, y
:   phy
    jsr fpw_walk_at
    jsr room_at
    ply
    sta a:US_A_ROOM, y
    jsr room_bit
    sta a:US_A_BIT, y
    lda z:FPW_H
    sta a:US_A_Y, y
    pla
    clc
    adc #16
    tax
    iny
    iny
    tya
    lsr a
    cmp a:US_ZT + ZT_NACTORS
    jcc @one
    rts

; A = a room -> A = its bit, or $FFFF for 255. Y kept, X not
room_bit:
    .a16
    .i16
    cmp #16
    bcs :+
    asl a
    tax
    lda f:bits, x
    rts
:   lda #$FFFF
    rts

; The machines that matter in this step, so that nothing below has to look at all of them;
; and the rooms somebody is up in
live_list:
    .a16
    .i16
    lda z:US_ROOM
    asl a
    tax
    lda f:bits, x
    sta z:US_HERE
    stz a:US_AWAKE
    ldy #0
    jsr last_actor
@one:
    .a16
    lda a:US_A_STATE, x
    cmp #A_SLEEP
    bcc @next
    beq @asleep
    cmp #A_DIE
    bcs @next
    inc a:US_AWAKE
    lda a:US_A_BIT, x
    bmi @take                       ; (15 rooms at most: only no room has this bit)
    tsb z:US_HERE
    bra @take
@asleep:
    .a16
    lda a:US_A_BIT, x
    and z:US_VIS
    beq @next
@take:
    .a16
    txa
    sta a:US_LIVE, y
    iny
    iny
@next:
    .a16
    dex
    dex
    bpl @one
    lda #$FFFF
    sta a:US_LIVE, y
    rts

; TICK: ok -- a step is 1/30 s on every console (clock, scenes/play.asm), not a display frame
actors_step:
    .a16
    .i16
    jsr last_actor
@one:
    .a16
    stx z:US_ME
    inc a:US_A_T, x
    lda a:US_A_STATE, x
    phx
    ldy a:US_A_KIND, x
    tax
    cpy #WARDEN
    beq :+
    jsr (actor_does, x)
    bra :++
:   jsr (warden_does, x)
:   plx
    dex
    dex
    bpl @one
    rts

actor_does:
    .word actor_rest, actor_wait, actor_sleep, actor_walk, actor_wind, actor_strike, actor_pain, actor_die, actor_rest

actor_rest:
    .a16
    rts

; A = the new state. X = the machine
actor_now:
    .a16
    .i16
    sta a:US_A_STATE, x
    stz a:US_A_T, x
    rts

actor_wait:
    .a16
    .i16
    ldx z:US_ME
    lda a:US_KEY
    beq :+
    lda a:US_AWAKE
    cmp #AWAKE_MOST
    bcs :+
    inc a:US_AWAKE
    lda #A_WALK
    jsr actor_now
:   rts

; the way to the player: US_DX, US_DZ, US_D (about how far), half coordinates
actor_gap:
    .a16
    .i16
    HALF_DIFF z:US_PX, {a:US_A_X, x}, z:US_DX
    HALF_DIFF z:US_PZ, {a:US_A_Z, x}, z:US_DZ
; US_DX, US_DZ -> A = US_D = the longer + 3/8 of the shorter. X kept
far:
    .a16
    .i16
    lda z:US_DX
    ABS16
    sta z:US_D
    lda z:US_DZ
    ABS16
    cmp z:US_D
    bcc :+
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    lda z:US_D
    sta z:US_T
    pla
    sta z:US_D
    bra :++
:   sta z:US_T
:   lda z:US_T
    lsr a
    lsr a
    sta z:US_T                      ; 1/4...
    lsr a
    clc
    adc z:US_T                      ; ...and 1/8
    clc
    adc z:US_D
    sta z:US_D
    rts

; US_DX, US_DZ -> A = the heading. X kept. Clobbers US_T, US_K, Y
heading:
    .a16
    .i16
    phx
    lda z:US_DX
    ABS16
    sta z:US_T
    lda z:US_DZ
    ABS16
    sta z:US_K
    ora z:US_T
    cmp #(64 << 4)                  ; far: four halvings at once
    bcc @fit
    lda z:US_T
    lsr a
    lsr a
    lsr a
    lsr a
    sta z:US_T
    lda z:US_K
    lsr a
    lsr a
    lsr a
    lsr a
    sta z:US_K
@fit:
    .a16
    lda z:US_T
    ora z:US_K
    cmp #64
    bcc @look
    lsr z:US_T
    lsr z:US_K
    bra @fit
@look:
    .a16
    lda z:US_T                      ; 64 rows of 64 words: x along the rows
    xba
    lsr a
    lsr a
    ora z:US_K
    asl a
    tax
    lda f:TB_ATAN, x
    tay
    lda z:US_DZ
    bpl :+
    tya
    eor #$FFFF
    clc
    adc #((1 << 15) + 1)
    tay
:   tya
    plx
    bit z:US_DX
    bpl :+
    eor #$FFFF
    inc a
:   rts

; does it see the player? C = 0: yes. X kept
actor_looks:
    .a16
    .i16
    lda a:US_A_BIT, x
    and z:US_VIS
    bne :+
    sec
    rts
:   phx
    lda a:US_A_X, x
    sta z:FPW_X
    lda a:US_A_Z, x
    sta z:FPW_Z
    lda a:US_A_Y, x
    clc
    adc #(54 * UNIT)
    sta z:FPW_Y
    lda z:US_PX
    sta z:FPW_RX
    lda z:US_PZ
    sta z:FPW_RZ
    lda z:US_EYE
    sta z:FPW_RY
    jsr fpw_ray_to
    plx
    rts

; ...and it remembers
actor_sees:
    .a16
    .i16
    jsr actor_looks
    lda #0
    rol a
    eor #1
    sta a:US_A_SEE, x
    rts

; Asleep: one look in four steps, if it could see or hear anything at all
actor_sleep:
    .a16
    .i16
    ldx z:US_ME
    txa
    lsr a
    clc
    adc z:US_STEPS
    and #3
    bne @x
    lda a:US_A_BIT, x
    and z:US_VIS
    beq @x
    jsr actor_gap
    cmp #WAKE_FAR
    bcs @x
    lda a:US_NOISE
    bne actor_wakes
    lda z:US_D
    cmp #(120 * UNIT / 2)
    bcc @near
    jsr heading                     ; behind its back? a quarter turn to each side is in front
    sec
    sbc a:US_A_YAW, x
    clc
    adc #(64 << 8)
    bmi @x
@near:
    .a16
    jsr actor_looks
    bcc actor_wakes
@x: .a16
    rts
; Not more than AWAKE_MOST at once: a player who runs through and pulls everything behind him
; would slow the game down. The others wake as soon as one of them is down; one that is hit always does
actor_wakes:
    .a16
    .i16
    lda a:US_AWAKE
    cmp #AWAKE_MOST
    bcc actor_rouse
    rts
actor_rouse:
    .a16
    .i16
    inc a:US_AWAKE
    lda #A_WALK
    jsr actor_now
    lda #20
    sta a:US_A_COOL, x
    phx
    lda a:US_A_KIND, x
    tax
    lda f:said_sight, x
    plx
    jmp sound_from

; ---- on its way -----------------------------------------------------------------------
actor_walk:
    .a16
    .i16
    ldx z:US_ME
    txa
    lsr a
    clc
    adc z:US_STEPS
    sta z:US_T
    lsr a                           ; it thinks every other step. In between it goes on as it
    bcc @thinks                     ;   was going, or, where nobody sees it, waits
    lda a:US_A_BIT, x
    and z:US_VIS
    bne :+
    rts
:   lda a:US_A_VX, x
    sta z:FPW_VX
    lda a:US_A_VZ, x
    sta z:FPW_VZ
    jsr actor_loads
    lda #1
    sta z:US_K
    jmp actor_goes
@thinks:
    .a16
    lda a:US_A_COOL, x
    beq :+
    dec a:US_A_COOL, x
    beq :+
    dec a:US_A_COOL, x
:   lda z:US_T
    and #7
    bne :+
    jsr actor_sees
:   jsr actor_gap
    jsr heading
    sta z:US_YY                     ; where the player is
    lda a:US_A_SEE, x
    beq @unseen
    lda a:US_A_KIND, x
    bne @riveter
    ; ---- a stoker: near enough to strike? ----------------------------------------------
    lda z:US_D
    cmp #CLAW_REACH
    bcs @flank
    jsr actor_level
    bcs @seen
    lda #SFX::stoker_attack
    jsr sound_from
    lda #A_WIND
    jmp actor_now
@flank:
    .a16
    cmp #FLANK_FROM                 ; from afar not straight at the player: one from the left,
    bcc @seen                       ;   the next from the right
    txa
    and #2
    beq :+
    lda #(FLANK * 2)
:   sec
    sbc #FLANK
    clc
    adc z:US_YY
    sta z:US_YY
    bra @seen
@riveter:
    .a16
    lda a:US_A_COOL, x
    bne :+
    lda #A_WIND
    jmp actor_now
:   lda z:US_D
    cmp #KEEP_NEAR
    bcc @back
    cmp #KEEP_FAR
    bcs @seen
    lda a:US_A_WAY, x               ; a good distance: it steps aside now and then
    bne @seen
    lda z:US_YY
    jsr actor_turns
    jsr random
    and #31
    bne :+
    jsr actor_detour
:   jmp actor_stands
@back:
    .a16
    lda z:US_YY
    jsr actor_turns
    lda #.loword(-90)
    sta z:US_K
    jmp actor_moves
@unseen:
    .a16
    lda a:US_A_ROOM, x
    cmp z:US_ROOM
    beq @seen
    jsr actor_way                   ; US_YY = towards the way there
@seen:
    .a16
    lda a:US_A_WAY, x
    beq :+
    dec a:US_A_WAY, x
    lda a:US_A_TURN, x
    sta z:US_YY
:   lda z:US_YY
    jsr actor_turns
    phx
    pha                             ; how far off it still faces
    lda a:US_A_KIND, x
    tax
    lda f:speeds, x
    sta z:US_K
    pla
    plx
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    lda a:US_A_BIT, x
    and z:US_VIS
    bne :+
    asl z:US_K
:   pla
    cmp #(40 << 8)                  ; 56 degrees off: it turns first
    bcc :+
    lsr z:US_K
    lsr z:US_K
:   jmp actor_moves

; is the player on about the same floor? C = 0: yes
actor_level:
    .a16
    .i16
    lda z:US_PY
    sec
    sbc a:US_A_Y, x
    clc
    adc #(48 * UNIT)
    cmp #(96 * UNIT)
    rts

; A = the heading it wants. It turns 21 degrees each time. Out: A = how far off it was
actor_turns:
    .a16
    .i16
    sec
    sbc a:US_A_YAW, x
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    clc
    adc #ACTOR_TURN
    cmp #(2 * ACTOR_TURN)
    bcc @there
    lda 1, s
    bmi :+
    lda #ACTOR_TURN
    bra @add
:   lda #.loword(-ACTOR_TURN)
    bra @add
@there:
    .a16
    lda 1, s
@add:
    .a16
    clc
    adc a:US_A_YAW, x
    sta a:US_A_YAW, x
    pla
    ABS16
    rts

; a heading to one side for half a second
actor_detour:
    .a16
    .i16
    jsr random
    and #(1 << 7)
    beq :+
    lda #(1 << 15)
:   clc
    adc #(60 << 8)
    adc a:US_A_YAW, x
    sta a:US_A_TURN, x
    lda #7                          ; thoughts: half a second
    sta a:US_A_WAY, x
    rts

; US_YY = the heading towards the opening that leads to the player's room
actor_way:
    .a16
    .i16
    lda a:US_A_ROOM, x
    cmp #16
    jcs @x
    asl a
    asl a
    asl a
    asl a
    ora z:US_ROOM
    clc
    adc a:US_ZT + ZT_WAYS
    phx
    tax
    lda f:iwf_tab, x
    plx
    and #$00FF
    cmp #255
    jeq @x
    asl a
    asl a
    asl a
    asl a
    clc
    adc a:US_ZT + ZT_PORTALS
    sta z:US_ROW
    ; ---- the near side's point and the far side's, as seen from here ------------------
    txy
    ldx z:US_ROW
    lda f:iwf_tab + 8, x
    cmp a:US_A_ROOM, y
    beq :+
    lda f:iwf_tab + 0, x            ; from the other side: far is near
    sta z:US_N
    lda f:iwf_tab + 2, x
    sta z:US_T
    lda f:iwf_tab + 4, x
    sta z:FPW_X
    lda f:iwf_tab + 6, x
    sta z:FPW_Z
    bra :++
:   lda f:iwf_tab + 4, x
    sta z:US_N
    lda f:iwf_tab + 6, x
    sta z:US_T
    lda f:iwf_tab + 0, x
    sta z:FPW_X
    lda f:iwf_tab + 2, x
    sta z:FPW_Z
:   ; ---- in line with the opening? then through it, else to the point before it --------
    lda f:iwf_tab + 10, x
    bne :+
    lda z:FPW_Z                     ; the way runs along x: how far off in z
    sec
    sbc a:US_A_Z, y
    bra :++
:   lda z:FPW_X
    sec
    sbc a:US_A_X, y
:   clc
    adc #(20 * UNIT)
    cmp #(40 * UNIT)
    bcs :+
    lda z:US_N
    sta z:FPW_X
    lda z:US_T
    sta z:FPW_Z
:   tyx
    HALF_DIFF z:FPW_X, {a:US_A_X, x}, z:US_DX
    HALF_DIFF z:FPW_Z, {a:US_A_Z, x}, z:US_DZ
    jsr heading
    sta z:US_YY
@x: .a16
    rts

; US_K = how fast it goes the way it faces (negative: backwards)
actor_stands:
    .a16
    .i16
    stz z:US_K
actor_moves:
    .a16
    .i16
    lda z:US_K
    asl a
    sta a:SFFX_MULB
    lda a:US_A_YAW, x
    xba
    and #$00FF
    asl a
    phx
    tax
    lda f:TB_SIN15 + 64 * 2, x
    tay
    lda f:TB_SIN15, x
    plx
    sta a:SFFX_MULA
    lda a:SFFX_MULR + 2
    sta z:FPW_VX
    sty a:SFFX_MULA
    lda a:SFFX_MULR + 2
    sta z:FPW_VZ
    jsr actor_loads
    ; ---- not into the player, nor into another machine -----------------------------------
    lda z:FPW_BX
    clc
    adc z:FPW_VX
    sta z:FPW_X
    lda z:FPW_BZ
    clc
    adc z:FPW_VZ
    sta z:FPW_Z
    lda z:US_PX
    sta z:US_DX
    lda z:US_PZ
    sta z:US_DZ
    jsr crowds
    bcs @stop
    ldy #0
@other:
    .a16
    ldx a:US_LIVE, y
    bmi @go
    cpx z:US_ME
    beq @next
    lda a:US_A_X, x
    sta z:US_DX
    lda a:US_A_Z, x
    sta z:US_DZ
    jsr crowds
    bcs @blocked
@next:
    .a16
    iny
    iny
    bra @other
@blocked:
    .a16
    ldx z:US_ME
    lda a:US_A_WAY, x
    bne @stop
    jsr actor_detour
@stop:
    .a16
    stz z:FPW_VX
    stz z:FPW_VZ
@go:
    .a16
    ldx z:US_ME
    lda z:FPW_VX
    sta a:US_A_VX, x
    lda z:FPW_VZ
    sta a:US_A_VZ, x
actor_goes:
    .a16
    .i16
    jsr fpw_move
    ldx z:US_ME
    lda z:FPW_BX
    sta a:US_A_X, x
    sta z:FPW_X
    lda z:FPW_BY
    sta a:US_A_Y, x
    lda z:FPW_BZ
    sta a:US_A_Z, x
    sta z:FPW_Z
    lda z:FPW_VY
    sta a:US_A_VY, x
    lda z:FPW_BF
    sta a:US_A_BF, x
    and #(FPW_B_HITX | FPW_B_HITZ)
    beq :+
    lda a:US_A_WAY, x
    bne :+
    lda z:US_K
    beq :+
    lda a:US_A_T, x                 ; (a wall just brushed does not count)
    and #7
    bne :+
    jsr actor_detour
:   phx
    jsr room_at
    plx
    cmp #255
    beq :+
    cmp a:US_A_ROOM, x
    beq :+
    sta a:US_A_ROOM, x
    phx
    jsr room_bit
    plx
    sta a:US_A_BIT, x
:   rts

; the machine's body into fpw_body's words. X kept
actor_loads:
    .a16
    .i16
    lda a:US_A_X, x
    sta z:FPW_BX
    lda a:US_A_Y, x
    sta z:FPW_BY
    lda a:US_A_Z, x
    sta z:FPW_BZ
    lda a:US_A_VY, x
    sta z:FPW_VY
    lda a:US_A_BF, x
    sta z:FPW_BF
    rts

; FPW_X, FPW_Z = where it would be, FPW_BX, FPW_BZ where it is; US_DX, US_DZ = a body there.
; C = 1: too close, and closer than now. Clobbers A, US_T
CROWD = 40 * UNIT
crowds:
    .a16
    .i16
    lda z:FPW_X
    sec
    sbc z:US_DX
    ABS16
    cmp #CROWD
    bcs @no
    sta z:US_T
    lda z:FPW_Z
    sec
    sbc z:US_DZ
    ABS16
    cmp #CROWD
    bcs @no
    adc z:US_T
    sta z:US_T                      ; how far it would be...
    lda z:FPW_BX
    sec
    sbc z:US_DX
    ABS16
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    lda z:FPW_BZ
    sec
    sbc z:US_DZ
    ABS16
    clc
    adc 1, s
    sta 1, s
    pla
    cmp z:US_T                      ; ...and is: C = 1 when now is farther
    rts
@no:
    .a16
    clc
    rts

; ---- the blow ------------------------------------------------------------------------
actor_wind:
    .a16
    .i16
    ldx z:US_ME
    jsr actor_gap
    jsr heading
    jsr actor_turns
    jsr actor_stands
    phx
    lda a:US_A_KIND, x
    tax
    lda f:winds, x
    plx
    cmp a:US_A_T, x
    jcs @x
    lda #A_ATTACK
    jsr actor_now
    lda a:US_A_KIND, x
    bne @shoots
    jsr actor_gap                   ; still within reach?
    cmp #CLAW_HITS
    jcs @x
    jsr actor_level
    jcs @x
    lda #HURT_CLAW
    jmp player_hurt
@shoots:
    .a16
    lda #SFX::riveter_shot
    jsr sound_from
    lda a:US_A_YAW, x               ; from the end of its arm: 18 units before it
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
    clc
    adc #(46 * UNIT)
    sta z:FPW_Y
    lda f:US_OPT_LONG + OPT_SKILL   ; where the player will be: 0, 8 or 16 steps on
    asl a
    tax
    lda z:US_MVX
    jsr (leads, x)
    clc
    adc z:US_PX
    sta z:FPW_RX
    lda z:US_MVZ
    jsr (leads, x)
    clc
    adc z:US_PZ
    sta z:FPW_RZ
    lda z:US_EYE
    sec
    sbc #(12 * UNIT)
    sta z:FPW_RY
    lda f:bolt_speed, x
    sta z:US_K
    jsr launch
    ldx z:US_ME
    jsr random
    and #31                         ; the next in one to two seconds; one time in four at once
    cmp #8
    bcs :+
    lda #.loword(-24)
:   clc
    adc #30
    sta a:US_A_COOL, x
@x: .a16
    rts
leads: .word lead_none, lead_some, lead_all
lead_all:
    .a16
    asl a
lead_some:
    .a16
    asl a
    asl a
    asl a
    rts
lead_none:
    .a16
    lda #0
    rts
bolt_speed: .word 9 * UNIT, 12 * UNIT, 15 * UNIT

actor_strike:
    .a16
    .i16
    ldx z:US_ME
    jsr actor_stands
    lda a:US_A_T, x
    cmp #9
    bcc :+
    lda #A_WALK
    jsr actor_now
:   rts

actor_pain:
    .a16
    .i16
    ldx z:US_ME
    jsr actor_stands
    lda a:US_A_T, x
    cmp #8
    bcc :+
    lda #A_WALK
    jsr actor_now
:   rts

actor_die:
    .a16
    .i16
    ldx z:US_ME
    jsr actor_stands
    lda a:US_A_T, x
    cmp #12
    bcc :+
    lda #A_DEAD
    jsr actor_now
:   rts

; X = a machine -> A = how high its middle is
actor_middle:
    .a16
    .i16
    lda a:US_A_KIND, x
    cmp #WARDEN
    beq :+
    lda a:US_A_Y, x
    clc
    adc #(44 * UNIT)
    rts
:   lda a:US_A_Y, x
    rts

; ---- hit ---------------------------------------------------------------------------------
; X = the machine, A = how hard
actor_hurt:
    .a16
    .i16
    stx z:US_ME
    pha                             ; WIDTH-RISK: A16 push, pulled below
    inc a:US_HITS
    lda z:US_S                      ; oil, 16 units before it
    .repeat 5
    ASR16
    .endrepeat
    eor #$FFFF
    sec
    adc a:US_A_X, x
    sta z:FPW_X
    lda z:US_C
    .repeat 5
    ASR16
    .endrepeat
    eor #$FFFF
    sec
    adc a:US_A_Z, x
    sta z:FPW_Z
    jsr actor_middle
    sta z:FPW_Y
    lda #FXK_OIL
    jsr flare
    ldx z:US_ME
    lda a:US_A_KIND, x
    cmp #WARDEN
    bne :+
    pla
    jmp warden_hurt
:   lda a:US_A_HP, x
    sec
    sbc 1, s
    sta a:US_A_HP, x
    beq @dies
    bmi @dies
    lda a:US_A_STATE, x
    cmp #A_SLEEP
    bne :+
    jsr actor_rouse
:   pla
    cmp #30
    bcs @flinch                     ; the breaker always tells
    jsr random
    and #3
    beq @flinch
    rts
@flinch:
    .a16
    lda a:US_A_STATE, x
    cmp #A_PAIN
    beq @x
    lda #A_PAIN
    jsr actor_now
    phx
    lda a:US_A_KIND, x
    tax
    lda f:said_pain, x
    plx
    jmp sound_from
@dies:
    .a16
    pla
    lda #A_DIE
    jsr actor_now
    inc a:US_KILLS
    lda a:US_A_KIND, x
    bne :+
    lda #FXK_BURST                  ; a stoker's furnace goes
    jsr flare
    ldx z:US_ME
:   phx
    lda a:US_A_KIND, x
    tax
    lda f:said_die, x
    plx
    jmp sound_from
@x: .a16
    rts

; is a machine standing in the way of a door? In: US_DX, US_DZ = the door's middle. C = 1: yes
; X, Y kept
door_held:
    .a16
    .i16
    phx
    phy
    ldy #0
@one:
    .a16
    ldx a:US_LIVE, y
    bmi @no
    iny
    iny
    lda a:US_A_X, x
    sec
    sbc z:US_DX
    clc
    adc #(76 * UNIT)
    cmp #(152 * UNIT)
    bcs @one
    lda a:US_A_Z, x
    sec
    sbc z:US_DZ
    clc
    adc #(76 * UNIT)
    cmp #(152 * UNIT)
    bcs @one
    lda a:US_A_STATE, x
    cmp #A_WALK
    bcc @one
    ply
    plx
    rts
@no:
    .a16
    ply
    plx
    clc
    rts
