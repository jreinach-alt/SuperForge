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
Z_FAST   = 236                  ; 1/256 steps of the bore a frame
Z_SLOW   = 60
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
    .word 372, Z_DOCK, 112,      PAL_LIT,  0 ; the wheel comes forward
    .word 50,  Z_DOCK, 0,        PAL_LIT,  0 ; docked: stillness
    .word 600, Z_DOCK, OM_RUN,   PAL_LIT,  1 ; the pinion bites; up to speed
    .word 130, Z_DOCK, 0,        PAL_LIT,  2 ; the brake
    .word 40,  Z_DOCK, 0,        PAL_LIT,  1
    .word 230, 0,      .loword(-80), PAL_LIT,  0 ; back into the bore
    .word 150, 0,      .loword(-80), PAL_REST, 0 ; lamps down
    .word 300, 0,      24,       PAL_REST, 0 ; the ending: how it went
STEPS = 10
ST_END  = 9                     ; the last step's number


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
    stz z:US_ZV
    stz z:US_PINO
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
    stz z:US_TOLD
.ifdef COLO_BENCH
.ifndef COLO_BENCH_Z
COLO_BENCH_Z = 255
.endif
    lda #(COLO_BENCH_Z << 8)
    sta z:US_ZPOS
    sta z:US_ZT
.endif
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
    jsr words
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
    ldy z:US_STEP
    cpy #1
    bne :+
    lda #0                      ; a new round: count its pictures afresh
    sta f:ES_COLO_DIAG_LONG + COLO_D_PICS
    sta f:ES_COLO_DIAG_LONG + COLO_D_SLOW
    sta f:ES_COLO_DIAG_LONG + COLO_D_WORST
    sta f:ES_COLO_DIAG_LONG + COLO_D_AGAIN
    sta f:ES_COLO_DIAG_LONG + COLO_D_USED
:   lda f:script + ST_EV, x
    beq :+
    ldx #(1 << 8)               ; a breath of steam from the boiler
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
    ldx #(1 << 8)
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
    bne :+
    stz z:US_ZV
    bra @placed
:   bcc @back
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
; A = the way still to go -> this frame's share: it gathers speed, eases off
; over the last stretch, and is still moving when it arrives
@pace:
    .a16
    sta z:US_TMP
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    cmp #Z_SLOW
    bcs :+
    lda #Z_SLOW
:   cmp #Z_FAST
    bcc :+
    lda #Z_FAST
:   sta z:US_TMP2
    lda z:US_ZV
    clc
    adc #3
    cmp z:US_TMP2
    bcc :+
    lda z:US_TMP2
:   sta z:US_ZV
    cmp z:US_TMP
    bcc :+
    lda z:US_TMP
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
    jsr pin_settle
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

; --- pin_settle: of the 18 ways the pinion's teeth can meet the wheel's, the one
; nearest to how it stands: US_PINO, added to its angle from here on
pin_settle:
    .a16
    .i16
    jsr pin_angle
    sta z:US_TMP                ; where the mesh would put it now
    lda #COLO_TURN_MASK
    sta z:US_TMP2               ; the least way so far
    ldx #(17 * 2)
@way:
    .a16
    lda f:pin_teeth, x
    clc
    adc z:US_TMP
    sec
    sbc a:ES_I_COLO_JOB + JB_PANG ; how it was last drawn
    and #COLO_TURN_MASK
    cmp #(COLO_TURN_MASK / 2)
    bcc :+
    eor #COLO_TURN_MASK
:   cmp z:US_TMP2
    bcs :+
    sta z:US_TMP2
    lda f:pin_teeth, x
    sta z:US_PINO
:   dex
    dex
    bpl @way
    rts
pin_teeth:                      ; k teeth of 18, in 1/1024 turns
    .repeat 18, K
    .word (K * (4 << 8) + 9) / 18
    .endrepeat
; the angle that meshes, before the choice of tooth: 4 times the wheel's, back
pin_angle:
    .a16
    .i16
    lda #0
    sec
    sbc z:US_ANG
    lsr a
    lsr a
    lsr a
    lsr a
    clc
    adc #COLO_PIN_PHASE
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
.ifdef COLO_BENCH
    lda z:ES_COLO_PH            ; keep the delivery at its fullest
    bne :+
    lda #COLO_M_PIN
    sta z:ES_COLO_MODE
    lda #1
    sta z:ES_COLO_PH
:
.endif
    jsr sa1_poll
    beq :+                      ; still drawing?
    rts
