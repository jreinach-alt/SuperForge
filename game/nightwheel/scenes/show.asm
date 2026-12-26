; =============================================================================
; show scene — the machine wakes, the wheel comes forward, docks, runs, rests
; =============================================================================
; One tick a display frame, in this order:
;   PUMP     a drawn picture is handed to the delivery as soon as the last one
;            is on screen; the SA-1 starts the next at once (docs/notes/nightwheel.md §3)
;   SCRIPT   steps set TARGETS (where the wheel should be, how fast it should
;            turn, how bright the lamps); the pad sets the same targets and
;            holds the script while it is in use
;   MOTION   the wheel follows its targets with weight
;   SMALL    sparks, steam, the keeper; the OAM shadow (sent by the next W3)
.scope show
.include "engine_state_show.inc"    ; GENERATED — this scene's map
.include "blank_bands.asm"
.include "nw_scr.asm"
.assert NW_M_MAP = 1 && NW_M_PIN = 2, error, "pump writes these as numbers"

OM_RUN   = 192                  ; full speed: 3 angle units a frame, ~5.7 s a turn
OM_CREEP = 64
PARK     = 224 << 8            ; a 32-line sprite nobody sees: lines 224-255
Z_DOCK   = 255 << 8
Z_FAST   = 236                  ; 1/256 steps of the bore a frame
Z_SLOW   = 60
MAN_HOLD = 360
PAL_LIT  = 15
PAL_REST = 3
TOP_T    = 120                  ; TICK: ok — in steps: PAL takes six in five frames

; --- SND: ask for a sound. A16 I16 in and out; keeps X and Y ----------------------
; WIDTH-RISK: entry A16/I16, exit A16/I16; A8 for the queue's call
.macro SND snd_id
    phx
    phy
    sep #$20
    lda #snd_id
    jsr sf_sfx_queue_c
    rep #$30
    ply
    plx
.endmacro

; --- the script: 6 words a step — frames, wheel's place, speed, lamps, camera, event
ST_LEN = 0
ST_Z   = 2
ST_OM  = 4
ST_PAL = 6
ST_CAM = 8
ST_EV  = 10
HALL = NW_CAM_HALL
ROOF = NW_CAM_ROOF
script:
    .word 200,  0,      24,       PAL_REST, HALL, 0 ; asleep: something turns far down
    .word 200,  0,      OM_CREEP, PAL_LIT,  HALL, 0 ; the keeper cranks; the lamps come up
    .word 372,  Z_DOCK, 112,      PAL_LIT,  HALL, 0 ; the wheel comes forward
    .word 50,   Z_DOCK, 0,        PAL_LIT,  HALL, 0 ; docked: stillness
    .word 560,  Z_DOCK, OM_RUN,   PAL_LIT,  HALL, 1 ; the pinion bites; the chain runs
    .word 500,  Z_DOCK, OM_RUN,   PAL_LIT,  ROOF, 0 ; up with the keeper
    .word 1440, Z_DOCK, OM_RUN,   PAL_LIT,  ROOF, 0 ; the moon
    .word 330,  Z_DOCK, 0,        PAL_LIT,  ROOF, 0 ; it hangs
    .word 520,  Z_DOCK, 0,        PAL_LIT,  HALL, 0 ; down again
    .word 300,  0,      .loword(-80), PAL_LIT,  HALL, 1 ; the wheel goes back into the bore
    .word 430,  0,      .loword(-80), PAL_REST, HALL, 0 ; lamps down; he rides home
    .word 300,  0,      24,       PAL_REST, HALL, 0 ; the ending: how it went
STEPS = 12
ST_COME = 2
ST_MOON = 6
ST_HANG = 7
ST_HOME = 10
ST_END  = 11                    ; the last step's number

enter:
    .a16
    .i16
    jsr nw_arm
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
    stz z:US_CV
    stz z:US_CF
    stz z:US_DROP
    stz z:US_MOON
    stz z:US_KS
    stz z:US_KX
    stz z:US_FQN
    stz z:US_DARK
    stz z:US_TEETH
    stz z:US_LINKS
    lda #HALL
    sta z:US_CAMT
    stz z:US_PALC
    lda #1
    sta z:US_TITLE
    lda #4
    sta z:ES_NW_OAMALL          ; both bytes: nw_arm set only the low one
.ifdef NW_BENCH
.ifndef NW_BENCH_Z
NW_BENCH_Z = 255
.endif
    lda #(NW_BENCH_Z << 8)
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
    sta f:US_FQ_LONG, x
    dex
    dex
    bpl :-
    ldx #.loword(b_title)
    jsr bring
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
.ifdef NW_SNAP
    jsr sn_tick
.endif
    jsr advance
    lda z:ES_RGN_PAL            ; at 50 frames a second the show takes a sixth step
    beq :+                      ;   in every five, and keeps its time
    inc z:US_PALC
    lda z:US_PALC
    cmp #5
    bcc :+
    stz z:US_PALC
    stz z:ES_INP_PRESS          ; (a press counts once)
    inc z:US_FRAME
    jsr advance
:
    jsr fixed_sprites
    jsr words
    jsr stars
    ; ---- all of OAM while words or stars are up, and 4 frames on: long enough
    ; for a frame that may send it to put them away --------------------------------
    ldx #4
    lda z:US_TOLD
    ora z:ES_NW_PLACE
    bne :+
    ldx z:ES_NW_OAMALL
    beq :+
    dex
:   stx z:ES_NW_OAMALL
    rts

; --- advance: one sixtieth of a second of the show ---------------------------------
advance:
    .a16
    .i16
    jsr run_script
    jsr motion
    jsr camera
    jsr keeper
    jsr lamps
    jsr sparks
    jsr steam
    jmp sounds                  ; (by the step, as the wheel turns: not by the frame)

