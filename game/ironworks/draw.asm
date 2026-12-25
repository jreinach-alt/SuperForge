; =============================================================================
; draw.asm - the display list of a picture. X = the cursor throughout
; =============================================================================
; ES_SFX_PTR = the list pointer at a table's row X
.macro PTR_FROM table
    lda f:table, x
    sta z:ES_SFX_PTR
    lda f:table + 2, x
    sta z:ES_SFX_PTR + 2
.endmacro

; a place (u16, units x 32) as a matrix word pair (units x 256)
.macro PLACE from, to
    lda from
    asl a
    asl a
    asl a
    sta z:to
    lda from
    xba
    and #$00FF
    .repeat 5
    lsr a
    .endrepeat
    sta z:to + 2
.endmacro
; ...a height: signed
.macro PLACE_S from, to
    PLACE {from}, to
    lda from
    bpl :+
    lda z:to + 2
    ora #$FFF8
    sta z:to + 2
:   .a16
.endmacro

draw:
    .a16
    .i16
    SFFX_CMD_FRAME PIC_W, PIC_H, 0
    ; ---- the palette: the frame round the picture reddens with a hit ------------------
    phx
    lda a:US_GLOW
    asl a
    tax
    lda f:glow_level, x
    clc
    adc a:US_ZT + ZT_PALS
    tax
    PTR_FROM iwf_tab
    plx
    SFFX_CMD_PTR SFFX_PALETTE, 0, 0
    lda a:US_FRESH
    beq :+
    stz a:US_FRESH
    lda a:US_ZT + ZT_SETUP          ; what the chip then keeps
    sta z:ES_SFX_PTR
    lda a:US_ZT + ZT_SETUP + 2
    sta z:ES_SFX_PTR + 2
    SFFX_CMD_PTR SFFX_CALL, 0, 0
:   lda a:US_ZT + ZT_FOG
    sta z:ES_SFX_PTR
    lda a:US_ZT + ZT_FOG + 2
    sta z:ES_SFX_PTR + 2
    SFFX_CMD_PTR SFFX_FOG, 0, 0
    jsr draw_hands                  ; first, so that a crowded picture never loses them
    lda z:US_MODE                   ; behind a page of text the rooms are dim
    beq :+
    cmp #MODE_PAUSE
    beq :+
    cmp #MODE_DEAD
    bcc :++
    cmp #MODE_LEAVE
    beq :++
:   SFFX_CMD SFFX_FOG, 0, 0, IW_DARK
:
    ; ---- the camera --------------------------------------------------------------------
    lda z:US_YAW
    sta z:SFFX_YAW
    stz z:SFFX_PITCH
    PLACE z:US_PX, SFFX_POSX
    PLACE z:US_PZ, SFFX_POSZ
    jsr eye_height
    PLACE_S z:US_K, SFFX_POSY
    jsr sffx_mtx_view
    SFFX_CMD_PTR SFFX_VIEW, 0, 0
    jsr find_view
    lda z:US_MODE                   ; the result needs the list's matrices for its figures
    cmp #MODE_END
    beq :+
    jsr draw_actors
    jsr draw_shots
    jsr draw_flares
    jsr draw_doors
    jsr draw_items
:
    lda a:US_SWITCH
    beq :+
    lda a:US_ZT + ZT_ON
    sta z:ES_SFX_PTR
    lda a:US_ZT + ZT_ON + 2
    sta z:ES_SFX_PTR + 2
    SFFX_CMD_PTR SFFX_MATERIAL, IW_MAT_SWITCH, (6 | (6 << 4))
:   SFFX_CMD SFFX_MODEL, 0, 0, IW_IDENT     ; the rooms stand where they are
    jsr draw_rooms
    SFFX_CMD SFFX_DRAW, 0, 0, 0
    rts

glow_level:                         ; by pictures left: 4 bytes a palette
    .word 0, 4, 4, 8, 8, 12, 12, 16, 16, 16, 16, 12, 8, 4

; US_K = the eye, with the walk's bob
eye_height:
    .a16
    .i16
    lda z:US_EYE
    sta z:US_K
    lda f:US_OPT_LONG + OPT_BOB
    beq @x
    lda z:US_BOB                    ; up and down with each foot: twice a turn
    asl a
    jsr sffx_sin
    sta a:SFFX_MULA
    lda #(56 << 2)                  ; 1.75 units x 4...
    sta a:SFFX_MULB
    lda a:SFFX_MULR + 2             ; ...x 16,384 / 65,536
    clc
    adc z:US_K
    sta z:US_K
@x: .a16
    rts