:
    stz z:US_BUSY
    inc z:US_READY
    jsr colo_answer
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
    lda z:US_FRAME              ; both its sets are drawn once at the start...
    cmp #16
    lda #1
    bcc @pin
    lda z:US_DOCK               ; ...then it turns only when the wheel has it
@pin:
    .a16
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
    xba                         ; the low byte's top two bits follow
    asl a
    rol z:US_TMP
    asl a
    rol z:US_TMP
    lda z:US_TMP
    and #COLO_TURN_MASK
    sta a:ES_I_COLO_JOB + JB_WANG
    lda z:US_JMAP
    cmp #COLO_M_PIN
    bne :+                      ; not drawn: leave the angle it was drawn at
    jsr pin_angle
    clc
    adc z:US_PINO
    and #COLO_TURN_MASK
    sta a:ES_I_COLO_JOB + JB_PANG
:
.ifdef COLO_BENCH
    ; docked, at speed, the pinion too: the most work a picture can be
    lda #COLO_BENCH
    sta a:ES_I_COLO_JOB + JB_PON
    stz a:ES_I_COLO_JOB + JB_COUNT
.endif
    lda #colo_job_draw
    jsr sa1_call
    bcs @rts
    inc z:US_BUSY
    jsr colo_ask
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
    plx
    phx
    lda f:US_SVX_LONG, x
    bpl :+
    lda #(1 << 14)              ; flying left: mirrored
    tsb z:US_TMP2
:   lda f:US_SVY_LONG, x
    bmi :+
    lda #(1 << 15)              ; falling: upside down
    tsb z:US_TMP2
:   txa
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
:   ldx #0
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
    lda #(((COLO_FEET + COLO_Y0) << 8) | 44)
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
    lda #(((COLO_FEET + COLO_Y0) << 8) | 146)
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
; --- words: the ending's plain account of the round ---------------------------------
; Letters are sprites, set once when the words change. Select, held during the
; ending, puts the figures there instead (docs/colossus.md §8).
words:
    .a16
    .i16
    lda z:US_BUSY
    beq @alive
    sec
    lda z:US_FRAME
    sbc z:ES_COLO_ASKF
    cmp #180                    ; three seconds without a picture
    bcc @alive
    lda #3
    bra @set
@alive:
    .a16
    lda z:US_STEP
    cmp #ST_END
    bne @none
    lda z:US_MAN
    bne @none
    lda z:ES_INP_CUR
    and #JOY_SELECT
    beq :+
    lda #2
    bra @set
:   lda #1
    bra @set
@none:
    .a16
    lda #0
@set:
    .a16
    cmp z:US_TOLD
    bne :+
    rts
:   sta z:US_TOLD
    ; ---- off with the old ------------------------------------------------------
    ldx #((COLO_TEXT_MAX - 1) * 4)
:   lda #$F000
    sta f:ES_COLO_OAM_LONG + COLO_O_TEXT * 4, x
    dex
    dex
    dex
    dex
    bpl :-
    ; ---- the numbers -----------------------------------------------------------
    lda f:ES_COLO_DIAG_LONG + COLO_D_SLOW
    sta f:US_NUM_LONG + 0
    lda f:ES_COLO_DIAG_LONG + COLO_D_PICS
    sta f:US_NUM_LONG + 2
    lda z:US_TOLD
    asl a
    tax
    lda f:@pages, x
    beq @done
    pha
    lda z:US_TOLD
    cmp #1
    bne :+
    lda f:US_NUM_LONG + 0
    beq :+
    pla
    lda #page_late
    pha
:   lda z:US_TOLD
    cmp #2
    bne :+
    jsr figures
:   plx
    ldy #(COLO_O_TEXT * 4)
@line:
    .a16
    lda f:0, x                  ; the line's height, 0 = no more
    and #$00FF
    beq @done
    sta z:US_TMP
    inx
    jsr set_line
    bra @line
@done:
    .a16
    rts
@pages:
    .word 0, page_smooth, page_figures, page_stopped
figures:                        ; most lines a picture took, half pictures sent again,
    .a16                        ; the longest first-tile wait, the windows' last lines
    lda f:ES_COLO_DIAG_LONG + COLO_D_USED
    sta f:US_NUM_LONG + 0
    lda f:ES_COLO_DIAG_LONG + COLO_D_AGAIN
    sta f:US_NUM_LONG + 2
    lda a:ES_SA1_DIAG + 6
    clc
    adc a:ES_SA1_DIAG + 8
    sta f:US_NUM_LONG + 4
    lda f:ES_COLO_DIAG_LONG + COLO_D_W2
    sta f:US_NUM_LONG + 6
    lda f:ES_COLO_DIAG_LONG + COLO_D_W3
    sta f:US_NUM_LONG + 8
    rts