; --- set_step: X = the step ----------------------------------------------------
; TICK: ok — called when the script moves on, not once a frame
set_step:
    .a16
    .i16
    stx z:US_STEP
    txa
    asl a
    sta z:US_TMP
    asl a
    asl a
    adc z:US_TMP
    adc z:US_TMP                ; x 12
    tax
    lda f:script + ST_LEN, x
    sta z:US_T
    lda f:script + ST_Z, x
    sta z:US_ZT
    lda f:script + ST_OM, x
    sta z:US_OMT
    lda f:script + ST_PAL, x
    sta z:US_PALT
    lda f:script + ST_CAM, x
    sta z:US_CAMT
    ldy z:US_STEP
    cpy #1
    bne :+
    lda #0                      ; a new round: count its pictures afresh
    sta f:ES_NW_DIAG_LONG + NW_D_PICS
    sta f:ES_NW_DIAG_LONG + NW_D_SLOW
    sta f:ES_NW_DIAG_LONG + NW_D_WORST
    sta f:ES_NW_DIAG_LONG + NW_D_AGAIN
    sta f:ES_NW_DIAG_LONG + NW_D_USED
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
.ifdef NW_SNAP
    lda a:SN_WANT
    cmp #2
    bcc :+
    rts                         ; it is all over: the page stays
:
.endif
    lda z:ES_INP_CUR
    and #JOY_ANY
    beq @free
    ldx #MAN_HOLD
    stx z:US_MAN
    ldx #PAL_LIT
    stx z:US_PALT
    bit #JOY_UP                 ; up: the wheel forward; once it is docked, the climb
    beq @no_up
    ldx #Z_DOCK
    stx z:US_ZT
    ldy z:US_DOCK
    beq @no_up
    stz z:US_CAMT
@no_up:
    .a16
    bit #JOY_DOWN               ; down: back to the hall; then the wheel into its bore
    beq @no_down
    ldx #HALL
    stx z:US_CAMT
    cpx z:ES_NW_CAM
    bne @no_down
    stz z:US_ZT
@no_down:
    .a16
    bit #JOY_LEFT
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
    SND SFX::valve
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
    ldx #ST_COME                ; hands off: carry on from where things stand
    lda z:ES_NW_CAM
    cmp #HALL
    beq :++
    ldx #ST_MOON
    lda z:US_MOON
    cmp #(240 << 8)
    bcc :+
    ldx #ST_HANG
:   jmp set_step
:   lda z:US_KS                 ; (in the hall, but he has gone home: he must come back)
    cmp #K_LEAVE
    bcc :+
    lda #K_BACK
    sta z:US_KS
    stz z:US_FQN
:   jmp set_step
@auto:
    .a16
    lda z:US_DARK
    bne @dark
    dec z:US_T
    beq @over
    lda z:US_STEP               ; the round's last breath fades out
    cmp #ST_END
    bne @rts
    lda z:US_T
    cmp #17
    bne @rts
    sep #$20
    .a8
    jsr fade_start_out
    rep #$20
    .a16
@rts:
    .a16
    rts
@over:
    .a16
    ldx z:US_STEP
    inx
    cpx #STEPS
    bcs :+
    jmp set_step
:   inc z:US_DARK               ; dark: the keeper comes back to his crank unseen
    lda #K_BACK
    sta z:US_KS
    rts
@dark:
    .a16
    lda z:US_KS
    bne @rts
    stz z:US_DARK
    sep #$20
    .a8
    lda #Song::nightwheel_song  ; the music starts over with the round
    jsr Tad_LoadSong
    jsr fade_start_in
    rep #$20
    .a16
    ldx #0
    jmp set_step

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
    ; ---- the chain runs with the docked wheel, and hauls the moon --------------
    lda z:US_DOCK
    beq @nochain
    lda z:US_OM
    cmp #$8000
    ror a
    cmp #$8000
    ror a                       ; speed / 4
    sta z:US_TMP
    clc
    adc z:US_OM
    clc
    adc z:ES_NW_CHAINP          ; about a line a frame at full speed
    sta z:ES_NW_CHAINP
    lda z:ES_NW_PLACE           ; the moon waits for the camera
    beq @nochain
    lda z:ES_NW_CAMN
    cmp #32
    bcs @nochain
    lda z:US_TMP
    bmi @sinks
    clc
    adc z:US_MOON
    bcc :+
    lda #$FFFF
:   sta z:US_MOON
    bra @nochain
@sinks:
    .a16
    clc
    adc z:US_MOON
    bcs :+
    lda #0
:   sta z:US_MOON
@nochain:
    .a16
    ; ---- the throw of the dock dies away ---------------------------------------
    lda z:ES_NW_SHAKE
    beq @still
    lda z:US_FRAME
    and #1
    bne @still
    lda z:ES_NW_SHAKE
    eor #$FFFF
    inc a
    bmi :+
    dec a
:   sta z:ES_NW_SHAKE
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
    SND SFX::dock
    lda #4
    sta z:ES_NW_SHAKE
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
    lda #NW_TURN_MASK
    sta z:US_TMP2               ; the least way so far
    ldx #(17 * 2)
@way:
    .a16
    lda f:pin_teeth, x
    clc
    adc z:US_TMP
    sec
    sbc a:ES_I_NW_JOB + JB_PANG ; how it was last drawn
    and #NW_TURN_MASK
    cmp #(NW_TURN_MASK / 2)
    bcc :+
    eor #NW_TURN_MASK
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
    adc #NW_PIN_PHASE
    rts

; --- lamps: the palette step follows its target; a waking lamp stutters ---------
lamps:
    .a16
    .i16
    lda z:ES_NW_PLACE
    beq :+
    lda z:US_MOON               ; under the roof the moon lights the iron
    xba
    and #$00FF
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    clc
    adc #8
    sta z:US_PALT
:   lda z:US_FRAME
    and #7
    bne @flick
    lda z:US_PALT
    cmp z:ES_NW_PALK
    beq @flick
    bcc :+
    inc z:ES_NW_PALK
    lda z:ES_NW_PLACE
    bne @flick
    lda z:ES_NW_PALK
    and #3
    bne @flick
    SND SFX::lamp
    bra @flick
:   dec z:ES_NW_PALK
@flick:
    .a16
    lda z:ES_NW_PLACE
    beq @hall
    lda z:US_MOON               ; the sky's table: 16 nights
    xba
    and #$00F0
    asl a
    asl a
    asl a                       ; x 128
    sta z:US_TMP
    asl a
    adc z:US_TMP                ; x 384
    sta z:US_TMP2
    lda z:US_TMP
    lsr a
    lsr a
    lsr a
    lsr a                       ; x 8
    sta z:US_TMP
    asl a
    adc z:US_TMP                ; x 24
    adc z:US_TMP2               ; x 408
    adc #ES_R_NW_SKY_ADDR
    bra @table
