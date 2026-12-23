; =============================================================================
; show scene — the machine wakes, the wheel comes forward, docks, runs, rests
; =============================================================================
; One tick a display frame, in this order:
;   PUMP     a drawn picture is handed to the delivery as soon as the last one
;            is on screen; the SA-1 starts the next at once (docs/colossus.md §3)
;   SCRIPT   steps set TARGETS (where the wheel should be, how fast it should
;            turn, how bright the lamps); the pad sets the same targets and
;            holds the script while it is in use
;   MOTION   the wheel follows its targets with weight
;   SMALL    sparks, steam, the keeper; the OAM shadow (sent by the next W3)
.scope show
.include "engine_state_show.inc"    ; GENERATED — this scene's map
.include "blank_bands.asm"
.include "colo_scr.asm"
.assert COLO_M_MAP = 1 && COLO_M_PIN = 2, error, "pump writes these as numbers"

OM_RUN   = 192                  ; full speed: 3 angle units a frame, ~5.7 s a turn
OM_CREEP = 64
Z_DOCK   = 255 << 8
MAN_HOLD = 360
PAL_LIT  = 15
PAL_REST = 3
TOP_T    = 120                  ; TICK: ok — stage 2 puts the script on the timebase

; --- the script: 6 words a step — frames, wheel's place, speed, lamps, event --
ST_LEN = 0
ST_Z   = 2
ST_OM  = 4
ST_PAL = 6
ST_EV  = 8
ST_SIZE = 10
script:
    .word 100, 0,      24,       PAL_REST, 0 ; asleep: something turns far down
    .word 90,  0,      OM_CREEP, PAL_LIT,  1 ; the keeper cranks; the lamps come up
    .word 420, Z_DOCK, 112,      PAL_LIT,  0 ; the wheel comes forward
    .word 50,  Z_DOCK, 0,        PAL_LIT,  0 ; docked: stillness
    .word 600, Z_DOCK, OM_RUN,   PAL_LIT,  1 ; the pinion bites; up to speed
    .word 130, Z_DOCK, 0,        PAL_LIT,  2 ; the brake
    .word 40,  Z_DOCK, 0,        PAL_LIT,  1
    .word 330, 0,      .loword(-80),   PAL_REST, 0 ; back into the bore, lamps down
STEPS = 8

enter:
    .a16
    .i16
    jsr colo_arm
    stz z:US_BUSY
    stz z:US_READY
    stz z:US_JMAP
    stz z:US_MAPR0
    stz z:US_MAPR1
    stz z:US_ZPOS
    stz z:US_ZT
    stz z:US_ANG
    stz z:US_OM
    stz z:US_OMT
    stz z:US_OMF
    stz z:US_DOCK
    stz z:US_STEP
    stz z:US_T
    stz z:US_MAN
    stz z:US_PALT
    stz z:US_TMP
    stz z:US_TMP2
    stz z:US_CRANK
    stz z:US_SPK
    stz z:US_STM
    stz z:US_FRAME
    lda #1
    sta z:US_BUF                ; so the first picture is number 0
    dec z:US_MAPR0
    dec z:US_MAPR1
    lda #$ACE1
    sta z:US_RNG
    ldx #62
:   lda #0
    sta f:US_SL_LONG, x
    dex
    dex
    bpl :-
    ldx #14
:   lda #0
    sta f:US_PL_LONG, x
    dex
    dex
    bpl :-
    ldx #0
    jmp set_step

exit:
    .a16
    .i16
    jmp irq_disarm

tick:
    .a16
    .i16
    inc z:US_FRAME
    jsr pump
    jsr run_script
    jsr motion
    jsr lamps
    jsr sparks
    jsr steam
    jsr fixed_sprites
    rts

