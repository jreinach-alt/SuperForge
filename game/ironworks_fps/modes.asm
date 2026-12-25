; =============================================================================
; modes.asm - title, play, pause, death, the end
; =============================================================================
title_begin:
    .a16
    .i16
    jsr to_title
    lda #MODE_TITLE
; A = the mode
set_mode:
    .a16
    .i16
    sta z:US_MODE
    stz a:US_OVER
    stz a:US_PICK
    rts

new_game:
    .a16
    .i16
    lda #HP_FULL
    sta a:US_KEEP + 0
    lda #TACKS_START
    sta a:US_KEEP + 2
    stz a:US_KEEP + 4
    lda #1
    sta a:US_KEEP + 6
    stz a:US_TIME
    stz a:US_TIME + 2
    stz a:US_SHOTS
    stz a:US_HITS
    stz a:US_KILLS
    stz a:US_MACHINES
    stz a:US_SECRETS
    stz a:US_DEATHS
    stz a:US_GUN
    rts

; A = the zone: from its beginning, with what the player brought there
zone_begin:
    .a16
    .i16
    jsr zone_load
    lda a:US_KEEP + 0
    sta a:US_HP
    lda a:US_KEEP + 2
    sta a:US_TACKS
    lda a:US_KEEP + 4
    sta a:US_CHARGES
    lda a:US_KEEP + 6
    sta a:US_GUNS
    stz a:US_KEY
    lda a:US_ZONE                   ; zone 1 again: its secret is one again
    bne :+
    stz a:US_SECRETS
:   stz a:US_NOISE
    stz a:US_OUCH
    stz a:US_SINK
    stz a:US_SWAP
    lda #B_PERIOD
    sta a:US_GT
    lda a:US_GUN
    lsr a
    inc a
    and a:US_GUNS                   ; what was in the hands, if it still is there
    bne :+
    stz a:US_GUN
:   jsr fx_clear
    jsr items_load
    jsr actors_load
    jsr warden_new
    jmp live_list

; ---- play -------------------------------------------------------------------------------
; TICK: ok -- a step is 1/30 s on every console (clock, scenes/play.asm), not a display frame
play_step:
    .a16
    .i16
    lda z:US_PRESS
    and #JOY_START
    beq :+
    SND menu_ok
    lda #MODE_PAUSE
    jmp set_mode
:   inc a:US_OVER
    lda a:US_OVER
    cmp #15
    bne :+
    lda #IW_T_ZONE1                 ; the zone's name
    clc
    adc a:US_ZONE
    jsr say
:   lda a:US_ZONE                   ; then, in the first room, what the buttons do
    ora a:US_DEATHS
    ora z:US_ROOM
    bne @told
    lda a:US_OVER
    ldx #4
:   cmp f:told_at, x
    beq @tell
    dex
    dex
    bpl :-
    bra @told
@tell:
    .a16
    txa
    lsr a
    clc
    adc #IW_T_HELP1
    jsr say
    lda #100
    sta a:US_MSGT
@told:
    .a16
    jsr live_list
    jsr walk_step
    lda z:US_MODE
    cmp #MODE_PLAY
    bne :+
    jsr weapon_step
    jsr switch_step
    jsr items_step
    jsr warden_store
    jsr ground_step
:   jmp world_step

told_at: .word 90, 200, 310

; what goes on without the player
; TICK: ok -- a step is 1/30 s on every console (clock, scenes/play.asm), not a display frame
world_step:
    .a16
    .i16
    inc z:US_STEPS
    lda a:US_GLOW
    beq :+
    dec a:US_GLOW
:   lda a:US_MSGT
    beq :+
    dec a:US_MSGT
:   jsr actors_step
    jsr shots_step
    jsr fx_step
    jmp doors_step

; ---- a menu: US_N = its last line. Out: A = 0, or the buttons that act on line US_PICK -------
menu_moves:
    .a16
    .i16
    lda z:US_PRESS
    bit #JOY_UP
    beq :+
    dec a:US_PICK
    bpl @moved
    lda z:US_N
    sta a:US_PICK
    bra @moved
:   bit #(JOY_DOWN | JOY_SELECT)
    beq @act
    lda a:US_PICK
    inc a
    cmp z:US_N
    bcc :+
    beq :+
    lda #0
:   sta a:US_PICK
@moved:
    .a16
    SND menu_move
    lda #0
    rts
@act:
    .a16
    and #(JOY_B | JOY_A | JOY_START | JOY_LEFT | JOY_RIGHT)
    rts

; X = OPT_*, Y = how many values it has: the next one, or with LEFT the one before
option_turns:
    .a16
    .i16
    sty z:US_T
    lda z:US_PRESS
    and #JOY_LEFT
    beq :+
    lda f:US_OPT_LONG, x
    dec a
    bpl :++
    lda z:US_T
    dec a
    bra :++
:   lda f:US_OPT_LONG, x
    inc a
    cmp z:US_T
    bcc :+
    lda #0
:   sta f:US_OPT_LONG, x
    SND menu_ok
    rts

TITLE_LAST = 5
; TICK: ok -- a step is 1/30 s on every console (clock, scenes/play.asm), not a display frame
title_step:
    .a16
    .i16
    inc z:US_STEPS
    lda z:US_YAW                    ; the view goes round slowly
    clc
    adc #60
    sta z:US_YAW
    jsr doors_step
    lda #TITLE_LAST
    sta z:US_N
    jsr menu_moves
    tax
    beq @x
    lda a:US_PICK
    asl a
    tax
    jmp (title_lines, x)