@hall:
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
    adc z:ES_NW_PALK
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
    adc #ES_R_NW_COLD_ADDR
@table:
    .a16
    ldx z:ES_NW_PLACE
    pha
    sep #$20
    .a8
    lda f:table_banks, x
    sta f:ES_SM_HDMA_LONG + ES_H_NW_LIGHT_CH * 16 + 4
    rep #$20
    .a16
    pla
    sta f:ES_SM_HDMA_LONG + ES_H_NW_LIGHT_CH * 16 + 2
    rts

table_banks:
    .byte ES_R_NW_COLD_BANK, ES_R_NW_SKY_BANK

; --- pump: SA-1 -> delivery -> SA-1 ----------------------------------------------
pump:
    .a16
    .i16
    lda z:US_BUSY
    beq @idle
.ifdef NW_BENCH
    lda z:ES_NW_PH            ; keep the delivery at its fullest
    bne :+
    lda #NW_M_PIN
    sta z:ES_NW_MODE
    lda #1
    sta z:ES_NW_PH
:
.endif
    jsr sa1_poll
    beq :+                      ; still drawing?
    rts
:
    stz z:US_BUSY
    inc z:US_READY
    jsr nw_answer
@idle:
    .a16
    lda z:US_READY
    beq @kick
    lda z:ES_NW_PH
    beq :+                      ; the last picture still on its way?
    rts
:
    lda z:US_BUF
    sta z:ES_NW_BUF
    lda z:US_JMAP
    sta z:ES_NW_MODE
    stz z:US_READY
    lda #1
    sta z:ES_NW_PH            ; the next W1 starts it
@kick:
    .a16
.ifdef NW_SNAP
    lda a:SN_WANT               ; held for a look at what is on the screen
    beq :+
    rts
:
.endif
    lda z:ES_NW_CAMN            ; passing the wall: nothing live shows, and the
    cmp #NW_SWAP_LO             ;   SA-1 must be idle when the scenes change over
    bcc :+
    cmp #(NW_SWAP_HI + 1)
    bcs :+
    rts
:   lda z:US_BUF
    eor #1
    sta z:US_BUF
    sta a:ES_I_NW_JOB + JB_BUF
    lda z:ES_NW_PLACE
    sta a:ES_I_NW_JOB + JB_KIND
    beq @wheel
    jmp @moon
@wheel:
    .a16
    ; ---- the wheel at this distance ------------------------------------------
    lda z:US_ZPOS
    xba
    and #$00FF
    asl a
    asl a
    asl a
    tax
    lda f:nw_zoom_bin + 0, x
    sta a:ES_I_NW_JOB + JB_WSX
    lda f:nw_zoom_bin + 2, x
    sta a:ES_I_NW_JOB + JB_WSY
    lda f:nw_zoom_bin + 4, x
    sta a:ES_I_NW_JOB + JB_WR
    sta z:US_TMP
    lda f:nw_zoom_bin + 6, x
    bne @small
    lda #NW_WHEEL_CEN
    ldx #NW_WTEX_BANK
    bra @tex
@small:
    .a16
    lda #NW_SMALL_CEN
    ldx #NW_PIN_BANK
@tex:
    .a16
    sta a:ES_I_NW_JOB + JB_WTEX
    stx a:ES_I_NW_JOB + JB_WBANK
    ; ---- the map's rows that can be seen: the hall sinks as the camera climbs --
    stz a:ES_I_NW_JOB + JB_LO
    lda #231
    sec
    sbc z:US_DROP
    bcs :+
    lda #0
:   lsr a
    lsr a
    lsr a
    and #%11100                 ; by fours, with a margin
    cmp #20
    bcc :+
    lda #20
:   sta a:ES_I_NW_JOB + JB_HI
@fits:
    .a16
    ; ---- does this set's tilemap fit the radius and the rows? ------------------
    lda a:ES_I_NW_JOB + JB_HI
    asl a
    asl a
    asl a
    asl a
    ora a:ES_I_NW_JOB + JB_LO
    asl a
    asl a
    asl a
    asl a
    asl a
    ora z:US_TMP                ; radius (7 bits), LO by fours, HI by fours
    sta z:US_TMP
    ldy #0
    lda z:US_BUF
    asl a
    tax
    lda z:US_TMP
    cmp z:US_MAPR0, x
    beq :+
    sta z:US_MAPR0, x
    iny
:   sty a:ES_I_NW_JOB + JB_MAP
    tya                         ; NW_M_MAP = 1
    bne :+
    lda z:US_FRAME              ; both its sets are drawn once at the start...
    cmp #16
    lda #1
    bcc @pin
    lda z:ES_NW_PLACE
    bne @nopin
    lda z:US_DROP
    cmp #180
    bcs @nopin                  ; it has sunk out of sight
    lda z:US_DOCK               ; ...then it turns only when the wheel has it
    bra @pin
@nopin:
    .a16
    lda #0
@pin:
    .a16
    asl a                       ; NW_M_PIN = 2
:   sta z:US_JMAP
    and #NW_M_PIN
    sta a:ES_I_NW_JOB + JB_PON
    lda #0
    cpx #0
    beq :+
    lda #NW_SET
:   sta a:ES_I_NW_JOB + JB_MBASE
    lda z:ES_NW_PLACE
    beq :+
    ; ---- the moon turns as it comes, and a little by itself --------------------
    lda z:US_MOON
    xba
    and #$00FF
    sta z:US_TMP
    lda z:US_FRAME
    lsr a
    lsr a
    lsr a
    clc
    adc z:US_TMP
    and #NW_TURN_MASK
    sta a:ES_I_NW_JOB + JB_WANG
    jmp @call
:   ; ---- the angles: the pinion turns 4 times as fast, the other way ----------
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
    and #NW_TURN_MASK
    sta a:ES_I_NW_JOB + JB_WANG
    lda z:US_JMAP
    cmp #NW_M_PIN
    bne :+                      ; not drawn: leave the angle it was drawn at
    jsr pin_angle
    clc
    adc z:US_PINO
    and #NW_TURN_MASK
    sta a:ES_I_NW_JOB + JB_PANG
:
.ifdef NW_BENCH
    ; docked, at speed, the pinion too: the most work a picture can be
    lda #NW_BENCH
    sta a:ES_I_NW_JOB + JB_PON
    stz a:ES_I_NW_JOB + JB_COUNT
