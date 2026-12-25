; Live encounter logic. Positions in the arena are 0..511.
; TICK: ok -- simulation advances once per generated picture.
.macro CW_PLAYER lo,hi,dst
    lda z:lo
    xba
    and #255
    sta z:dst
    lda z:hi
    xba
    ora z:dst
    sta z:dst
.endmacro
.macro CW_LAUNCH origin,target,pos,vel
    lda z:origin
    asl a
    asl a
    asl a
    asl a
    asl a
    sta z:pos
    lda z:target
    sec
    sbc z:origin
    sta z:vel
.endmacro
.macro CW_ADV pos,vel
    lda z:pos
    clc
    adc z:vel
    sta z:pos
.endmacro
.macro CW_INT pos
    lda z:pos
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
.endmacro
.macro CW_TEST pos,target,radius,miss
    CW_INT pos
    sec
    sbc z:target
    clc
    adc #radius
    cmp #(2*radius+1)
    bcs miss
.endmacro

; TICK: ok -- once a PICTURE (two display frames); PAL plays it 17% slower
warden_tick:
    .a16
    .i16
    CW_PLAYER US_X,US_XH,US_PX
    CW_PLAYER US_ZL,US_ZH,US_PZ
    lda z:US_Y
    xba
    and #255
    sta z:US_PY
    lda z:US_HURT
    beq :+
    dec z:US_HURT
    bne :+
    lda z:US_HP
    bne :+
    lda #5
    sta z:US_HP
:   lda z:US_GLOW
    beq :+
    dec z:US_GLOW
:   lda z:ES_SFV_GO
    and #255
    asl a
    asl a
    asl a
    tax
    lda f:patrol,x
    sta z:US_EX
    lda f:patrol+2,x
    sta z:US_EY
    lda f:patrol+4,x
    sta z:US_EZ
    ; atan2 of camera relative to sentry, quantized in 16-unit bins.
    lda z:US_PZ
    sec
    sbc z:US_EZ
    clc
    adc #(32*16+8)
    and #(63 << 4)
    asl a
    asl a
    asl a
    sta z:US_T
    lda z:US_PX
    sec
    sbc z:US_EX
    clc
    adc #(32*16+8)
    lsr a
    lsr a
    lsr a
    and #126
    ora z:US_T
    tax
    lda f:tracking,x
    sta z:US_HEADING
    lda z:ES_SFV_GO
    and #63
    sta z:US_CYCLE
    cmp #32
    bne @move
    ; At 5 fractional bits the launch delta reaches the sampled target
    ; exactly 32 pictures later. Never re-aim an in-flight bolt.
    CW_LAUNCH US_EX,US_PX,US_BX,US_VX
    CW_LAUNCH US_EY,US_PY,US_BY,US_VY
    CW_LAUNCH US_EZ,US_PZ,US_BZ,US_VZ
    lda #49
    sta z:US_SHOT
    inc z:US_SHOTS
@move:
    lda z:US_SHOT
    bne :+
    rts
:   dec z:US_SHOT
    bne :+
    inc z:US_WHIFFS
    rts
:   CW_ADV US_BX,US_VX
    CW_ADV US_BY,US_VY
    CW_ADV US_BZ,US_VZ
    ; Full-height columns and walls are solid. Keep the same clearance
    ; as the flight grid so a bolt cannot slip through cover.
    lda z:US_BX
    cmp #(512 << 5)
    bcs @block
    lda z:US_BZ
    cmp #(512 << 5)
    bcs @block
    lsr a
    lsr a
    and #(31 << 7)
    sta z:US_T
    lda z:US_BX
    xba
    and #255
    lsr a
    ora z:US_T
    tax
    lda f:walk_grid,x
    and #1
    bne :+
@block:
    inc z:US_BLOCKS
    stz z:US_SHOT
    rts
:   CW_TEST US_BX,US_PX,14,@safe
    CW_TEST US_BZ,US_PZ,14,@safe
    CW_TEST US_BY,US_PY,18,@safe
    stz z:US_SHOT
    inc z:US_HITS
    dec z:US_HP
    lda #5
    sta z:US_HURT
    lda #HIT_PICTURES
    sta z:US_GLOW
@safe:
    rts

.macro CW_PLACE from,at
    lda z:from
    xba
    and #(255 << 8)
    sta z:at
    lda z:from
    xba
    and #255
    sta z:at+2
.endmacro
.macro CW_BOLT from,at
    lda z:from
    asl a
    asl a
    asl a
    sta z:at
    lda z:from
    xba
    and #255
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    sta z:at+2
.endmacro

warden_draw:
    .a16
    .i16
    SFFX_CMD SFFX_MATERIAL, 15, (119 | (11 << 8)), HALL_FX
    CW_PLACE US_EX,SFFX_POSX
    CW_PLACE US_EY,SFFX_POSY
    CW_PLACE US_EZ,SFFX_POSZ
    lda z:US_HEADING
    jsr sffx_mtx_yaw
    SFFX_CMD_PTR SFFX_MODEL,0,0
    phx
    lda z:ES_SFV_GO
    and #28
    tax
    lda f:pose_table,x
    sta z:ES_SFX_PTR
    lda f:pose_table+2,x
    sta z:ES_SFX_PTR+2
    plx
    SFFX_CMD_PTR SFFX_CALL,0,0
    lda z:US_CYCLE
    cmp #20
    bcc @bolt
    cmp #36
    bcs @bolt
    SFFX_CMD SFFX_SPRITE,15,0,HALL_WINDUP
@bolt:
    lda z:US_SHOT
    bne :+
    rts
:   CW_BOLT US_BX,SFFX_POSX
    CW_BOLT US_BY,SFFX_POSY
    CW_BOLT US_BZ,SFFX_POSZ
    lda #0
    jsr sffx_mtx_yaw
    SFFX_CMD_PTR SFFX_MODEL,0,0
    SFFX_CMD SFFX_SPRITE,15,0,HALL_ORB
    rts