; # = the next number; a line starts with its height on the picture
page_smooth:
    .byte 74, "IT RAN SMOOTHLY", 0
    .byte 90, "ALL PICTURES CAME ON TIME", 0
    .byte 114, "PRESS LEFT OR RIGHT TO DRIVE", 0
    .byte 0
page_late:
    .byte 74, "IT LOST ITS STEP", 0
    .byte 90, "# OF # PICTURES CAME LATE", 0
    .byte 114, "PRESS LEFT OR RIGHT TO DRIVE", 0
    .byte 0
page_figures:
    .byte 74, "USED # OF 524", 0
    .byte 90, "AGAIN #   WAIT #", 0
    .byte 106, "ENDS # AND #", 0
    .byte 0
page_stopped:
    .byte 74, "THE SECOND CHIP STOPPED", 0
    .byte 90, "TURN THE CONSOLE OFF AND ON", 0
    .byte 0

; --- set_line: X = a line's text, Y = the next free sprite's place in the OAM
; image, US_TMP = its height -> X past the text, Y past its sprites. Centred
set_line:
    .a16
    .i16
    phy
    ldy #0                      ; ---- into US_LINE, numbers written out
@ch:
    .a16
    lda f:0, x
    inx
    and #$00FF
    beq @end
    cmp #'#'
    bne @put
    jsr @number
    bra @ch
@put:
    .a16
    phx
    tyx
    sep #$20
    .a8
    sta f:US_LINE_LONG, x
    rep #$20
    .a16
    plx
    iny
    bra @ch
@end:
    .a16
    sty z:US_TMP2               ; its length
    ; ---- the letters -----------------------------------------------------------
    tya
    asl a
    asl a
    eor #$FFFF
    sec
    adc #128                    ; x = 128 - 4 * length
    ora #0
    sta z:US_RNG
    lda z:US_TMP
    clc
    adc #COLO_Y0
    xba
    ora z:US_RNG
    sta z:US_RNG                ; the first sprite's place (borrowed word; the
    ply                         ;   sparks' next throw reseeds from it)
    phx
    ldx #0
@let:
    .a16
    cpx z:US_TMP2
    bcs @out
    phx
    lda f:US_LINE_LONG, x
    and #$00FF
    sec
    sbc #32
    tax
    lda f:colo_glyph_bin, x
    and #$00FF
    beq @blank
    ora #COLO_LOOK_TEXT
    tyx
    sta f:ES_COLO_OAM_LONG + 2, x
    lda z:US_RNG
    sta f:ES_COLO_OAM_LONG, x
    iny
    iny
    iny
    iny
@blank:
    .a16
    lda z:US_RNG
    clc
    adc #8
    sta z:US_RNG
    plx
    inx
    bra @let
@out:
    .a16
    plx
    rts
; the next of US_NUM in decimal at US_LINE + Y; the rest move up
@number:
    .a16
    phx
    lda f:US_NUM_LONG + 0
    pha
    .repeat 4, N
    lda f:US_NUM_LONG + N * 2 + 2
    sta f:US_NUM_LONG + N * 2
    .endrepeat
    tyx
    ldy #0                      ; Y = the place's power of ten; leading zeros go
@digit:
    .a16
    lda #'0'
    sta z:US_RNG
:   lda 1, s
    cmp @tens, y
    bcc :+
    sbc @tens, y
    sta 1, s
    inc z:US_RNG
    bra :-
:   cpy #6
    beq @emit
    lda z:US_RNG
    cmp #'0'
    bne @emit
    txa                         ; a leading zero, unless a digit went before it
    beq @skip
    phx
    dex
    lda f:US_LINE_LONG, x
    plx
    and #$00FF
    cmp #'0'
    bcc @skip
    cmp #'9' + 1
    bcs @skip
@emit:
    .a16
    sep #$20
    .a8
    lda z:US_RNG
    sta f:US_LINE_LONG, x
    rep #$20
    .a16
    inx
@skip:
    .a16
    iny
    iny
    cpy #8
    bcc @digit
    pla
    txy
    plx
    rts
@tens:
    .word 1000, 100, 10, 1
.endscope