.endif
@call:
    .a16
    lda #nw_job_draw
    jsr sa1_call
    bcs @rts
    inc z:US_BUSY
    jsr nw_ask
@rts:
    .a16
    rts
@moon:
    .a16
    ; ---- the moon at this size -------------------------------------------------
    lda z:US_MOON
    xba
    and #$00FF
    asl a
    asl a
    asl a
    tax
    lda f:nw_zoom_bin + NW_ZOOM_MOON + 0, x
    sta a:ES_I_NW_JOB + JB_WSX
    lda f:nw_zoom_bin + NW_ZOOM_MOON + 2, x
    sta a:ES_I_NW_JOB + JB_WSY
    lda f:nw_zoom_bin + NW_ZOOM_MOON + 4, x
    sta a:ES_I_NW_JOB + JB_WR
    sta z:US_TMP
    lda f:nw_zoom_bin + NW_ZOOM_MOON + 6, x
    bne :+
    lda #NW_WHEEL_CEN
    ldx #NW_MOON_BANK
    bra :++
:   lda #NW_MOON_CEN2
    ldx #NW_PIN_BANK
:   sta a:ES_I_NW_JOB + JB_WTEX
    stx a:ES_I_NW_JOB + JB_WBANK
    ; ---- its rows: the upper ones leave the top as the camera goes down --------
    lda #20
    sta a:ES_I_NW_JOB + JB_HI
    lda z:ES_NW_CAMN
    clc
    adc z:ES_NW_B1V
    bmi @all
    lsr a
    lsr a
    lsr a
    dec a
    dec a
    bmi @all
    and #%11100
    bra :+
@all:
    .a16
    lda #0
:   sta a:ES_I_NW_JOB + JB_LO
    jmp @fits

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
    cmp #(NW_SPARKS * 2)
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
    lda z:US_DROP
    cmp #150
    bcs @fly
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
    lda #(NW_MESH_X << 8)
    ldx #(NW_MESH_Y << 8)
    jsr throw
@fly:
    .a16
    ldx #((NW_SPARKS - 1) * 2)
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
    adc z:US_DROP
    cmp #206
    bcs @park                   ; below the picture for now
    adc #(NW_Y0 - 4)
    sec
    sbc z:ES_NW_SHAKE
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
    sta f:ES_NW_OAM_LONG + NW_O_SPARK * 4, x
    lda z:US_TMP2
    sta f:ES_NW_OAM_LONG + NW_O_SPARK * 4 + 2, x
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
    sta f:ES_NW_OAM_LONG + NW_O_SPARK * 4, x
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
    .word NW_LOOK_SPARK + 3, NW_LOOK_SPARK + 2, NW_LOOK_SPARK + 1, NW_LOOK_SPARK + 1
    .word NW_LOOK_SPARK, NW_LOOK_SPARK + 6, NW_LOOK_SPARK + 4, NW_LOOK_SPARK + 4

; --- puff: steam at X = x, Y = y (8.8) --------------------------------------------
puff:
    .a16
    .i16
    lda z:US_TITLE              ; the title's letters are where steam is kept
    beq :+
    rts
:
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
    and #(NW_PUFFS * 2 - 1)
    sta z:US_STM
    rts

; --- steam: the boiler breathes with the work; puffs rise and thin -----------------
steam:
    .a16
    .i16
    lda z:US_FRAME
    and #63
    bne @rise
    lda z:US_DROP
    cmp #60
    bcs @rise
    lda z:ES_NW_PALK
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
    SND SFX::steam
@rise:
    .a16
    ldx #((NW_PUFFS - 1) * 2)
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
    xba
    and #$00FF
    clc
    adc z:US_DROP
    cmp #200
    bcs @park
    adc #NW_Y0
    xba
    ora z:US_TMP
    sta z:US_TMP
    lda f:US_PL_LONG, x         ; 63 .. 0 -> pictures 0 .. 3
    eor #63
    lsr a
    lsr a
    and #%1100                  ; x 4 names
    ora #NW_LOOK_STEAM          ; palette 1, front
    phx
    pha
    txa
    asl a
    tax
    lda z:US_TMP
    sta f:ES_NW_OAM_LONG + NW_O_STEAM * 4, x
    pla
    sta f:ES_NW_OAM_LONG + NW_O_STEAM * 4 + 2, x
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
    lda #PARK
    sta f:ES_NW_OAM_LONG + NW_O_STEAM * 4, x
    plx
@next:
    .a16
    dex
    dex
    bmi :+
    jmp @each
:   rts

; --- band_hold / band_release: the bottom band's work and the NMI, in turn ---------
; in/out A8. Turning the NMI on again inside VBlank raises the one that came due
band_hold:
    .a8
    lda #((1 << 5) | 1)
    sta a:$4200                 ; V-IRQ + auto-joypad, no NMI
    rts
band_release:
    .a8
    lda #((1 << 7) | (1 << 5) | 1)
    sta a:$4200
    rts

; --- place: a 32x32 sprite of the hall ------------------------------------------------
; X = its entry * 4, A = its look, US_TMP2 = x, Y = its line in the hall. Off the
; picture it is parked
place:
    .a16
    .i16
    sta f:ES_NW_OAM_LONG + 2, x
    tya
    clc
    adc z:US_DROP
at_line:                        ; ...or A = its line on the picture
    .a16
    cmp #200
    bcs :+
    adc #NW_Y0
    sec
    sbc z:ES_NW_SHAKE
    and #$00FF
    xba
    ora z:US_TMP2
    bra :++
:   lda #PARK
:   sta f:ES_NW_OAM_LONG, x
    rts

; --- fixed_sprites: the pinion; the size bits ------------------------------------------
fixed_sprites:
    .a16
    .i16
    .repeat 4, N
    lda #(NW_PIN_X + (N & 1) * 32)
    sta z:US_TMP2
    ldx #((NW_O_PIN + N) * 4)
    ldy #(NW_PIN_Y + (N / 2) * 32)
    lda z:ES_NW_PINSET
    clc
    adc #(NW_LOOK_PIN + N * 4)      ; palette 4
    jsr place
    .endrepeat
    ; ---- the large ones' size bits: entries 32-47 --------------------------------
    lda #$AAAA
    sta f:ES_NW_OAM_LONG + NW_OAM_HI + 8
    sta f:ES_NW_OAM_LONG + NW_OAM_HI + 10
    rts