; --- set_step: X = the step ----------------------------------------------------
set_step:
    .a16
    .i16
    stx z:US_STEP
    txa
    asl a
    sta z:US_TMP
    asl a
    asl a
    adc z:US_TMP                ; x 10
    tax
    lda f:script + ST_LEN, x
    sta z:US_T
    lda f:script + ST_Z, x
    sta z:US_ZT
    lda f:script + ST_OM, x
    sta z:US_OMT
    lda f:script + ST_PAL, x
    sta z:US_PALT
    lda f:script + ST_EV, x
    beq :+
    ldx #(6 << 8)               ; a breath of steam from the boiler
    ldy #(78 << 8)
    jsr puff
:   rts

; --- run_script: the pad, else the step's clock ---------------------------------
run_script:
    .a16
    .i16
    lda z:ES_INP_CUR
    and #JOY_ANY
    beq @free
    ldx #MAN_HOLD
    stx z:US_MAN
    ldx #PAL_LIT
    stx z:US_PALT
    bit #JOY_UP
    beq :+
    ldx #Z_DOCK
    stx z:US_ZT
:   bit #JOY_DOWN
    beq :+
    stz z:US_ZT
:   bit #JOY_LEFT
    beq :+
    ldx #.loword(-OM_RUN)
    stx z:US_OMT
:   bit #JOY_RIGHT
    beq :+
    ldx #OM_RUN
    stx z:US_OMT
:   lda z:ES_INP_PRESS
    and #JOY_A
    beq :+
    stz z:US_OMT                ; the valve: the brake, and steam
    ldx #(6 << 8)
    ldy #(78 << 8)
    jsr puff
    ldx #(206 << 8)
    ldy #(120 << 8)
    jsr puff
:   rts
@free:
    .a16
    lda z:US_MAN
    beq @auto
    dec z:US_MAN
    bne @rts
    ldx #2                      ; hands off: carry on from "comes forward"
    jmp set_step
@auto:
    .a16
    dec z:US_T
    bne @rts
    ldx z:US_STEP
    inx
    cpx #STEPS
    bcc :+
    ldx #0
:   jmp set_step
@rts:
    .a16
    rts

; --- motion: the wheel follows, with weight -------------------------------------
motion:
    .a16
    .i16
    ; ---- place: a 1/32 approach, at most 3/4 of a step a frame -----------------
    lda z:US_ZT
    cmp z:US_ZPOS
    beq @placed
    bcc @back
    sbc z:US_ZPOS
    jsr @pace
    clc
    adc z:US_ZPOS
    sta z:US_ZPOS
    cmp #Z_DOCK
    bcc @placed
    jsr docked
    bra @placed
@back:
    .a16
    stz z:US_DOCK
    lda z:US_ZPOS
    sec
    sbc z:US_ZT
    jsr @pace
    eor #$FFFF
    sec
    adc z:US_ZPOS
    sta z:US_ZPOS
@placed:
    .a16
    ; ---- speed: 1/2 unit a frame up, 2 down ------------------------------------
    lda z:US_OMT
    sec
    sbc z:US_OM
    beq @turn
    bmi @slower
    ldx z:US_OM
    bmi @quick_up
    lda z:US_FRAME
    and #1
    beq @turn
    inc z:US_OM
    bra @turn
@quick_up:
    .a16
    inc z:US_OM
    bra @turn
@slower:
    .a16
    ldx z:US_OM
    beq :+
    bpl @brake
:   lda z:US_FRAME
    and #1
    beq @turn
    dec z:US_OM
    bra @turn
@brake:
    .a16
    dec z:US_OM
    lda z:US_OM
    cmp z:US_OMT
    beq @turn
    dec z:US_OM
@turn:
    .a16
    lda z:US_ANG
    clc
    adc z:US_OM
    sta z:US_ANG
    ; ---- the throw of the dock dies away ---------------------------------------
    lda z:ES_COLO_SHAKE
    beq @still
    lda z:US_FRAME
    and #1
    bne @still
    lda z:ES_COLO_SHAKE
    eor #$FFFF
    inc a
    bmi :+
    dec a
:   sta z:ES_COLO_SHAKE
@still:
    .a16
    rts