@x: .a16
    rts
title_lines:
    .word title_new, turn_skill, turn_turn, turn_bob, turn_run, turn_mark
title_new:
    .a16
    .i16
    lda z:US_PRESS
    and #(JOY_B | JOY_START | JOY_A)
    beq :+
    SND menu_ok
    jsr new_game
    lda #LEAD_AGAIN
    jmp leave
:   rts
turn_skill:
    .a16
    ldx #OPT_SKILL
    ldy #3
    jmp option_turns
turn_turn:
    .a16
    ldx #OPT_TURN
    ldy #3
    jmp option_turns
turn_bob:
    .a16
    ldx #OPT_BOB
    ldy #2
    jmp option_turns
turn_mark:
    .a16
    ldx #OPT_MARK
    ldy #2
    jmp option_turns
turn_run:
    .a16
    ldx #OPT_RUN
    ldy #2
    jmp option_turns

PAUSE_LAST = 5
; TICK: ok -- a step is 1/30 s on every console (clock, scenes/play.asm), not a display frame
pause_step:
    .a16
    .i16
    inc a:US_OVER
    lda z:US_PRESS
    and #JOY_START
    bne pause_ends
    lda #PAUSE_LAST
    sta z:US_N
    jsr menu_moves
    tax
    beq @x
    lda a:US_PICK
    asl a
    tax
    jmp (pause_lines, x)
@x: .a16
    rts
pause_lines:
    .word pause_ends, turn_turn, turn_bob, turn_run, turn_mark, pause_quits
pause_ends:
    .a16
    .i16
    SND menu_ok
    lda #MODE_PLAY
    jsr set_mode
    lda #16                         ; not the zone's name again
    sta a:US_OVER
    rts
pause_quits:
    .a16
    .i16
    lda z:US_PRESS
    and #(JOY_B | JOY_A)
    beq :+
    inc a:US_REPORT                 ; the report, and from there the title
:   rts

; ---- down: the eye sinks, the machines go on; then the zone again ------------------------------
; TICK: ok -- a step is 1/30 s on every console (clock, scenes/play.asm), not a display frame
dead_step:
    .a16
    .i16
    inc a:US_OVER
    lda z:US_PY
    clc
    adc #(14 * UNIT)
    sec
    sbc z:US_EYE
    ASR16
    ASR16
    clc
    adc z:US_EYE
    sta z:US_EYE
    jsr live_list
    jsr world_step
    lda a:US_OVER
    cmp #30
    bcc @x
    lda z:US_PRESS
    and #(JOY_B | JOY_START)
    beq @x
    lda #LEAD_AGAIN
    jmp leave
@x: .a16
    rts

; ---- the picture goes dark, and something else comes: A = LEAD_* ---------------------------------
leave:
    .a16
    .i16
    sta a:US_LEAD
    lda #MODE_LEAVE
    jsr set_mode
    sep #$20
    .a8
    jsr fade_start_out
    rep #$20
    .a16
    rts

; TICK: ok -- a step is 1/30 s on every console (clock, scenes/play.asm), not a display frame
leave_step:
    .a16
    .i16
    lda a:US_OVER
    bne @dark
    lda z:ES_FADE_CTL + 1           ; still going dark
    and #$00FF
    bne @x
    inc a:US_OVER
    ldx a:US_LEAD
    jmp (leave_to, x)
@dark:
    .a16
    inc a:US_OVER                   ; the pictures of the old place run out first
    lda a:US_OVER
    cmp #6
    bcc @x
    lda #0                          ; (the pictures a zone's loading held up do not count)
    sta f:ES_SFV_DIAG_LONG + SFV_D_SLOW
    sep #$20
    .a8
    jsr fade_start_in
    rep #$20
    .a16
    lda a:US_LEAD
    beq @title
    lda #MODE_PLAY
    jmp set_mode
@title:
    .a16
    lda #MODE_TITLE
    jmp set_mode
@x: .a16
    rts
leave_to:
    .word to_title, to_again, to_next, to_title
to_title:
    .a16
    .i16
    jsr new_game
    lda #0
    jsr zone_begin
    lda #((145 << 3) * UNIT)              ; the view from the hall
    sta z:US_PX
    lda #((165 << 2) * UNIT)
    sta z:US_PZ
    jsr find_room
    lda #Song::title
    jmp song_wanted
to_again:
    .a16
    .i16
    lda a:US_ZONE
    jsr zone_begin
    lda a:US_ZONE
    bne :+
    lda #Song::zone1
    jmp song_wanted
:   lda #Song::BLANK                ; quiet before the Warden
    jmp song_wanted
to_next:
    .a16
    .i16
    lda z:US_STEPS
    sta a:US_TIME
    lda a:US_HP
    sta a:US_KEEP + 0
    lda a:US_TACKS
    sta a:US_KEEP + 2
    lda a:US_CHARGES
    sta a:US_KEEP + 4
    lda a:US_GUNS
    sta a:US_KEEP + 6
    lda #1
    sta a:US_ZONE
    bra to_again

; ---- it is done: the view goes round, the result stands until START -----------------------------
; TICK: ok -- a step is 1/30 s on every console (clock, scenes/play.asm), not a display frame
end_step:
    .a16
    .i16
    inc a:US_OVER
    lda z:US_YAW
    clc
    adc #40
    sta z:US_YAW
    lda a:US_OVER
    cmp #60
    bcc :+
    lda z:US_PRESS
    and #JOY_START
    beq :+
    inc a:US_REPORT
:   rts