; what can be seen from the player's square of the level, through doors that are not shut:
; a row for each set of doors in between (tools/sffx/fpw.py, view)
find_view:
    .a16
    .i16
    stz z:US_VIS
    phx
    lda z:US_PX                     ; the square of 64 units: 32 in a row, a word each
    xba
    and #$00F8
    lsr a
    lsr a
    sta z:US_T
    lda z:US_PZ
    and #(31 << 11)
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    ora z:US_T
    clc
    adc a:US_ZT + ZT_VISAT
    tax
    lda f:iwf_tab, x
    clc
    adc a:US_ZT + ZT_VIS
    sta a:US_VIEW
    tax
@row:
    .a16
    lda f:iwf_tab + 0, x
    ora f:iwf_tab + 2, x
    beq @done
    lda f:iwf_tab + 4, x            ; the doors in between
    and z:US_OPEN
    cmp f:iwf_tab + 4, x
    bne :+
    lda f:iwf_tab + 6, x
    tsb z:US_VIS
:   txa
    clc
    adc #8
    tax
    bra @row
@done:
    .a16
    plx
    rts

draw_rooms:
    .a16
    .i16
    lda a:US_VIEW
    sta z:US_ROW
@piece:
    .a16
    phx
    ldx z:US_ROW
    lda f:iwf_tab + 4, x            ; the doors in between
    and z:US_OPEN
    cmp f:iwf_tab + 4, x
    bne @skip
    PTR_FROM iwf_tab
    ora z:ES_SFX_PTR
    beq @done
    txa
    clc
    adc #8
    sta z:US_ROW
    plx
    SFFX_CMD_PTR SFFX_CALL, 0, 0
    bra @piece
@skip:
    .a16
    txa
    clc
    adc #8
    sta z:US_ROW
    plx
    bra @piece
@done:
    .a16
    plx
    rts

; every door that is not all the way up, between rooms that are seen. (The chip drops what is out
; of sight.) Its matrices are in ROM, one for each height
draw_doors:
    .a16
    .i16
    ldy #0
@door:
    .a16
    lda a:FPW_D_FULL, y
    and #$7FFF
    cmp a:FPW_D_POS, y
    jeq @next                       ; it is up
    phx
    tya
    asl a
    asl a
    asl a
    clc
    adc a:US_ZT + ZT_DOORS
    sta z:US_ROW
    tax
    lda f:iwf_tab + DR_ROOMS, x
    and z:US_VIS
    bne :+
    plx
    bra @next
:   tya
    asl a
    clc
    adc a:US_ZT + ZT_DOOR_AT
    tax
    lda a:FPW_D_POS, y
    jsr ninths                      ; x 32: its matrix
    clc
    adc f:iwf_tab + 0, x
    sta z:ES_SFX_PTR
    lda f:iwf_tab + 2, x
    adc #0
    sta z:ES_SFX_PTR + 2
    plx
    SFFX_CMD_PTR SFFX_MODEL, 0, 0
    phx
    ldx z:US_ROW
    PTR_FROM iwf_tab
    plx
    SFFX_CMD_PTR SFFX_CALL, 0, 0
@next:
    .a16
    iny
    iny
    tya
    lsr a
    cmp a:US_ZT + ZT_NDOORS
    jcc @door
    rts
; A = units a door has risen, in steps of FPW_DOOR_STEP -> A = the step x 32
ninths:
    .a16
    .i16
    sta a:SFFX_MULA
    lda #((1 << 15) / FPW_DOOR_STEP + 1)
    sta a:SFFX_MULB
    lda a:SFFX_MULR + 1             ; x 256 / 18
    and #$FF80
    lsr a
    lsr a
    rts

; ---- moving things -------------------------------------------------------------------------
; C = 1: the list has room for another matrix, and for the commands that go with it.
; X = the cursor, kept
room_left:
    .a16
    .i16
    lda z:ES_SFX_MTX
    cmp #(SFFX_AREA - 32 + 1)
    bcs @full
    cpx #(SFFX_MTX_AT - 30 * 8)     ; the rooms' rows come last
    bcs @full
    sec
    rts
@full:
    .a16
    clc
    rts

; A = a heading: turned that way, a quarter of the size (the models are drawn four times as fine),
; at SFFX_POSX... X kept
mtx_quarter:
    .a16
    .i16
    phx
    xba
    and #$00FF
    asl a
    tax
    lda f:TB_SINQ, x
    sta z:US_K
    lda f:TB_SINQ + 64 * 2, x
    ldx z:ES_SFX_MTX
    sta f:ES_SFX_SHADOW_LONG + 0, x
    sta f:ES_SFX_SHADOW_LONG + 16, x
    lda #(16 << 8)
    sta f:ES_SFX_SHADOW_LONG + 8, x
    lda z:US_K
    sta f:ES_SFX_SHADOW_LONG + 4, x
    eor #$FFFF
    inc a
    sta f:ES_SFX_SHADOW_LONG + 12, x
    lda #0
    bra mtx_rest

