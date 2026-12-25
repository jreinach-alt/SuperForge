; =============================================================================
; scenes/play.asm - the game: pad -> step -> display list, once a picture
; =============================================================================
; TICK: ok -- movement is per PICTURE (two display frames: 30 a second, 25 on a
; PAL console), so a PAL game is 17% slower.
.scope play
.include "engine_state_play.inc"    ; GENERATED - this scene's map
.include "sffx_view.asm"

enter:
    .a16
    .i16
    stz z:US_ARMED
    stz z:US_YAW
    stz z:US_X
    lda #ROOM_START_Z
    sta z:US_Z
    stz z:US_GEMS
    stz z:US_PLACE
    stz z:US_DRAWN
    lda #0
    sta f:US_RPT_LONG + RR_LOST
    lda #^font_bin
    ldy #.loword(font_bin)
    jmp sfv_arm

exit:
    .a16
    .i16
    lda z:ES_SFV_PROB
    sta f:US_RPT_LONG + RR_PROB
    lda z:US_GEMS
    sta f:US_RPT_LONG + RR_GEMS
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
    lda z:ES_SFV_PROB               ; the chip did not do as it should: the
    bne @leave                      ;   result screen says so
    lda z:US_GEMS
    cmp #ROOM_GEMS
    bcs @leave                      ; won
    lda z:ES_INP_PRESS
    and #JOY_START
    bne @leave
    jsr sfv_can_build
    bcs @text                       ; the last list still waits
    lda z:ES_INP_CUR
    sta z:US_PAD
    jsr step
    lda z:ES_SFV_GO                 ; the number of the picture being built
    and #1
    jsr sffx_dl_begin
    jsr build
    jsr sffx_dl_end
    jsr sfv_submit                  ; copied and started when the chip is free
@text:
    .a16
    jmp text_line
@leave:
    .a16
    sep #$20
    .a8
    SM_SWITCH "PLAY", "STATUS"
    rep #$20
    .a16
    rts

; =============================================================================
; the step: 65816 code like any other game's
; =============================================================================
; A = +amount, -amount or 0 by two buttons
.macro BY_PAD plus, minus, amount
    .local other, done
    lda z:US_PAD
    bit #plus
    beq other
    lda #amount
    bra done
other:
    .a16
    and #minus
    beq done
    lda #.loword(-(amount))
done:
    .a16
.endmacro

; TICK: ok -- once a PICTURE, not a frame; the header says what PAL does to it
step:
    .a16
    .i16
    BY_PAD JOY_RIGHT, JOY_LEFT, ROOM_TURN
    clc
    adc z:US_YAW
    sta z:US_YAW
    BY_PAD JOY_UP, JOY_DOWN, ROOM_SPEED
    sta z:US_FWD
    BY_PAD JOY_R, JOY_L, ROOM_SPEED
    sta z:US_SIDE
    lda z:US_YAW
    jsr sffx_sin
    sta z:US_S
    lda z:US_YAW
    jsr sffx_cos
    sta z:US_C
    ; ---- x += forward sin + side cos; back again if that is inside something ----
    lda z:US_X
    pha                             ; WIDTH-RISK: A16 push, A16 pull below
    SFFX_MUL14 z:US_S, z:US_FWD
    clc
    adc z:US_X
    sta z:US_X
    SFFX_MUL14 z:US_C, z:US_SIDE
    clc
    adc z:US_X
    sta z:US_X
    jsr blocked
    pla
    bcs :+
    sta z:US_X
:   ; ---- z += forward cos - side sin ----------------------------------------------
    lda z:US_Z
    pha                             ; WIDTH-RISK: A16 push, A16 pull below
    SFFX_MUL14 z:US_C, z:US_FWD
    clc
    adc z:US_Z
    sta z:US_Z
    SFFX_MUL14 z:US_S, z:US_SIDE
    eor #$FFFF
    sec
    adc z:US_Z
    sta z:US_Z
    jsr blocked
    pla
    bcs :+
    sta z:US_Z
:   ; ---- the gem: near enough in x and in z? ----------------------------------------
    ldx z:US_PLACE
    lda z:US_X
    sec
    sbc f:gem_places, x
    clc
    adc #ROOM_REACH
    cmp #(2 * ROOM_REACH)
    bcs @far
    lda z:US_Z
    sec
    sbc f:gem_places + 2, x
    clc
    adc #ROOM_REACH
    cmp #(2 * ROOM_REACH)
    bcs @far
    inc z:US_GEMS
    txa
    clc
    adc #4
    cmp #(ROOM_PLACES * 4)
    bcc :+
    lda #0