; --- camera: up the tower and down again ------------------------------------------------
; It gathers speed, eases into its stop, goes one line a frame while something
; live shows and two past bare wall, where the two scenes change over. A new row
; is asked for one step ahead; until the top band has it, the camera waits
CAM_SLOW = 1 << 8
CAM_FAST = 2 << 8
camera:
    .a16
    .i16
    ldx z:ES_NW_ROW
    inx
    beq :+
    rts                         ; still waiting for a row
:   lda z:US_CAMT
    cmp z:ES_NW_CAMN
    bne @going
    lda z:US_CV                 ; the lift comes to rest
    beq :+
    SND SFX::clunk
    stz z:US_CV
:   jmp @seen
@going:
    .a16
    ldx z:ES_NW_CAMN
    cpx #HALL
    bne :+
    ldx z:US_KS                 ; not without the keeper
    cpx #K_LIFT
    beq :+
    stz z:US_CV
    jmp @seen
:   sec
    sbc z:ES_NW_CAMN
    bcs :+
    eor #$FFFF
    inc a
:   sta z:US_TMP                ; the way to go
    asl a
    asl a
    asl a
    adc #32                     ; easing: 1/32 of it a frame, and a little
    ldx z:ES_NW_CAMN
    cpx #200
    bcc @slow
    cpx #264
    bcs @slow
    cmp #CAM_FAST
    bcc @cap
    lda #CAM_FAST
    bra @cap
@slow:
    .a16
    cmp #CAM_SLOW
    bcc @cap
    lda #CAM_SLOW
@cap:
    .a16
    sta z:US_TMP2
    lda z:US_CV
    clc
    adc #4
    cmp z:US_TMP2
    bcc :+
    lda z:US_TMP2
:   sta z:US_CV
    clc
    adc z:US_CF
    pha
    and #$00FF
    sta z:US_CF
    pla
    xba
    and #$00FF
    cmp z:US_TMP
    bcc :+
    lda z:US_TMP
:   sta z:US_TMP2               ; lines to go this frame
    bne :+
    jmp @seen
:   lda z:US_CAMT
    cmp z:ES_NW_CAMN
    bcs @down
    ; ---- up --------------------------------------------------------------------
    lda z:ES_NW_CAMN
    sec
    sbc z:US_TMP2
    ldx z:ES_NW_PLACE
    bne :+
    cmp #NW_SWAP_LO
    bcs :+
    lda #NW_SWAP_LO             ; the roof is not ready to be seen
:   tay
    lsr a
    lsr a
    lsr a
    sta z:US_TMP                ; the row at the top, then and now
    lda z:ES_NW_CAMN
    lsr a
    lsr a
    lsr a
    bra @row
@down:
    .a16
    lda z:ES_NW_CAMN
    clc
    adc z:US_TMP2
    ldx z:ES_NW_PLACE
    beq :+
    cmp #(NW_SWAP_HI + 1)
    bcc :+
    lda #NW_SWAP_HI
:   tay
    clc
    adc #199
    lsr a
    lsr a
    lsr a
    sta z:US_TMP                ; the row at the bottom, then and now
    lda z:ES_NW_CAMN
    clc
    adc #199
    lsr a
    lsr a
    lsr a
@row:
    .a16
    sty z:ES_NW_CAMN
    cmp z:US_TMP
    beq @seen
    lda z:US_TMP
    sta z:ES_NW_ROW
    jsr nw_row_cells
@seen:
    .a16
    ; ---- change over, once the last picture of the old scene is through ---------
    lda z:ES_NW_CAMN
    cmp #NW_SWAP_LO
    bcc @follow
    cmp #(NW_SWAP_HI + 1)
    bcs @follow
    ldx #0
    lda z:US_CAMT
    cmp #232
    bcs :+
    inx
:   cpx z:ES_NW_PLACE
    beq @follow
    lda z:US_BUSY
    ora z:US_READY
    ora z:ES_NW_PH
    bne @follow
    stx z:ES_NW_PLACE
    lda #1
    sta z:ES_NW_FRESH
    lda #NW_NONE
    sta z:US_MAPR0
    sta z:US_MAPR1
    sta z:ES_NW_PALN
    lda #NW_MATH_HALL
    cpx #0
    beq :+
    lda #NW_MATH_ROOF
:   sta z:ES_NW_MATH
@follow:
    .a16
    ; ---- what hangs on the camera -----------------------------------------------
    lda #HALL
    sec
    sbc z:ES_NW_CAMN
    sta z:US_DROP
    lda z:ES_NW_PLACE
    bne :+
    stz z:ES_NW_B1H
    lda #.loword(0 - HALL)
    sta z:ES_NW_B1V
    lda z:US_DROP
    bne @rts
    stz z:US_MOON               ; back in the hall: tomorrow's moon
@rts:
    .a16
    rts
:   lda #.loword(NW_HUB_COL * 8 - NW_MOON_X)
    sta z:ES_NW_B1H
    lda z:US_MOON
    xba
    and #$00FF
    asl a
    tax
    lda #.loword(NW_MOON_ROW - NW_MOON_Y)
    sec
    sbc f:nw_zoom_bin + NW_PATH_MOON, x
    sta z:ES_NW_B1V
    rts