; a matrix that only moves a thing to SFFX_POSX.. (whole size). X kept
mtx_still:
    .a16
    .i16
    phx
    ldx z:ES_SFX_MTX
    lda #(64 << 8)
    sta f:ES_SFX_SHADOW_LONG + 0, x
    sta f:ES_SFX_SHADOW_LONG + 8, x
    sta f:ES_SFX_SHADOW_LONG + 16, x
    lda #0
    sta f:ES_SFX_SHADOW_LONG + 4, x
    sta f:ES_SFX_SHADOW_LONG + 12, x
mtx_rest:
    .a16
    .i16
    sta f:ES_SFX_SHADOW_LONG + 2, x
    sta f:ES_SFX_SHADOW_LONG + 6, x
    sta f:ES_SFX_SHADOW_LONG + 10, x
    sta f:ES_SFX_SHADOW_LONG + 14, x
    jmp sffx_mtx_pos                ; the tail of sffx's own two (X is on the stack)

; is a place worth drawing? In: US_DX, US_DZ = from the player to it, half coordinates.
; C = 0: yes; US_D = how far ahead. X, Y kept
in_view:
    .a16
    .i16
    lda z:US_DX                     ; (the products' high words: a quarter of the way)
    sta a:SFFX_MULA
    lda z:US_S
    sta a:SFFX_MULB
    lda a:SFFX_MULR + 2
    sta z:US_T
    lda z:US_DZ
    sta a:SFFX_MULA
    lda z:US_C
    sta a:SFFX_MULB
    lda a:SFFX_MULR + 2
    clc
    adc z:US_T
    asl a
    asl a
    sta z:US_D
    clc
    adc #(40 * UNIT / 2)
    bmi @no                         ; behind
    cmp #FAR_AWAY
    rts
@no:
    .a16
    sec
    rts

NEAR_MODEL = 250 * UNIT / 2         ; from here on the far model
draw_actors:
    .a16
    .i16
    lda a:US_ZT + ZT_NACTORS
    dec a
    asl a
    tay
@one:
    .a16
    lda a:US_A_BIT, y
    and z:US_VIS
    beq @skip
    lda a:US_A_STATE, y
    cmp #A_SLEEP
    bcc @skip
    jsr room_left
    bcc @skip
    HALF_DIFF {a:US_A_X, y}, z:US_PX, z:US_DX
    HALF_DIFF {a:US_A_Z, y}, z:US_PZ, z:US_DZ
    jsr in_view
    bcc @here
@skip:
    .a16
    jmp @next
@here:
    .a16
    PLACE {a:US_A_X, y}, SFFX_POSX
    PLACE {a:US_A_Z, y}, SFFX_POSZ
    PLACE_S {a:US_A_Y, y}, SFFX_POSY
    lda a:US_A_YAW, y
    phy
    jsr mtx_quarter
    ply
    SFFX_CMD_PTR SFFX_MODEL, 0, 0
    phx
    tyx
    jsr actor_pose                  ; A = which of its pictures, x 4
    sta z:US_K
    lda a:US_A_KIND, x
    tax
    cpx #WARDEN
    beq @boss
    lda z:US_D
    cmp #NEAR_MODEL
    bcc :+
    lda z:US_K
    adc #(44 - 1)                   ; (C is 1)
    sta z:US_K
:   lda f:pose_table, x
    clc
    adc z:US_K
    bra @pose
@boss:
    .a16
    lda #(TB_POSE_WARDEN - iwf_tab)
    clc
    adc z:US_K
@pose:
    .a16
    tax
    PTR_FROM iwf_tab
    plx
    SFFX_CMD_PTR SFFX_CALL, 0, 0
@next:
    .a16
    dey
    dey
    bmi :+
    jmp @one
:   rts
pose_table: .word TB_POSE_STOKER - iwf_tab, TB_POSE_RIVETER - iwf_tab

; X = a machine -> A = its pose x 4. X kept
actor_pose:
    .a16
    .i16
    lda a:US_A_KIND, x
    cmp #WARDEN
    bne :+
    jmp warden_pose
:   lda a:US_A_STATE, x
    cmp #A_WALK
    beq @walks
    cmp #A_SLEEP
    beq @first
    cmp #A_DIE
    beq @falls
    lsr a                           ; WIND 4, ATTACK 5, PAIN 6; DEAD 8 -> 10
    cmp #(A_DEAD / 2)
    bne :+
    lda #10
:   asl a
    asl a
    rts
@walks:
    .a16
    lda a:US_A_BF, x                ; it goes: a pose for four steps
    lda a:US_A_T, x
    and #(3 << 2)
    rts
@first:
    .a16
    lda #0
    rts
@falls:
    .a16
    lda a:US_A_T, x                 ; 7, 8, 9: four steps each
    and #(3 << 2)
    clc
    adc #(7 * 4)
    cmp #(10 * 4)
    bcc :+
    lda #(9 * 4)
:   rts

ITEM_FAR   = 370 * UNIT             ; 740 units
draw_items:
    .a16
    .i16
    lda z:US_STEPS                  ; they turn all alike, once round in four seconds
    lsr a
    lsr a
    and #31
    .repeat 5
    asl a
    .endrepeat
    sta z:US_N                      ; that heading's matrix, of the 32 each has in ROM
    lda a:US_ZT + ZT_NITEMS
    dec a
    asl a
    tay
@one:
    .a16
    lda a:US_I_ON, y
    and z:US_VIS
    jeq @next
    cpx #(SFFX_MTX_AT - 30 * 8)
    jcs @next
    phx
    tya
    asl a
    asl a
    adc a:US_ZT + ZT_ITEMS
    tax
    HALF_DIFF {f:iwf_tab + 2, x}, z:US_PX, z:US_DX
    HALF_DIFF {f:iwf_tab + 4, x}, z:US_PZ, z:US_DZ
    lda f:iwf_tab + 0, x
    asl a
    asl a
    sta z:US_ROW
    jsr in_view
    bcs @far
    cmp #ITEM_FAR
    bcs @far
    tya
    asl a
    clc
    adc a:US_ZT + ZT_ITEM_AT
    tax
    lda f:iwf_tab + 0, x
    clc
    adc z:US_N
    sta z:ES_SFX_PTR
    lda f:iwf_tab + 2, x
    adc #0
    sta z:ES_SFX_PTR + 2
    plx
    SFFX_CMD_PTR SFFX_MODEL, 0, 0
    phx
    ldx z:US_ROW
    PTR_FROM TB_POSE_ITEMS
    plx
    SFFX_CMD_PTR SFFX_CALL, 0, 0
@next:
    .a16
    dey
    dey
    jpl @one
    rts
@far:
    .a16
    plx
    bra @next

; A = an FX number, Y = a material slot, US_D = how far ahead: that slot shows it. ES_SFX_PTR = its sprite's record
; after it. Clobbers A, US_T
fx_material:
    .a16
    .i16
    asl a
    asl a
    sta z:US_T                      ; x 4: its record
    phx
    asl a
    clc
    adc a:US_ZT + ZT_FX
    tax
    lda f:iwf_tab + 0, x            ; its size and that it has holes
    pha                             ; WIDTH-RISK: A16 pushes, A16 pulls
    lda f:iwf_tab + 4, x
    sta z:ES_SFX_PTR
    lda f:iwf_tab + 6, x
    sta z:ES_SFX_PTR + 2
    pla
    plx
    sta f:ES_SFX_SHADOW_LONG + 2, x
    tya
    xba
    ora #SFFX_MATERIAL
    sta f:ES_SFX_SHADOW_LONG + 0, x
    lda z:ES_SFX_PTR
    sta f:ES_SFX_SHADOW_LONG + 4, x
    lda z:ES_SFX_PTR + 2
    sta f:ES_SFX_SHADOW_LONG + 6, x
    SFFX_STEP
    phx
    lda z:US_T
    lsr a
    tax
    lda f:TB_FX_NEAR, x             ; near by, a smaller one: nothing bright fills the picture
    ldx z:US_T
    cmp z:US_D
    bcc @size
    beq @size
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    txa
    clc
    adc #(IW_FX_COUNT * 4)
    tax
    pla
    lsr a
    cmp z:US_D
    bcc @size
    txa
    clc
    adc #(IW_FX_COUNT * 4)
    tax
@size:
    .a16
    PTR_FROM TB_FX_REC
    plx
    rts

; a sprite with material Y and the record in ES_SFX_PTR
fx_sprite:
    .a16
    .i16
    tya
    xba
    ora #SFFX_SPRITE
    sta f:ES_SFX_SHADOW_LONG + 0, x
    lda #0
    sta f:ES_SFX_SHADOW_LONG + 2, x
    lda z:ES_SFX_PTR
    sta f:ES_SFX_SHADOW_LONG + 4, x
    lda z:ES_SFX_PTR + 2
    sta f:ES_SFX_SHADOW_LONG + 6, x
    SFFX_STEP
    rts

draw_shots:
    .a16
    .i16
    stz z:US_N                      ; 1 once their material has been sent
    ldy #(SHOTS_MAX * 2 - 2)
@one:
    .a16
    lda a:US_S_T, y
    beq @skip
    jsr room_left
    bcc @skip
    HALF_DIFF {a:US_S_X, y}, z:US_PX, z:US_DX
    HALF_DIFF {a:US_S_Z, y}, z:US_PZ, z:US_DZ
    jsr in_view
    bcc @here
@skip:
    .a16
    jmp @next
@here:
    .a16
    PLACE {a:US_S_X, y}, SFFX_POSX
    PLACE {a:US_S_Z, y}, SFFX_POSZ
    lda a:US_S_Y, y
    sec
    sbc #(6 * UNIT)
    sta z:US_K
    PLACE_S z:US_K, SFFX_POSY
    phy
    jsr mtx_still
    SFFX_CMD_PTR SFFX_MODEL, 0, 0
    lda #IW_FX_BOLT
    ldy a:US_ZONE
    beq :+
    lda #IW_FX_ORB
:   ldy #MAT_SHOT
    jsr fx_material
    jsr fx_sprite
    ply
@next:
    .a16
    dey
    dey
    bmi :+
    jmp @one
:   rts

draw_flares:
    .a16
    .i16
    ldy #(FX_MAX * 2 - 2)
@one:
    .a16
    lda a:US_E_KIND, y
    bmi @skip
    lda a:US_E_T, y                 ; its time has not come
    bmi @skip
    jsr room_left
    bcc @skip
    HALF_DIFF {a:US_E_X, y}, z:US_PX, z:US_DX
    HALF_DIFF {a:US_E_Z, y}, z:US_PZ, z:US_DZ
    jsr in_view
    bcc @here
@skip:
    .a16
    jmp @next
@here:
    .a16
    phx
    lda a:US_E_KIND, y
    clc
    adc a:US_E_T, y
    tax
    lda f:flare_shows, x
    and #$00FF
    sta z:US_N
    asl a
    tax
    lda f:TB_FX_DOWN, x             ; its middle at the place
    plx
    asl a
    asl a
    asl a
    asl a
    asl a
    sta z:US_K
    lda a:US_E_Y, y
    sec
    sbc z:US_K
    sta z:US_K
    PLACE {a:US_E_X, y}, SFFX_POSX
    PLACE {a:US_E_Z, y}, SFFX_POSZ
    PLACE_S z:US_K, SFFX_POSY
    phy
    jsr mtx_still
    SFFX_CMD_PTR SFFX_MODEL, 0, 0
    lda 1, s
    lsr a
    clc
    adc #MAT_FLARE
    tay
    lda z:US_N
    jsr fx_material
    jsr fx_sprite
    ply
@next:
    .a16
    dey
    dey
    bmi :+
    jmp @one
:   rts

; ---- what is in the hands, and text: from the eye, in units of 1/16 and 1/64 ----------------
draw_hands:
    .a16
    .i16
    SFFX_CMD SFFX_VIEW, 0, 0, IW_VIEW0
    jsr draw_text
    lda z:US_MODE
    cmp #MODE_PLAY
    beq :+
    cmp #MODE_PAUSE
    beq :+
    cmp #MODE_LEAVE
    bne @no
    lda a:US_LEAD
    beq @no
:   bra @yes
@no:
    .a16
    rts
@yes:
    .a16
    lda f:US_OPT_LONG + OPT_MARK
    beq :+
    SFFX_CMD SFFX_MODEL, 0, 0, IW_MARK_AT
    SFFX_CMD SFFX_CALL, 0, 0, IW_MARK
:
    ; ---- where: the walk's sway, the kick, the change ------------------------------------
    lda #0
    sta z:US_DX                     ; right, up, ahead: units x 256
    sta z:US_DZ
    sta z:US_D
    lda f:US_OPT_LONG + OPT_BOB
    beq @kick
    lda z:US_BOB
    jsr sffx_sin
    ASR16
    ASR16
    ASR16
    ASR16
    ASR16
    ASR16
    ASR16                           ; +-128...
    sta z:US_DX
    ASR16
    clc
    adc z:US_DX
    sta z:US_DX                     ; ...and half as much again: 3/4 of a unit, 5 pixels
    lda z:US_BOB
    asl a
    jsr sffx_sin
    ABS16
    .repeat 8
    lsr a
    .endrepeat
    sta z:US_DZ
    lsr a
    clc
    adc z:US_DZ
    eor #$FFFF
    sta z:US_DZ
@kick:
    .a16
    phx
    lda a:US_GUN
    beq :+
    lda #(kick_b - kick_t)
:   sta z:US_T
    lda a:US_GT
    cmp #KICK_STEPS
    bcs @still
    asl a
    adc z:US_T
    tax
    lda z:US_D
    sec
    sbc f:kick_t, x                 ; back...
    sta z:US_D
    lda f:kick_t, x
    lsr a
    clc
    adc z:US_DZ                     ; ...and up
    sta z:US_DZ
@still:
    .a16
    lda a:US_SWAP
    beq :+
    asl a
    tax
    lda z:US_DZ
    sec
    sbc f:dips, x
    sta z:US_DZ
:   plx
    ; ---- the matrix ----------------------------------------------------------------------
    lda #IW_GUN_SIZE
    jsr mtx_plain
    SFFX_CMD_PTR SFFX_MODEL, 0, 0
    jsr gun_pose                    ; A = which picture
    asl a
    asl a
    sta z:US_K
    phx
    lda a:US_GUN
    beq :+
    lda #(TB_POSE_BREAKER - TB_POSE_TACKER)
:   clc
    adc z:US_K
    tax
    PTR_FROM TB_POSE_TACKER
    plx
    SFFX_CMD_PTR SFFX_CALL, 0, 0
    ; ---- the light at the muzzle: one picture --------------------------------------------
    lda a:US_GT
    bne @out
    lda a:US_GUN
    bne @big
    lda z:US_DX
    clc
    adc #IW_MUZZLE_TACKER_X
    sta z:US_DX
    lda z:US_DZ
    clc
    adc #.loword(IW_MUZZLE_TACKER_Y - IW_FLASH_DOWN_TACKER)
    sta z:US_DZ
    lda z:US_D
    clc
    adc #IW_MUZZLE_TACKER_Z
    sta z:US_D
    lda #IW_FX_FLASH_T
    bra @flash
@big:
    .a16
    lda z:US_DX
    clc
    adc #IW_MUZZLE_BREAKER_X
    sta z:US_DX
    lda z:US_DZ
    clc
    adc #.loword(IW_MUZZLE_BREAKER_Y - IW_FLASH_DOWN_BREAKER)
    sta z:US_DZ
    lda z:US_D
    clc
    adc #IW_MUZZLE_BREAKER_Z
    sta z:US_D
    lda #IW_FX_FLASH_B
@flash:
    .a16
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    lda #(64 << 8)
    jsr mtx_plain
    SFFX_CMD_PTR SFFX_MODEL, 0, 0
    pla
    ldy #MAT_FLASH
    jsr fx_material
    jsr fx_sprite
@out:
    .a16
    rts

KICK_STEPS = 8
; Units x 256, by steps since the shot. The nearest corner of a weapon stays more than 8 units from the eye even
; at the largest kick, or the chip cuts its back away and one looks into it (tests/iwf_solid.py)
kick_t: .word 345, 195, 90, 30, 0, 0, 0, 0
kick_b: .word 900, 780, 600, 420, 270, 150, 75, 30
dips:   .word 0, 300, 630, 1050, 1500, 1950, 1500, 1050, 630, 300, 90

; A = the size (1.0 = 64 << 8); US_DX, US_DZ, US_D = right, up, ahead, units x 256, signed ->
; a matrix that does not turn. X kept
mtx_plain:
    .a16
    .i16
    phx
    ldx z:ES_SFX_MTX
    sta f:ES_SFX_SHADOW_LONG + 0, x
    sta f:ES_SFX_SHADOW_LONG + 8, x
    sta f:ES_SFX_SHADOW_LONG + 16, x
    lda #0
    sta f:ES_SFX_SHADOW_LONG + 2, x
    sta f:ES_SFX_SHADOW_LONG + 4, x
    sta f:ES_SFX_SHADOW_LONG + 6, x
    sta f:ES_SFX_SHADOW_LONG + 10, x
    sta f:ES_SFX_SHADOW_LONG + 12, x
    sta f:ES_SFX_SHADOW_LONG + 14, x
    ldy #0
    lda z:US_DX
    sta z:SFFX_POSX
    bpl :+
    dey
:   sty z:SFFX_POSX + 2
    ldy #0
    lda z:US_DZ
    sta z:SFFX_POSY
    bpl :+
    dey
:   sty z:SFFX_POSY + 2
    ldy #0
    lda z:US_D
    sta z:SFFX_POSZ
    bpl :+
    dey
:   sty z:SFFX_POSZ + 2
    jmp sffx_mtx_pos                ; the tail of sffx's own two (X is on the stack)

; A = the picture of the weapon: idle, fire0, fire1, load0-2
gun_pose:
    .a16
    .i16
    phx
    lda a:US_GT
    cmp #B_PERIOD
    bcc :+
    lda #(B_PERIOD - 1)
:   tax
    lda a:US_GUN
    bne :+
    lda f:pose_t, x
    bra :++
:   lda f:pose_b, x
:   and #$00FF
    plx
    rts
pose_t: .byte 1, 2, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
pose_b: .byte 1, 1, 2, 2, 2, 0, 0, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 3, 3, 0, 0, 0, 0, 0, 0

; ---- text --------------------------------------------------------------------------------
; A = a line of text (IW_T_*), US_DX = columns right of the middle, US_DZ = the line it hangs from
text_at:
    .a16
    .i16
    sta z:US_K
    lda z:US_DX
    jsr pixels
    sta z:US_DX
    lda #72
    sec
    sbc z:US_DZ
    jsr pixels
    sta z:US_DZ
    lda #IW_TEXT_Z
    sta z:US_D
    lda #(1 << 8)                   ; 1 / 64
    jsr mtx_plain
    SFFX_CMD_PTR SFFX_MODEL, 0, 0
    phx
    lda z:US_K
    asl a
    asl a
    tax
    PTR_FROM TB_TEXTS
    plx
    SFFX_CMD_PTR SFFX_CALL, 0, 0
    rts
; A pixels -> units x 256 at the text's distance
pixels:
    .a16
    .i16
    sta a:SFFX_MULA
    lda #(IW_PX * 16)
    sta a:SFFX_MULB
    lda a:SFFX_MULR + 1             ; / 256
    rts

.macro TEXT id, right, line
    lda #.loword(right)
    sta z:US_DX
    lda #(line)
    sta z:US_DZ
    lda #id
    jsr text_at
.endmacro

draw_text:
    .a16
    .i16
    phx
    ldx z:US_MODE
    lda f:draws, x
    sta z:US_T
    plx
    jmp (US_T)
draws:
    .word text_title, text_play, text_pause, text_dead, text_none, text_end
text_none:
    .a16
    rts
text_play:
    .a16
    .i16
    lda a:US_SIGN                   ; the Warden's: CHARGE, DODGE!
    beq :+
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    stz z:US_DX
    lda #20
    sta z:US_DZ
    pla
    jsr text_at
:   lda a:US_MSGT
    beq :+
    stz z:US_DX
    lda #34
    sta z:US_DZ
    lda a:US_MSG
    jsr text_at
:   rts
text_dead:
    .a16
    .i16
    lda a:US_OVER
    cmp #14
    bcc :+
    TEXT IW_T_DEAD, 0, 50
    lda a:US_OVER
    cmp #30
    bcc :+
    TEXT IW_T_AGAIN, 0, 80
:   rts
; the result: what it took
text_end:
    .a16
    .i16
    TEXT IW_T_WON, 0, 14
    lda a:US_OVER
    cmp #20
    jcc @x
    TEXT IW_T_TIME, -40, 34
    TEXT IW_T_SHOTS, -40, 46
    TEXT IW_T_HITS, -40, 58
    TEXT IW_T_KILLS, -40, 70
    TEXT IW_T_SECRETS, -40, 82
    TEXT IW_T_FELL, -40, 94
    TEXT IW_T_THANKS, 0, 120
    lda a:US_TIME                   ; steps -> seconds
    clc
    adc a:US_TIME + 2
    ldy #0
:   cmp #SECOND
    bcc :+
    sbc #SECOND
    iny
    bra :-
:   tya
    ldy #0
:   cmp #60
    bcc :+
    sbc #60
    iny
    bra :-
:   pha                             ; WIDTH-RISK: A16 push, A16 pull
    phy
    lda #34
    sta z:US_YY
    lda #56
    jsr digits_at
    pla
    jsr number                      ; minutes
    TEXT IW_T_COLON, 64, 34
    lda #72
    jsr digits_at
    pla
    cmp #10
    bcs :+
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    lda #0
    jsr digit
    pla
:   jsr number                      ; seconds
    lda a:US_SHOTS
    ldy #46
    jsr number_line
    lda a:US_HITS
    ldy #58
    jsr number_line
    lda a:US_KILLS
    ldy #70
    jsr number_line
    lda a:US_SECRETS
    ldy #82
    jsr number_line
    TEXT IW_T_OF, 86, 82
    lda a:US_DEATHS
    ldy #94
    jsr number_line
    lda #136
    jsr text_timing
@x: .a16
    rts
SECOND = 30                         ; steps

; A = a number, Y = its line
number_line:
    .a16
    .i16
    sty z:US_YY
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    lda #56
    jsr digits_at
    pla
; A = 0..9,999 from column US_LEFT on, on line US_YY
number:
    .a16
    .i16
    ldy #0
    sty a:US_SOME
    ldy #6
@place:
    .a16
    phy                             ; WIDTH-RISK: I16 push, pulled below
    phx
    tyx
    ldy #0
:   cmp f:tens, x
    bcc :+
    sbc f:tens, x
    iny
    bra :-
:   plx
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    tya
    ora a:US_SOME
    sta a:US_SOME
    beq :+
    tya
    jsr digit
:   pla
    ply
    dey
    dey
    bne @place
; A = 0..9: a digit, and on to the next column
digit:
    .a16
    .i16
    clc
    adc #IW_T_DIGIT
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    lda a:US_LEFT
    sta z:US_DX
    clc
    adc #8
    sta a:US_LEFT
    lda z:US_YY
    sta z:US_DZ
    pla
    jmp text_at
digits_at:
    .a16
    .i16
    sta a:US_LEFT
    rts
tens: .word 1, 10, 100, 1000

; US_N lines of ids at Y (bank 0 table), 12 lines apart from line US_YY; the cursor beside US_PICK
text_title:
    .a16
    .i16
    lda a:US_ZT + ZT_LOGO           ; the logo has a material of its own
    sta z:ES_SFX_PTR
    lda a:US_ZT + ZT_LOGO + 2
    sta z:ES_SFX_PTR + 2
    SFFX_CMD_PTR SFFX_MATERIAL, MAT_FLASH, (8 | (7 << 4) | (2 << 10))
    TEXT IW_T_LOGO, 0, 1
    TEXT IW_T_NEW, 0, 84
    lda #84
    sta z:US_YY
    lda f:US_OPT_LONG + OPT_SKILL
    clc
    adc #IW_T_SKILL_0
    jsr text_next
    jsr text_options
    jmp text_cursor
text_pause:
    .a16
    .i16
    TEXT IW_T_PAUSE, 0, 22
    TEXT IW_T_RESUME, 0, 42
    lda #42
    sta z:US_YY
    jsr text_options
    lda #IW_T_QUIT
    jsr text_next
    TEXT IW_T_HELP1, 0, 116
    TEXT IW_T_HELP2, 0, 126
    TEXT IW_T_HELP3, 0, 136
    lda #6
    jsr text_timing
    lda #42
    jmp text_cursor_at
; how near the pictures' upload comes to its limits, on line A: the line it goes on after the NMI
; (233 is too late) and the line it is done on (36 is). For a photograph of a console
text_timing:
    .a16
    .i16
    sta z:US_YY
    lda #.loword(-104)
    jsr digits_at
    lda f:ES_SFV_DIAG_LONG + SFV_D_END
    jsr number
    lda #.loword(-72)
    jsr digits_at
    lda f:ES_SFV_DIAG_LONG + SFV_D_END + 4
    jsr number
    lda #.loword(-48)               ; and how many pictures were late
    jsr digits_at
    lda f:ES_SFV_DIAG_LONG + SFV_D_LATE
    jmp number

text_cursor:
    .a16
    lda #84
text_cursor_at:
    .a16
    .i16
    sta z:US_DZ
    lda a:US_PICK                   ; 10 lines apart
    asl a
    sta z:US_T
    asl a
    asl a
    adc z:US_T
    adc z:US_DZ
    sta z:US_DZ
    lda #.loword(-72)
    sta z:US_DX
    lda #IW_T_CURSOR
    jmp text_at
text_options:
    .a16
    .i16
    lda f:US_OPT_LONG + OPT_TURN
    clc
    adc #IW_T_TURN_0
    jsr text_next
    lda f:US_OPT_LONG + OPT_BOB
    clc
    adc #IW_T_BOB_0
    jsr text_next
    lda f:US_OPT_LONG + OPT_RUN
    clc
    adc #IW_T_RUN_0
    jsr text_next
    lda f:US_OPT_LONG + OPT_MARK
    clc
    adc #IW_T_MARK_0
; A = a text, 10 lines under the last
text_next:
    .a16
    .i16
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    lda z:US_YY
    clc
    adc #10
    sta z:US_YY
    sta z:US_DZ
    stz z:US_DX
    pla
    jmp text_at