; A = the way still to go -> this frame's share: 1/32, 4 .. 208
@pace:
    .a16
    cmp #(208 << 5)
    bcc :+
    lda #208
    rts
:   cmp #(5 << 5)
    bcc @last
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    rts
@last:
    .a16
    cmp #4
    bcc :+
    lda #4
:   rts

; --- docked: the wheel meets its bearing ----------------------------------------
docked:
    .a16
    .i16
    lda z:US_DOCK
    bne @rts
    inc z:US_DOCK
    lda #4
    sta z:ES_COLO_SHAKE
    stz z:US_OM
    ldx #(30 << 8)
    ldy #(144 << 8)
    jsr puff
    ldx #(180 << 8)
    ldy #(146 << 8)
    jsr puff
    ldx #(66 << 8)
    ldy #(150 << 8)
    jsr puff
    ldx #(140 << 8)
    ldy #(150 << 8)
    jsr puff
    ldy #16
:   phy
    lda #(112 << 8)
    ldx #(150 << 8)
    jsr throw
    ply
    dey
    bne :-
@rts:
    .a16
    rts

; --- lamps: the palette step follows its target; a waking lamp stutters ---------
lamps:
    .a16
    .i16
    lda z:US_FRAME
    and #7
    bne @flick
    lda z:US_PALT
    cmp z:ES_COLO_PALK
    beq @flick
    bcc :+
    inc z:ES_COLO_PALK
    bra @flick
:   dec z:ES_COLO_PALK
@flick:
    .a16
    ; ---- the light on the wheel: deep is dark -------------------------------
    lda z:US_ZPOS
    xba
    and #$00FF
    lsr a
    lsr a
    lsr a
    lsr a
    clc
    adc z:ES_COLO_PALK
    lsr a                       ; 0 (deep, asleep) .. 15
    eor #15
    asl a
    asl a
    asl a
    asl a
    asl a
    sta z:US_TMP
    asl a
    asl a
    adc z:US_TMP                ; x 160
    clc
    adc #ES_R_COLO_COLD_ADDR
    sta f:ES_SM_HDMA_LONG + ES_H_COLO_LIGHT_CH * 16 + 2
    rts

; --- pump: SA-1 -> delivery -> SA-1 ----------------------------------------------
pump:
    .a16
    .i16
    lda z:US_BUSY
    beq @idle
    jsr sa1_poll
    beq :+                      ; still drawing?
    rts
:
    stz z:US_BUSY
    inc z:US_READY
@idle:
    .a16
    lda z:US_READY
    beq @kick
    lda z:ES_COLO_PH
    beq :+                      ; the last picture still on its way?
    rts
:
    lda z:US_BUF
    sta z:ES_COLO_BUF
    lda z:US_JMAP
    sta z:ES_COLO_MODE
    stz z:US_READY
    lda #1
    sta z:ES_COLO_PH            ; the next W1 starts it
@kick:
    .a16
    lda z:US_BUF
    eor #1
    sta z:US_BUF
    sta a:ES_I_COLO_JOB + JB_BUF
    ; ---- the wheel at this distance ------------------------------------------
    lda z:US_ZPOS
    xba
    and #$00FF
    asl a
    asl a
    asl a
    tax
    lda f:colo_zoom_bin + 0, x
    sta a:ES_I_COLO_JOB + JB_WSX
    lda f:colo_zoom_bin + 2, x
    sta a:ES_I_COLO_JOB + JB_WSY
    lda f:colo_zoom_bin + 4, x
    sta a:ES_I_COLO_JOB + JB_WR
    sta z:US_TMP
    lda f:colo_zoom_bin + 6, x
    bne @small
    lda #COLO_WHEEL_CEN
    ldx #COLO_WTEX_BANK
    bra @tex
@small:
    .a16
    lda #COLO_SMALL_CEN
    ldx #COLO_PIN_BANK