:   sta z:US_PLACE
@far:
    .a16
    rts

; Is the player outside the walls or in the block? Out: C = 0: yes. Clobbers A.
; (v + limit) < 2 x limit, unsigned, is -limit <= v < limit in one compare
blocked:
    .a16
    .i16
    lda z:US_X
    clc
    adc #ROOM_WALK
    cmp #(2 * ROOM_WALK)
    bcs @yes
    lda z:US_Z
    clc
    adc #ROOM_WALK
    cmp #(2 * ROOM_WALK)
    bcs @yes
    lda z:US_X
    clc
    adc #ROOM_BLOCK
    cmp #(2 * ROOM_BLOCK)
    bcs @no
    lda z:US_Z
    clc
    adc #ROOM_BLOCK
    cmp #(2 * ROOM_BLOCK)           ; C = 0: in the block
@no:
    .a16
    rts
@yes:
    .a16
    clc
    rts

; =============================================================================
; the list: what the chip is to draw. X = the cursor throughout
; =============================================================================
; position word = a signed 16-bit world place, sign-extended to 32. Clobbers A, Y
.macro PLACE to, from
    ldy #0
    lda from
    bpl :+
    dey
:   sta z:to
    sty z:to + 2
.endmacro

build:
    .a16
    .i16
    SFFX_CMD_FRAME ROOM_W, ROOM_H, 0        ; always first
    SFFX_CMD SFFX_PALETTE, 0, 0, ROOM_PAL
    lda z:ES_SFV_GO
    bne :+
    SFFX_CMD SFFX_CALL, 0, 0, ROOM_SETUP    ; what the chip keeps from then on
:   ; ---- the camera, then what stands still ------------------------------------------
    lda z:US_YAW
    sta z:SFFX_YAW
    stz z:SFFX_PITCH
    PLACE SFFX_POSX, z:US_X
    lda #ROOM_EYE
    sta z:SFFX_POSY
    stz z:SFFX_POSY + 2
    PLACE SFFX_POSZ, z:US_Z
    jsr sffx_mtx_view
    SFFX_CMD_PTR SFFX_VIEW, 0, 0
    SFFX_CMD SFFX_CALL, 0, 0, ROOM_WORLD
    ; ---- the gem: a place, an angle, a mesh ---------------------------------------------
    phx
    ldx z:US_PLACE
    PLACE SFFX_POSX, {f:gem_places, x}
    PLACE SFFX_POSZ, {f:gem_places + 2, x}
    plx
    lda #ROOM_GEM_Y
    sta z:SFFX_POSY
    stz z:SFFX_POSY + 2
    lda z:ES_SFV_GO                 ; it turns with the picture's number
    xba
    and #$FF00
    asl a
    jsr sffx_mtx_yaw
    SFFX_CMD_PTR SFFX_MODEL, 0, 0
    SFFX_CMD SFFX_CALL, 0, 0, ROOM_GEM
    SFFX_CMD SFFX_DRAW, 0, 0, 0             ; always last
    rts

gem_places:
    ROOM_GEM_PLACES                 ; x, z, x 256 (tools/gen_sffx_room.py)

; =============================================================================
; the text line: "GEMS 03 OF 10"
; =============================================================================
T_CHAR = SFV_T_ATTR | (SFV_FONT_TILE - 32)

text_line:
    .a16
    .i16
    lda z:ES_SFV_TEXTON             ; the last one is not on the screen yet
    bne @out
    lda z:US_GEMS
    inc a
    cmp z:US_DRAWN
    beq @out                        ; nothing new to say
    sta z:US_DRAWN
    ldx #0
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
    cpx #LINE_CHARS
    bcc :-
    lda z:US_GEMS                   ; 0..ROOM_GEMS, two digits
    cmp #10
    bcc :+
    sbc #10
    pha                             ; WIDTH-RISK: A16 push, A16 pull below
    lda #T_CHAR + '1'
    sta f:ES_SFV_TEXT_LONG + (SFV_COL0 + LINE_DIGITS) * 2
    pla
:   clc
    adc #T_CHAR + '0'
    sta f:ES_SFV_TEXT_LONG + (SFV_COL0 + LINE_DIGITS + 1) * 2
    lda #1
    sta z:ES_SFV_TEXTON
@out:
    .a16
    rts

line_text:
    .byte "GEMS 00 OF 10 START GIVES UP"
LINE_CHARS  = 28
LINE_DIGITS = 5
.endscope