; --- the keeper ------------------------------------------------------------------------------
; Four pictures of him fit in VRAM (places 0-3; 4 is the bicycle's), so what he
; does next is brought in behind what he does now, one picture a free top band.
K_CRANK = 0                     ; at the crank: places 0-3 turn it
K_HOLD  = 1                     ; stands (place 1) while the lift is brought in
K_LIFT  = 2                     ; on the lift: 2 looks out, 3 looks up; 0 the crank alone
K_BACK1 = 3                     ; stepping off to work again
K_BACK2 = 4
K_LEAVE = 5                     ; stepping off to go home
K_WALK  = 6                     ; 1 and 2 walk, 3 the lift empty
K_MOUNT = 7
K_RIDE  = 8                     ; 2, 1, 4
K_GONE  = 9
K_BACK  = 10                    ; unseen, back to the crank
KEEP_X  = 44
BIKE_X  = 146
.macro BRING bk_place, bk_picture
    .word (bk_place << 8) | bk_picture
.endmacro
b_lift:   BRING 2, 0
          BRING 3, 1
          BRING 0, 12
          .word NW_NONE
b_back1:  BRING 1, 9
          BRING 3, 11
          .word NW_NONE
b_back2:  BRING 0, 8
          BRING 2, 10
          .word NW_NONE
b_leave:  BRING 3, 7
          BRING 1, 2
          .word NW_NONE
b_walk:   BRING 2, 3
          .word NW_NONE
b_mount:  BRING 2, 4
          .word NW_NONE
b_ride:   BRING 1, 5
          BRING 4, 6
          .word NW_NONE
b_steam:  BRING 5, 14
          BRING 6, 15
          BRING 7, 16
          BRING 8, 17
          .word NW_NONE
b_all:    BRING 0, 8
          BRING 1, 9
          BRING 2, 10
          BRING 3, 11
          BRING 4, 13
b_title:  BRING 5, 18
          BRING 6, 19
          .word NW_NONE
bring:                          ; X = a list
    .a16
    .i16
    ldy #0
:   lda f:0, x
    cmp #NW_NONE
    beq :+
    phx
    tyx
    sta f:US_FQ_LONG, x
    plx
    inx
    inx
    iny
    iny
    bra :-
:   sty z:US_FQN
    rts

keeper:
    .a16
    .i16
    ; ---- hand the next picture to the top band ----------------------------------
    lda z:US_FQN
    beq @idle
    lda z:ES_NW_FRAME
    cmp #NW_NONE
    bne @act
    lda f:US_FQ_LONG
    pha
    and #$00FF
    sta z:ES_NW_FRAME
    pla
    xba
    and #$00FF
    asl a
    asl a
    clc
    adc #192
    cmp #208
    bcc @name
    bne :+
    lda #256                    ; 4, the bicycle's own place
    bra @name
:   sec                         ; 5-8, the steam's
    sbc #(212 - 128)
@name:
    .a16
    sta z:ES_NW_FRAMET
    ldx #0
:   lda f:US_FQ_LONG + 2, x
    sta f:US_FQ_LONG, x
    inx
    inx
    cpx #14
    bcc :-
    dec z:US_FQN
    dec z:US_FQN
    bra @act
@idle:
    .a16
    lda z:ES_NW_FRAME
    cmp #NW_NONE
    bne @act
    jsr settled                 ; everything asked for is in
@act:
    .a16
    ; ---- nobody anywhere, then who is there --------------------------------------
    lda #PARK
    sta f:ES_NW_OAM_LONG + NW_O_MAN * 4
    sta f:ES_NW_OAM_LONG + NW_O_BIKE * 4
    sta f:ES_NW_OAM_LONG + NW_O_POST * 4
    sta f:ES_NW_OAM_LONG + NW_O_CAGE * 4
    lda z:US_KS
    asl a
    tax
    jsr (@does, x)
    lda z:US_KS                 ; the bicycle, unless he is on it
    cmp #K_BACK
    bcs @rts
    cmp #K_RIDE
    bcs @rts
    lda #BIKE_X
    sta z:US_TMP2
    ldx #(NW_O_BIKE * 4)
    ldy #NW_FEET
    lda #NW_LOOK_BIKE
    jmp place
@rts:
    .a16
    rts
@does:
    .addr k_crank, k_hold, k_lift, k_lift2, k_hold, k_lift2, k_walk, k_mount, k_ride, k_post, k_back, k_none
; A = the place shown (0-4) -> its look
look:
    .a16
    cmp #4
    beq :+
    asl a
    asl a
    ora #NW_LOOK_MAN
    rts
:   lda #NW_LOOK_BIKE
    rts
; the man at US_TMP2 on the hall's deck, A = the place shown
man_at:
    .a16
    .i16
    jsr look
    ldx #(NW_O_MAN * 4)
    ldy #NW_FEET
    jmp place
k_crank:
    .a16
    .i16
    lda z:US_OMT                ; it turns while something is asked of the wheel
    beq :+
    lda z:US_CRANK
    clc
    adc #28
    sta z:US_CRANK
:   lda #KEEP_X
    sta z:US_TMP2
    lda z:US_CAMT
    cmp #HALL
    beq :+
    lda z:US_FQN                ; (once the steam is in)
    ora z:US_TITLE
    beq @go
:
    lda z:US_CRANK
    xba
    and #3
    jmp man_at
@go:
    .a16
    lda #K_HOLD
    sta z:US_KS
    ldx #.loword(b_lift)
    jsr bring
k_hold:
    .a16
    .i16
    lda #KEEP_X
    sta z:US_TMP2
    lda #1
    jmp man_at
k_lift:
    .a16
    .i16
    lda z:ES_NW_CAMN            ; back on the ground, and wanted there?
    cmp #HALL
    bne @up
    cmp z:US_CAMT
    bne @up
    lda z:US_MAN
    bne @work
    lda z:US_STEP
    cmp #ST_HOME
    bcs @home
    cmp #ST_HANG + 1
    bcs @up                     ; he waits while the wheel goes back
@work:
    .a16
    lda #K_BACK1
    sta z:US_KS
    ldx #.loword(b_back1)
    jsr bring
    bra k_lift2
@home:
    .a16
    lda #K_LEAVE
    sta z:US_KS
    ldx #.loword(b_leave)
    jsr bring
    bra k_lift2
@up:
    .a16
    ldy #3                      ; he looks up on the way, and at the moon
    lda z:US_CV
    bne k_shown
    lda z:ES_NW_PLACE
    bne k_shown
k_lift2:
    .a16
    .i16
    ldy #2
k_shown:
    .a16
    lda #KEEP_X
    sta z:US_TMP2
    tya
    jsr look
    ldx #(NW_O_MAN * 4)
    sta f:ES_NW_OAM_LONG + 2, x
    lda #NW_FEET                ; the lift rides with the camera
    jsr at_line
k_post:
    .a16
    .i16
    lda #KEEP_X
    sta z:US_TMP2
    ldx #(NW_O_POST * 4)
    ldy #NW_FEET
    lda #NW_LOOK_MAN            ; place 0: the crank alone
    jsr place
    lda z:US_KS
    cmp #K_WALK
    bcc :+
    ldx #(NW_O_CAGE * 4)
    ldy #NW_FEET
    lda #(NW_LOOK_MAN + 12)     ; place 3: the lift empty
    jmp place
:   rts
k_walk:
    .a16
    .i16
    jsr k_post
    lda z:US_KX
    clc
    adc #150
    sta z:US_KX
    xba
    and #$00FF
    sta z:US_TMP2
    cmp #(BIKE_X - 4)
    bcc @stroll
    lda #K_MOUNT
    sta z:US_KS
    ldx #.loword(b_mount)
    jsr bring
    bra @one
@stroll:
    .a16
    lda z:US_FQN                ; the second step is not in yet
    bne @one
    lda z:US_KX
    and #(8 << 8)
    beq @one
    lda #2
    jmp man_at
@one:
    .a16
    lda #1
    jmp man_at
k_mount:
    .a16
    .i16
    jsr k_post
    lda #(BIKE_X - 4)
    sta z:US_TMP2
    lda #1
    jmp man_at
k_ride:
    .a16
    .i16
    jsr k_post
    lda z:US_KX
    clc
    adc #380                    ; a line and a half a frame
    sta z:US_KX
    bcs @away
    xba
    and #$00FF
    sta z:US_TMP2
    lda z:US_FQN
    beq :+
    lda #2                      ; only the first picture of him riding is in
    jmp man_at
:   lda z:US_FRAME
    lsr a
    lsr a
    and #3
    tax
    lda f:@legs, x
    and #$00FF
    jmp man_at
@away:
    .a16
    lda #K_GONE
    sta z:US_KS
    rts
@legs:
    .byte 2, 1, 4, 1
k_back:
    .a16
    .i16
    lda z:US_FQN
    bne :+
    lda z:ES_NW_FRAME
    cmp #NW_NONE
    bne :+
    ldx #.loword(b_all)
    jsr bring
    lda #K_BACK + 1
    sta z:US_KS
    lda #1
    sta z:US_TITLE
:   rts

k_none:
    .a16
    rts

; --- settled: every picture asked for is in: the next thing can be shown -----------------------
settled:
    .a16
    .i16
    lda z:US_KS
    asl a
    tax
    jmp (@next, x)
@next:
    .addr @no, @lift, @no, @back2, @crank, @walk, @no, @ride, @no, @no, @no, @crank
@no:
    .a16
    rts
@lift:
    .a16
    lda #K_LIFT
    sta z:US_KS
    SND SFX::clunk
    rts
@back2:
    .a16
    lda #K_BACK2
    sta z:US_KS
    ldx #.loword(b_back2)
    jmp bring
@crank:
    .a16
    lda #K_CRANK
    sta z:US_KS
    rts
@walk:
    .a16
    lda #K_WALK
    sta z:US_KS
    lda #(KEEP_X << 8)
    sta z:US_KX
    ldx #.loword(b_walk)
    jmp bring
@ride:
    .a16
    lda #K_RIDE
    sta z:US_KS
    SND SFX::bicycle
    lda #(BIKE_X << 8)
    sta z:US_KX
    ldx #.loword(b_ride)
    jmp bring

; --- sounds: what the machine says as it runs: every other tooth, iron on every
; eighth; from the shaft up, the chain; the brake as long as it bites ----------------
sounds:
    .a16
    .i16
    lda z:US_DOCK
    bne :+
    rts
:   lda z:US_OM
    bpl :+
    eor #$FFFF
    inc a
:   sta z:US_TMP
    cmp #20
    bcs :+
    rts                         ; as good as still
:   lda z:US_DROP
    cmp #170
    bcs @chain
    lda z:US_TMP
    clc
    adc z:US_TEETH
    sta z:US_TEETH
    and #$1FFF
    cmp z:US_TMP
    bcs :+
    SND SFX::iron               ; nine teeth on
    rts
:   and #$07FF
    cmp z:US_TMP
    bcs :+
    SND SFX::tooth
    rts
:   lda z:US_OMT                ; asked to stop, and not yet stopped
    bne @rts
    lda z:US_FRAME
    and #15
    bne @rts
    SND SFX::brake
@rts:
    .a16
    rts
@chain:
    .a16
    lda z:US_TMP
    clc
    adc z:US_LINKS
    sta z:US_LINKS
    and #$0FFF                  ; about four links a second at speed
    cmp z:US_TMP
    bcs :+
    SND SFX::link
:   rts

; --- stars: small lights behind the moon, over the open roof -------------------------------------
stars:
    .a16
    .i16
    lda z:US_TOLD
    beq :+
    rts                         ; the words have these sprites
:   lda z:ES_NW_PLACE
    beq :+
    lda z:US_MOON               ; before half-way they have drowned in the light
    cmp #(112 << 8)
    bcc @up
    bra @away
:
    lda z:ES_NW_OAMALL          ; just left: put them away once
    bne @away
    rts
@up:
    .a16
    ldx #((NW_STARS - 1) * 4)
@star:
    .a16
    lda f:star_field, x         ; y * 256 + x on the roof's picture
    xba
    and #$00FF
    sec
    sbc z:ES_NW_CAMN
    bcc @off
    clc
    adc #(NW_Y0 - 4)
    xba
    sta z:US_TMP
    lda f:star_field, x
    and #$00FF
    ora z:US_TMP
    sta f:ES_NW_OAM_LONG + NW_O_TEXT * 4, x
    lda f:star_field + 2, x
    sta z:US_TMP
    txa                         ; now and then one goes out for a moment
    asl a
    asl a
    asl a
    clc
    adc z:US_FRAME
    and #$00F8
    bne :+
    inc z:US_TMP
:   lda z:US_TMP
    sta f:ES_NW_OAM_LONG + NW_O_TEXT * 4 + 2, x
    bra @next
@off:
    .a16
    lda #$F000
    sta f:ES_NW_OAM_LONG + NW_O_TEXT * 4, x
@next:
    .a16
    dex
    dex
    dex
    dex
    bpl @star
    rts
@away:
    .a16
    ldx #((NW_STARS - 1) * 4)
    lda #$F000
:   sta f:ES_NW_OAM_LONG + NW_O_TEXT * 4, x
    dex
    dex
    dex
    dex
    bpl :-
    rts
.macro STAR st_x, st_y, st_name
    .byte st_x, st_y
    .word NW_LOOK_STAR + 4 + st_name
.endmacro
star_field:
    STAR 62, 40, 3
    STAR 88, 31, 6
    STAR 117, 27, 3
    STAR 149, 33, 6
    STAR 171, 29, 6
    STAR 188, 45, 3
    STAR 203, 71, 6
    STAR 199, 99, 3
    STAR 206, 121, 3
    STAR 52, 63, 6
    STAR 49, 92, 3
    STAR 57, 118, 6
    STAR 77, 57, 3
    STAR 101, 48, 6
    STAR 133, 52, 3
    STAR 158, 62, 6
    STAR 178, 77, 3
    STAR 67, 83, 6
    STAR 92, 96, 3
    STAR 143, 90, 6
    STAR 121, 118, 3
    STAR 168, 125, 6
.assert * - star_field = NW_STARS * 4, error, "the star count"
; --- words: the title, the ending, the figures behind Select ---------------------------------
; Letters are sprites, set once when the words change. Select, held during the
; ending, puts the figures there instead (docs/notes/nightwheel.md §8).
words:
    .a16
    .i16
    lda z:US_BUSY
    beq @alive
    sec
    lda a:ES_SM_FRAME           ; the clock ASKF was read from: US_FRAME counts steps,
    sbc z:ES_NW_ASKF            ;   six in five frames on PAL
    cmp #180                    ; three seconds and more without a picture
    bcc @alive
    lda #3
    bra @set
@alive:
    .a16
    lda z:US_TITLE
    beq @untitled
    lda z:US_DARK               ; (dark between two rounds: the next one's title waits)
    bne @none
    lda z:US_MAN                ; the title goes at a touch, or as the lamps come up
    bne @over
    lda z:US_STEP
    bne @over
    lda z:US_FQN                ; (its letters are still coming in)
    bne @none
    lda z:US_T
    cmp #176
    bcs @none
    cmp #12
    bcc @none
    lda #4
    bra @set
@over:
    .a16
    lda z:US_KS                 ; steam where the letters were
    bne @none
    lda z:US_FQN
    bne @none
    stz z:US_TITLE
    ldx #.loword(b_steam)
    jsr bring
    bra @none
@untitled:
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
    ldx #((NW_TEXT_MAX - 1) * 4)
:   lda #$F000
    sta f:ES_NW_OAM_LONG + NW_O_TEXT * 4, x
    dex
    dex
    dex
    dex
    bpl :-
    ; ---- the numbers -----------------------------------------------------------
    lda z:US_TOLD
    asl a
    tax
    lda f:@pages, x
    beq @done
    pha
    lda z:US_TOLD
    cmp #2
    bne :+
    jsr figures
:   plx
    ldy #(NW_O_TEXT * 4)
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
    lda z:US_TOLD
    cmp #4
    beq big_title
    rts
@pages:
    .word 0, page_smooth, page_figures, page_stopped, page_title
; --- big_title: NIGHTWHEEL, ten letters of 16x16 from four sprites each -------------
big_title:
    .a16
    .i16
    ldx #0                      ; X = the letter
    ldy #((NW_O_TEXT + 24) * 4)
@letter:
    .a16
    phx
    txa
    asl a
    asl a
    asl a
    asl a
    sta z:US_TMP
    txa
    asl a
    asl a
    adc z:US_TMP
    adc #(((92 + NW_Y0) << 8) + 29)
    sta z:US_TMP                ; its corner: 20 lines from letter to letter
    lda f:title_tiles, x
    and #$00FF
    ora #((3 << 12) | (3 << 9))
    tyx
    ldy #0
@quarter:
    .a16
    sta f:ES_NW_OAM_LONG + 2, x
    pha
    lda z:US_TMP
    clc
    adc quarter_at, y
    sta f:ES_NW_OAM_LONG, x
    pla
    clc
    adc quarter_tile, y
    inx
    inx
    inx
    inx
    iny
    iny
    cpy #8
    bcc @quarter
    txy
    plx
    inx
    cpx #10
    bcc @letter
    rts
quarter_at:
    .word 0, 8, 8 << 8, (8 << 8) + 8
quarter_tile:                   ; from each to the next
    .word 1, 15, 1, 0
title_tiles:                    ; N I G H T W H E E L in the blocks at 128 and 132
    .byte 128, 130, 160, 162, 132, 134, 162, 164, 164, 166
figures:                        ; pictures late, of how many; the most lines one took, of
    .a16                        ; two frames'; half pictures sent again, the longest wait
    lda f:ES_NW_DIAG_LONG + NW_D_SLOW ; for a first tile; the windows' last lines
    sta f:US_NUM_LONG + 0
    lda f:ES_NW_DIAG_LONG + NW_D_PICS
    sta f:US_NUM_LONG + 2
    lda f:ES_NW_DIAG_LONG + NW_D_USED
    sta f:US_NUM_LONG + 4
    lda z:ES_NW_LINES
    asl a
    sta f:US_NUM_LONG + 6
    lda f:ES_NW_DIAG_LONG + NW_D_AGAIN
    sta f:US_NUM_LONG + 8
    lda a:ES_SA1_DIAG + 6
    clc
    adc a:ES_SA1_DIAG + 8
    sta f:US_NUM_LONG + 10
    lda f:ES_NW_DIAG_LONG + NW_D_W2
    sta f:US_NUM_LONG + 12
    lda f:ES_NW_DIAG_LONG + NW_D_W3
    sta f:US_NUM_LONG + 14
    rts
; # = the next number; a line starts with its height on the picture
page_smooth:
    .byte 82, "THE MOON IS UP", 0
    .byte 102, "GOOD NIGHT", 0
    .byte 0
page_title:
    .byte 116, "IT HAULS UP THE MOON", 0
    .byte 0
page_figures:
    .byte 66, "LATE # OF #", 0
    .byte 82, "USED # OF #", 0
    .byte 98, "AGAIN #   WAIT #", 0
    .byte 114, "ENDS # AND #", 0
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
    adc #NW_Y0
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
    lda f:nw_glyph_bin, x
    and #$00FF
    beq @blank
    ora #NW_LOOK_TEXT
    tyx
    sta f:ES_NW_OAM_LONG + 2, x
    lda z:US_RNG
    sta f:ES_NW_OAM_LONG, x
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
    .repeat 7, N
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
.ifdef NW_SAVE
.include "save.asm"             ; results into the saved RAM
.endif
.ifdef NW_SNAP
.include "snap.asm"             ; the round nobody watches: looks at itself
.endif
.ifdef NW_DIAG
.include "diag.asm"             ; the console check: another ROM from the same source
.endif
.endscope