@tex:
    .a16
    sta a:ES_I_COLO_JOB + JB_WTEX
    stx a:ES_I_COLO_JOB + JB_WBANK
    ; ---- does this set's tilemap fit the radius? ------------------------------
    ldy #0
    lda z:US_BUF
    asl a
    tax
    lda z:US_TMP
    cmp z:US_MAPR0, x
    beq :+
    sta z:US_MAPR0, x
    iny
:   sty a:ES_I_COLO_JOB + JB_MAP
    tya                         ; COLO_M_MAP = 1
    bne :+
    lda z:US_DOCK               ; the pinion turns only when the wheel has it
    asl a                       ; COLO_M_PIN = 2
:   sta z:US_JMAP
    and #COLO_M_PIN
    sta a:ES_I_COLO_JOB + JB_PON
    lda #0
    cpx #0
    beq :+
    lda #COLO_SET
:   sta a:ES_I_COLO_JOB + JB_MBASE
    ; ---- the angles: the pinion turns 4 times as fast, the other way ----------
    lda z:US_ANG
    xba
    and #$00FF
    sta z:US_TMP                ; ang >> 6, 0-1023
    lda z:US_ANG
    asl a
    rol z:US_TMP
    asl a
    rol z:US_TMP
    lda z:US_TMP
    and #COLO_TURN_MASK
    sta a:ES_I_COLO_JOB + JB_WANG
    lda #0
    sec
    sbc z:US_ANG
    lsr a
    lsr a
    lsr a
    lsr a
    clc
    adc #COLO_PIN_PHASE
    and #COLO_TURN_MASK
    sta a:ES_I_COLO_JOB + JB_PANG
    lda #colo_job_draw
    jsr sa1_call
    bcs @rts
    inc z:US_BUSY
@rts:
    .a16
    rts

; --- rnd: A = 16 random bits ------------------------------------------------------
rnd:
    .a16
    .i16
    lda z:US_RNG
    asl a
    asl a
    asl a
    asl a
    asl a
    asl a
    asl a
    eor z:US_RNG
    sta z:US_RNG
    xba
    and #$00FF
    lsr a
    eor z:US_RNG
    sta z:US_RNG
    xba
    and #$FF00
    eor z:US_RNG
    sta z:US_RNG
    rts

; --- throw: a spark from A = x, X = y (8.8), up and away ---------------------------
throw:
    .a16
    .i16
    ldy z:US_SPK
    phy
    phx
    ldx z:US_SPK
    sta f:US_SX_LONG, x
    pla
    sta f:US_SY_LONG, x
    jsr rnd
    and #((1 << 10) - 1)
    sec
    sbc #((1 << 9) + (3 << 5))
    sta f:US_SVX_LONG, x        ; -2.4 .. 1.6 pixels a frame
    lda z:US_RNG
    xba
    and #$01FF
    clc
    adc #$00C0
    eor #$FFFF
    sta f:US_SVY_LONG, x        ; -0.75 .. -2.75
    lda z:US_RNG
    lsr a
    lsr a
    lsr a
    and #31
    clc
    adc #26
    sta f:US_SL_LONG, x
    pla
    clc
    adc #2
    cmp #(COLO_SPARKS * 2)
    bcc :+
    lda #0
:   sta z:US_SPK
    rts

; --- sparks: throw from the mesh, fly, bounce on the deck, fade -------------------
sparks:
    .a16
    .i16
    lda z:US_DOCK
    beq @fly
    lda z:US_OM
    bpl :+
    eor #$FFFF
    inc a
:   cmp #24
    bcc @fly
    sta z:US_TMP
    lda z:US_OMT                ; braking or changing speed: many
    sec
    sbc z:US_OM
    bpl :+
    eor #$FFFF
    inc a
:   cmp #8
    bcc @steady
    lda z:US_FRAME
    and #1
    beq @fly
    bra @one
@steady:
    .a16
    jsr rnd
    and #$01FF
    cmp z:US_TMP
    bcs @fly
@one:
    .a16
    lda #(COLO_MESH_X << 8)
    ldx #(COLO_MESH_Y << 8)
    jsr throw
@fly:
    .a16
    ldx #((COLO_SPARKS - 1) * 2)
@each:
    .a16
    lda f:US_SL_LONG, x
    bne :+
    jmp @park
:   dec a
    sta f:US_SL_LONG, x
    lda f:US_SVY_LONG, x
    clc
    adc #28                     ; gravity
    sta f:US_SVY_LONG, x
    clc
    adc f:US_SY_LONG, x
    sta f:US_SY_LONG, x
    cmp #(167 << 8)
    bcc @air
    cmp #(176 << 8)
    bcs @air                    ; (past the deck's lip: falls on)
    lda f:US_SVY_LONG, x
    bmi @air
    lsr a
    eor #$FFFF                  ; half of it back
    sta f:US_SVY_LONG, x
    lda #(166 << 8)
    sta f:US_SY_LONG, x
@air:
    .a16
    lda f:US_SVX_LONG, x
    clc
    adc f:US_SX_LONG, x
    sta f:US_SX_LONG, x
    ; ---- the sprite ------------------------------------------------------------
    lda f:US_SY_LONG, x
    xba
    and #$00FF
    cmp #206
    bcs @gone
    clc
    adc #(COLO_Y0 - 4)
    sec
    sbc z:ES_COLO_SHAKE
    xba
    sta z:US_TMP
    lda f:US_SX_LONG, x
    xba
    and #$00FF
    sec
    sbc #4
    bcc @gone
    ora z:US_TMP
    sta z:US_TMP
    lda f:US_SL_LONG, x
    lsr a
    lsr a
    lsr a
    and #7
    asl a
    phx
    tax
    lda f:spark_look, x
    sta z:US_TMP2
    pla
    pha
    asl a
    tax
    lda z:US_TMP
    sta f:ES_COLO_OAM_LONG + COLO_O_SPARK * 4, x
    lda z:US_TMP2
    sta f:ES_COLO_OAM_LONG + COLO_O_SPARK * 4 + 2, x
    plx
    bra @next
@gone:
    .a16
    lda #0
    sta f:US_SL_LONG, x
@park:
    .a16
    phx
    txa
    asl a
    tax
    lda #$F000
    sta f:ES_COLO_OAM_LONG + COLO_O_SPARK * 4, x
    plx
@next:
    .a16
    dex
    dex
    bmi :+
    jmp @each
:   rts
; the sprite by time left / 8: OBJ names 260-267, palette 0, front
spark_look:
    .word COLO_LOOK_SPARK + 3, COLO_LOOK_SPARK + 2, COLO_LOOK_SPARK + 1, COLO_LOOK_SPARK + 1
    .word COLO_LOOK_SPARK, COLO_LOOK_SPARK + 6, COLO_LOOK_SPARK + 4, COLO_LOOK_SPARK + 4

; --- puff: steam at X = x, Y = y (8.8) --------------------------------------------
puff:
    .a16
    .i16
    phx
    ldx z:US_STM
    tya
    sta f:US_PY_LONG, x
    pla
    sta f:US_PX_LONG, x
    jsr rnd
    and #$007F
    sec
    sbc #$0030
    sta f:US_PVX_LONG, x
    lda z:US_RNG
    and #$003F
    clc
    adc #$0070
    eor #$FFFF
    sta f:US_PVY_LONG, x
    lda #63
    sta f:US_PL_LONG, x
    txa
    clc
    adc #2
    and #(COLO_PUFFS * 2 - 1)
    sta z:US_STM
    rts

; --- steam: the boiler breathes with the work; puffs rise and thin -----------------
steam:
    .a16
    .i16
    lda z:US_FRAME
    and #63
    bne @rise
    lda z:ES_COLO_PALK
    cmp #8
    bcc @rise
    lda z:US_FRAME
    and #64
    beq :+
    ldx #(208 << 8)
    ldy #(130 << 8)
    bra @go
:   ldx #(4 << 8)
    ldy #(76 << 8)
@go:
    .a16
    jsr puff
@rise:
    .a16
    ldx #((COLO_PUFFS - 1) * 2)
@each:
    .a16
    lda f:US_PL_LONG, x
    beq @park
    dec a
    sta f:US_PL_LONG, x
    lda f:US_PVY_LONG, x
    clc
    adc f:US_PY_LONG, x
    sta f:US_PY_LONG, x
    lda f:US_PVX_LONG, x
    clc
    adc f:US_PX_LONG, x
    bmi @wide
@in:
    .a16
    sta f:US_PX_LONG, x
    xba
    and #$00FF
    sta z:US_TMP
    lda f:US_PY_LONG, x
    clc
    adc #(COLO_Y0 << 8)
    and #$FF00
    ora z:US_TMP
    sta z:US_TMP
    lda f:US_PL_LONG, x         ; 63 .. 0 -> pictures 0 .. 3
    eor #63
    lsr a
    lsr a
    and #%1100                  ; x 4 names
    ora #COLO_LOOK_STEAM          ; palette 1, front
    phx
    pha
    txa
    asl a
    tax
    lda z:US_TMP
    sta f:ES_COLO_OAM_LONG + COLO_O_STEAM * 4, x
    pla
    sta f:ES_COLO_OAM_LONG + COLO_O_STEAM * 4 + 2, x
    plx
    bra @next
@wide:
    .a16
    cmp #(224 << 8)             ; right of 224 a 32-pixel puff would wrap
    bcc @in
    lda #0
    sta f:US_PL_LONG, x
@park:
    .a16
    phx
    txa
    asl a
    tax
    lda #$F000
    sta f:ES_COLO_OAM_LONG + COLO_O_STEAM * 4, x
    plx
@next:
    .a16
    dex
    dex
    bpl @each
    rts

; --- fixed_sprites: the keeper at his crank, the bicycle, the pinion ----------------
fixed_sprites:
    .a16
    .i16
    ; ---- the crank turns while something is asked of the wheel -----------------
    lda z:US_OMT
    beq :+
    lda z:US_CRANK
    clc
    adc #28
    sta z:US_CRANK
:   lda z:ES_COLO_SHAKE
    and #$00FF
    xba
    sta z:US_TMP                ; the throw, in OAM's y byte
    lda #(((139 + COLO_Y0 - 3) << 8) | 44)
    sec
    sbc z:US_TMP
    sta f:ES_COLO_OAM_LONG + COLO_O_MAN * 4
    lda z:US_CRANK
    xba
    and #3
    asl a
    asl a
    ora #COLO_LOOK_MAN          ; palette 2
    sta f:ES_COLO_OAM_LONG + COLO_O_MAN * 4 + 2
    lda #(((139 + COLO_Y0 - 3) << 8) | 146)
    sec
    sbc z:US_TMP
    sta f:ES_COLO_OAM_LONG + COLO_O_BIKE * 4
    lda #COLO_LOOK_BIKE                ; name 256
    sta f:ES_COLO_OAM_LONG + COLO_O_BIKE * 4 + 2
    .repeat 4, N
    lda #(((COLO_PIN_Y + COLO_Y0 + (N / 2) * 32) << 8) | (COLO_PIN_X + (N & 1) * 32))
    sec
    sbc z:US_TMP
    sta f:ES_COLO_OAM_LONG + (COLO_O_PIN + N) * 4
    lda z:ES_COLO_PINSET
    clc
    adc #(COLO_LOOK_PIN + N * 4)      ; palette 4
    sta f:ES_COLO_OAM_LONG + (COLO_O_PIN + N) * 4 + 2
    .endrepeat
    ; ---- the large ones' size bits: entries 32-47 --------------------------------
    lda #$AAAA
    sta f:ES_COLO_OAM_LONG + COLO_OAM_HI + 8
    lda #$AAAA
    sta f:ES_COLO_OAM_LONG + COLO_OAM_HI + 10
    rts
.endscope
