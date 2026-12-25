; =============================================================================
; film - the one scene: every picture as its row in the timeline says
; =============================================================================
; The clock counts VBlanks in 1/60 s, on a 50 Hz console 1.2 of them each. A picture lasts two
; frames; on the first the GSU begins the one stated on the frame before, on the second the next
; is stated: the one whose time it will be. So a late picture makes the film leave one out, and
; never makes it slower than its music.
.scope film

STG  = ES_FS_STAGE_LONG
OB0  = STG + FI_OBJ

; From the NMI: time goes on. A8 I16. Clobbers A.
clock:
    .a8
    .i16
    rep #$20
    .a16
    lda f:US_HOLD
    bne @out
    lda z:US_CLOCK
    clc
    adc z:US_RATE
    sta z:US_CLOCK
    bcc @out
    inc z:US_CLOCK + 2
@out:
    .a16
    sep #$20
    .a8
    rts

enter:
    rep #$30                        ; resync after main.asm's segments
    .a16
    .i16
    sep #$20
    .a8
    lda #7
    sta a:$2105                     ; BGMODE / TM seeds (HDMA from the first view)
    stz a:$212C
    rep #$20
    .a16
    jsr fs_arm
    lda #0
    sta f:US_CARD
    lda z:ES_MTAP_ON                ; THE POWER RULE
    sta z:FS_HALT                   ; (the chip is not started then, but all the NMI looks at has to be set up)
    stz z:US_CLOCK
    stz z:US_CLOCK + 2
    stz z:US_PIC
    stz z:US_DRAWN
    stz z:US_SHOWN
    stz z:US_FRESH
    stz z:US_SKIPS
    lda #0
    sta f:US_STEP
    sta f:US_MASK
    sta f:US_WAIT
    inc a
    sta f:US_HOLD                   ; the clock waits for Start
    sta f:US_TITLE
    ldx #FILM_NTSC
    lda a:$213F                     ; bit 4: a 50 Hz console
    and #$0010
    beq :+
    ldx #FILM_PAL
:   stx z:US_RATE
    txa
    sta f:US_PACE
    lda #0
    sta f:US_LAG
    stz z:FW_STEP
    ldx #ES_R_WAY_00_ADDR
    lda #ES_R_WAY_00_BANK
    jsr fg_arm
    jsr set
    jsr state
    ldx #0
    jsr fw_arm
    sep #$20
    .a8
    lda #ES_V_FW_MAP1_SC_BASE
    ldy #((FW_CHARS << 4) | FW_CHARS)
    jsr fw_bg1
    rep #$20
    .a16
    jsr pieces
    jsr fs_go                       ; the first picture is up two frames in
    jsr fs_draw
    sep #$20
    .a8
    lda #((1 << ES_H_FSAB_CH) | (1 << ES_H_FSCD_CH) | (1 << ES_H_BGM_CH) | (1 << ES_H_TMI_CH) | (1 << ES_H_FSCOL_CH) | (1 << ES_H_FSBG_CH) | (1 << ES_H_FSWIN_CH))
    sta z:ES_SM_NMI+2               ; HDMAEN shadow
    rep #$20
    .a16
    lda z:FS_HALT
    beq :+
    lda #2
    jmp card::raise
:   rts

exit:
    .a16
    .i16
    rts

tick:
    .a16
    .i16
    lda f:US_CARD
    beq :+
    jmp card::tick
:   lda z:FS_ERR
    bne @lost
    lda z:FS_AGE
    and #$00FF
    cmp #FS_LIMIT_AGE
    bcs @lost
    jsr fs_begin                    ; FIRST: finish the picture that just went up
    php
    jsr hands
    jsr song
    plp
.ifdef AG_CONSOLE
    jsr check::over
.endif
    bcc @state
    lda z:US_FRESH
    beq @out
    stz z:US_FRESH
    lda z:US_PIC                    ; and begin the one stated on the frame before
    sta z:US_DRAWN
    sta z:FG_UNTIL                  ; the ground may come as far as it needs
    jsr pieces
    jsr tape_send
    jsr fs_go
.ifdef AG_CONSOLE
    jsr fs_draw
    jmp check::picture
.else
    jmp fs_draw
.endif
@lost:
    .a16
    lda #0                          ; the chip does not answer, or not any more
    jmp card::raise
@state:
    .a16
    lda z:US_FRESH                  ; (a late picture: this one is stated already)
    bne @out
    lda z:US_CLOCK + 1              ; whole frames
    lsr a                           ; pictures
    inc a
    cmp #FILM_N
    bcc :+
    lda #(FILM_N - 1)               ; the last one stays
:   cmp z:US_DRAWN
    bcc @out
    cmp #(TAPE_FROM + 1)            ; none of the recorded pictures may be left out: each is made from the one before it
    bcc :+
    ldx z:US_DRAWN
    cpx #(TAPE_FROM + TAPE_N)
    bcs :+
    dec a
    cmp z:US_DRAWN
    bcc @next
    lda z:US_CLOCK + 1              ; behind (a 50 Hz console has no time for 30 a second): the film's clock waits,
    sec                             ;   and what it is behind is made good after the recording (`catch`)
    sbc z:US_DRAWN
    sbc z:US_DRAWN
    asl a                           ; quarters of a frame
    asl a
    clc
    adc f:US_LAG
    sta f:US_LAG
    lda z:US_DRAWN
    asl a
    sta z:US_CLOCK + 1
    lsr a
@next:
    .a16
    inc a
:   pha
    sec
    sbc z:US_DRAWN
    beq :+
    dec a
    clc
    adc z:US_SKIPS
    sta z:US_SKIPS
:   pla
    sta z:US_PIC
    jsr catch
    jsr tape_fetch
    jsr state
    lda #1
    sta z:US_FRESH
@out:
    .a16
    rts

; Behind the song? Then the film's clock runs a tenth faster until it is not; on a 60 Hz console it never is.
; Clobbers A.
catch:
    .a16
    .i16
    lda z:US_PIC
    cmp #(TAPE_FROM + TAPE_N)
    bcc @out                        ; in the recording it cannot go faster
    lda f:US_LAG
    beq @out
    dec a                           ; two VBlanks a picture, CATCH / 256 more in each: a quarter of a frame
    sta f:US_LAG
    beq @even
    lda f:US_PACE
    clc
    adc #CATCH
    sta z:US_RATE
@out:
    .a16
    rts
@even:
    .a16
    lda f:US_PACE
    sta z:US_RATE
    rts

; What the GSU has to know of picture US_PIC. Clobbers A, X, Y, US_T0, T1.
state:
    .a16
    .i16
    phb
    lda z:US_PIC
    xba                             ; 1,024 pictures a bank
    lsr a
    lsr a
    and #$003F
    clc
    adc #ES_R_FILM_CAM_0_BANK
    sep #$20
    .a8
    pha
    rep #$20
    .a16
    lda z:US_PIC
    .repeat 5
    asl a
    .endrepeat
    ora #ES_R_FILM_CAM_0_ADDR
    tax
    sep #$20
    .a8
    plb                             ; DB = the row's bank: only a:CR_*, x and f: until it is back
    rep #$20
    .a16
    lda a:CR_X, x
    sta f:STG + FI_CAMX
    lda a:CR_Y, x
    sta f:STG + FI_CAMY
    lda a:CR_HEAD, x
    sta f:STG + FI_HEAD
    lda a:CR_ALT, x
    sta f:STG + FI_ALT
    lda a:CR_INV, x
    sta f:STG + FI_INV
    sta f:OB0 + 0 * FR_BYTES + FR_SIZE
    sta f:OB0 + 1 * FR_BYTES + FR_SIZE
    sta f:OB0 + 2 * FR_BYTES + FR_SIZE
    lda a:CR_PAN, x
    sta z:FS_PANX
    lda a:CR_NOSE, x
    and #$00FF
    cmp #$0080
    bcc :+
    ora #$FF00
:   sta z:FS_SHIFT
    lda a:CR_NOSE + 1, x
    and #$00FF
    sta z:US_T0                     ; the step
    ; ---- the plane: shadow, propeller, itself -----------------------------------------------
    lda a:CR_SU, x
    cmp #$8000                      ; nobody would see it
    bne :+
    lda #0
    sta f:OB0 + 0 * FR_BYTES + FR_SIZE
:   sta f:OB0 + 0 * FR_BYTES + FR_X
    lda a:CR_SD, x
    sta f:OB0 + 0 * FR_BYTES + FR_Y
    lda a:CR_U, x
    sta f:OB0 + 1 * FR_BYTES + FR_X
    sta f:OB0 + 2 * FR_BYTES + FR_X
    lda a:CR_D, x
    sta f:OB0 + 2 * FR_BYTES + FR_Y
    inc a
    sta f:OB0 + 1 * FR_BYTES + FR_Y
    lda a:CR_H, x
    sta f:OB0 + 1 * FR_BYTES + FR_H
    sta f:OB0 + 2 * FR_BYTES + FR_H
    lda a:CR_YAW, x
    sta f:OB0 + 1 * FR_BYTES + FR_YAW
    sta f:OB0 + 2 * FR_BYTES + FR_YAW
    lda a:CR_ROLL + 1, x            ; the shadow lies flat: its heading is its own
    and #$00FF
    sta f:OB0 + 0 * FR_BYTES + FR_YAW
    lda a:CR_ROLL, x
    and #$00FF
    ora #(FILM_LIFT << 8)
    sta f:OB0 + 1 * FR_BYTES + FR_ROLL
    sta f:OB0 + 2 * FR_BYTES + FR_ROLL
    ; ---- the light: 64 headings a step, 4 B each ----------------------------------------------
    lda a:CR_SUN, x
    and #$00FC
    sta z:US_T1
    lda a:CR_SUN + 1, x
    and #$00FF
    tay                             ; the sun's line
    lda a:CR_SUNX, x
    plb
    pha
    phy
    jsr lean
    ply
    pla
    pha
    phy
    lda z:US_T1
    pha
    jsr title                       ; its letters stand in front of the sun
    pla
    sta z:US_T1
    ply
    pla
    jsr heaven
    lda f:US_BLADE                  ; the propeller stands until the engine catches
    asl a
    tax
    lda a:props, x
    sta f:OB0 + 1 * FR_BYTES + FR_MESH
    lda z:US_T0
    xba
    ora z:US_T1
    tax
    lda f:ag_light, x
    jsr light_word
    sta f:STG + FI_LIGHT + 0
    lda f:ag_light + 1, x
    jsr light_word
    sta f:STG + FI_LIGHT + 2
    lda f:ag_light + 2, x
    jsr light_word
    sta f:STG + FI_LIGHT + 4
    lda f:ag_light + 3, x
    and #$00FF
    sta f:STG + FI_AMB
    jsr events
    jsr tape
    ; ---- the hour: palettes, haze ------------------------------------------------------------
    lda z:US_T0
    .repeat 5
    asl a
    .endrepeat
    sta z:US_T1
    asl a
    clc
    adc z:US_T1
    adc #ES_R_AG_HAZE_ADDR
    sta z:FS_HAZE
    ldx #0
    lda z:US_T0
    cmp #LIT_FROM
    bcc :+
    cmp #LIT_TO
    bcs :+
    ldx #TS_LIT
:   stx z:FS_SUB
    cmp f:US_STEP
    beq @same
    ldx z:FW_CHUNK
    cpx #(FW_CHUNKS * 2)
    bcc @same                       ; the last one is still going up
    sta f:US_STEP
    jmp fw_step
@same:
    .a16
    rts
props:  .word FSJ_MESH_PROP0, FSJ_MESH_PROP1, FSJ_MESH_PROP2, FSJ_MESH_PROP3

PATH_AT = ES_R_FILM_MORE_2_ADDR + PATH_ENDS + (ES_R_FILM_MORE_2_BANK << 16)      ; behind film_more's rows
; How the picture leans: film_more's row. A16 I16. Clobbers A, X.
lean:
    .a16
    .i16
    phb
    lda z:US_PIC
    xba                             ; 2,048 pictures a bank
    lsr a
    lsr a
    lsr a
    and #$001F
    clc
    adc #ES_R_FILM_MORE_0_BANK
    sep #$20
    .a8
    pha
    rep #$20
    .a16
    lda z:US_PIC
    .repeat 4
    asl a
    .endrepeat
    ora #ES_R_FILM_MORE_0_ADDR
    tax
    sep #$20
    .a8
    plb                             ; DB = the row's bank
    rep #$20
    .a16
    lda a:CR_LEAN + 0, x
    sta f:STG + FI_LEAN
    lda a:CR_LEAN + 2, x
    sta f:STG + FI_LEAN2
    lda a:CR_LEAN + 4, x
    sta f:STG + FI_LEAN3
    lda a:CR_PATH + 1, x            ; its high byte: the propeller, and x 4 how far the black bars are in
    pha
    and #3
    sta f:US_BLADE
    pla
    and #$00FC
    lsr a
    lsr a
    sta z:FS_BARS
    clc
    adc #(FS_TOPV - TOP_BAR)
    sta f:STG + FI_TOP
    lda #(FS_BOTV - TOP_BAR + 1)    ; (a sprite's line is on screen one before the V counter's: the last one was without solids)
    sec
    sbc z:FS_BARS
    sta f:STG + FI_BOT
    lda a:CR_PATH + 0, x
    and #$00FF
    sta f:STG + FI_PATH
    lda a:CR_PATH + 2, x
    sta f:STG + FI_PATH_X
    lda a:CR_PATH + 4, x
    sta f:STG + FI_PATH_WET
    lda z:US_PIC
    sta f:STG + FI_PATH_T
    phx                             ; where the column ends, and how it thins out: a table of its own while that changes
    ldy #0
    sec
    sbc #PATH_FROM
    bcc @all
    cmp #(PATH_TO - PATH_FROM)
    bcs @off
    asl a
    asl a
    tax
    lda f:PATH_AT + 2, x
    tay
    lda f:PATH_AT, x
    bra @ends
@off:
    .a16
    lda #PATH_SKY                   ; off the water
    bra @ends
@all:
    .a16
    lda #PATH_ALL
@ends:
    .a16
    sta f:STG + FI_PATH_L
    tya
    sta f:STG + FI_PATH_K
    plx
    lda #PATH_COLS
    sta f:STG + FI_PATH_C
    lda a:CR_TILT + 0, x
    sta z:FS_ROLL
    lda a:CR_TILT + 2, x
    sta z:FS_ROLLS
    plb
    rts

; A signed byte of light x 16. A16. Clobbers A.
light_word:
    .a16
    and #$00FF
    cmp #$0080
    bcc :+
    ora #$FF00
:   .repeat 4
    asl a
    .endrepeat
    rts

; A = the column of the sun or the moon, Y = its line; US_T0 = the step. Four raw sprites. Clobbers A, X.
heaven:
    .a16
    .i16
    cmp #$8000
    bne :+
    rts
:   pha
    lda f:STG + FI_NRAW
    pha
    clc
    adc #4
    sta f:STG + FI_NRAW
    pla
    jsr six
    tax                             ; behind what is there
    pla
    sta f:STG + FI_RAWS + 0, x
    sta f:STG + FI_RAWS + 12, x
    clc
    adc #16
    sta f:STG + FI_RAWS + 6, x
    sta f:STG + FI_RAWS + 18, x
    tya
    sta f:STG + FI_RAWS + 2, x
    sta f:STG + FI_RAWS + 8, x
    clc
    adc #16
    sta f:STG + FI_RAWS + 14, x
    sta f:STG + FI_RAWS + 20, x
    lda #FILM_SUN
    ldy z:US_T0
    cpy #MOON_FROM
    bcc :+
    lda #FILM_MOON
:   sta f:STG + FI_RAWS + 4, x
    inc a
    inc a
    sta f:STG + FI_RAWS + 10, x
    clc
    adc #(32 - 2)
    sta f:STG + FI_RAWS + 16, x
    inc a
    inc a
    sta f:STG + FI_RAWS + 22, x
    rts

; The title's letters go out one by one after Start. Clobbers A, X, Y, US_T1.
title:
    .a16
    .i16
    lda #0
    sta f:STG + FI_NRAW
    lda f:US_TITLE
    bne :+
    jmp farewell
:   cmp #1
    beq @all
    inc a
    sta f:US_TITLE
    cmp #(TITLE_LETTERS * 2 + 2)
    bcc :+
    lda #0
    sta f:US_TITLE
    jmp fw_sheet_go                 ; the evening's sprites come where its letters were
:   sec
    sbc #2
    lsr a
    lsr a
    asl a                           ; letters that are out x 2: every four pictures one
    ldy #TITLE_LETTERS
    bra @put
@all:
    .a16
    lda #0
    ldy #TITLE_ALL
@put:                               ; sprites A .. Y - 1, behind what is there
    .a16
    pha
    tya
    jsr six
    sta z:US_T1                     ; the table's end
    pla
    jsr six
    tay
    lda f:STG + FI_NRAW
    jsr six
    tax
@one:
    .a16
    lda a:ag_title_at + 0, y
    sta f:STG + FI_RAWS + 0, x
    lda a:ag_title_at + 2, y
    sta f:STG + FI_RAWS + 2, x
    lda a:ag_title_at + 4, y
    sta f:STG + FI_RAWS + 4, x
    lda f:STG + FI_NRAW
    inc a
    sta f:STG + FI_NRAW
    txa
    clc
    adc #6
    tax
    tya
    clc
    adc #6
    tay
    cpy z:US_T1
    bcc @one
    rts

; The film's last words, a letter after the other: sprites in front of everything. Their sheet goes up well before.
; Clobbers A, X, Y, US_T1, T2.
farewell:
    .a16
    .i16
    lda z:US_PIC
    cmp #GOOD_SHEET
    bcs :+
    rts
:   lda z:FW_SHEND
    cmp #(ES_R_AG_SHEET_SIZE / 2)
    bne :+
    jsr fw_end_go
:   lda z:US_PIC
    sec
    sbc #GOOD_FROM
    bcs :+
    rts
:   .repeat ::GOOD_PACE
    lsr a
    .endrepeat
    inc a
    cmp #GOOD_LETTERS
    bcc :+
    lda #GOOD_LETTERS
:   asl a                           ; two sprites a letter
    sta f:STG + FI_NRAW
    jsr six
    sta z:US_T1
    ldx #0
@one:
    .a16
    lda a:ag_end_at, x
    sta f:STG + FI_RAWS, x
    inx
    inx
    cpx z:US_T1
    bcc @one
    rts
six:                                ; A x 6. Clobbers US_T2.
    .a16
    asl a
    sta z:US_T2
    asl a
    clc
    adc z:US_T2
    rts

; The one button: it begins the film, and at its end the film again. Every tick. Clobbers A.
hands:
    .a16
    .i16
    lda f:US_HOLD
    beq @runs
    lda f:US_WAIT
    inc a
    sta f:US_WAIT
    cmp #TITLE_FOR
    bcs @go
    lda z:ES_INP_PRESS
    bit #JOY_START
    beq @out
@go:
    .a16
    lda #0
    sta f:US_HOLD
    lda #2
    sta f:US_TITLE
.ifdef AG_CONSOLE
    jsr check::arm
.endif
    sep #$20
    .a8
    lda #TadCommand::UNPAUSE
    jsr Tad_QueueCommand
    lda #SFX::start
    jsr sf_sfx_queue_c
    rep #$20
    .a16
@out:
    .a16
    rts
@runs:
    .a16
    lda z:US_SHOWN
    cmp #(FILM_N - 1)
    bcc @out
    lda z:ES_FADE_CTL               ; dark? Then somebody has pressed Start, and it begins again. (Not "still going out":
    and #$00FF                      ;   the fade is idle again on the very frame it gets dark, and the screen stayed black)
    beq @dark
    lda z:ES_FADE_CTL + 1           ; going out already?
    and #$00FF
    cmp #2
    beq @out
    lda z:ES_INP_PRESS
    bit #JOY_START
    beq @out
    sep #$20
    .a8
    jsr fade_start_out
    rep #$20
    .a16
    rts
@dark:
    .a16
    jmp FROM_THE_TOP

; The song's layers, once the driver takes the command. Clobbers A, X, Y.
song:
    .a16
    .i16
    lda f:US_MASK
    cmp #$0100
    bcc @told
    and #$00FF
    tax
    sep #$20
    .a8
    lda #TadCommand::SET_MUSIC_CHANNELS
    jsr Tad_QueueCommand            ; C = 0: not now
    rep #$20
    .a16
    bcc @told
    lda f:US_MASK
    and #$00FF
    sta f:US_MASK
@told:
    .a16
    rts

; What changes on stage up to picture US_PIC, and how far the cars are. Clobbers A, X, Y.
events:
    .a16
    .i16
@picture:
    .a16
    lda z:US_PIC
    cmp z:US_STAGED
    bcs :+
    rts
:   inc z:US_STAGED
    ldx #0                          ; a picture farther, every lane
@lane:
    .a16
    lda a:paces, x
    ldy #0
    ora #0
    bpl :+
    dey
:   clc
    adc f:US_LANE, x
    sta f:US_LANE, x
    tya
    adc f:US_LANE + 2, x
    sta f:US_LANE + 2, x
    lda f:US_LANE + 1, x            ; whole px
    phx
    pha
    txa
    asl a
    adc a:paces + 2, x              ; along x or along y
    tax
    pla
    sta f:STG + FI_LIST + 4, x
    plx
    inx
    inx
    inx
    inx
    cpx #(FILM_LANES * 4)
    bcc @lane
@event:
    .a16
    lda [US_AT]
    and #$00FF
    bne :+
    inc z:US_AT
    bra @picture
:   cmp #CE_NEXT
    bne :+
    inc z:US_AT + 2                 ; the next bank, from its beginning
    lda #ES_R_FILM_CAST_0_ADDR
    sta z:US_AT
    bra @event
:   bit #CE_LIST
    beq :+
    jmp @list
:
    bit #CE_GONE
    bne @gone
    dec a                           ; ---- a record for slot A
    jsr @place
    ldy #1
@w:
    .a16
    lda [US_AT], y
    sta f:OB0, x
    inx
    inx
    iny
    iny
    cpy #(FR_BYTES + 1)
    bcc @w
    lda #(FR_BYTES + 1)
@past:
    .a16
    clc
    adc z:US_AT
    sta z:US_AT
    bra @event
@gone:
    .a16
    and #(CE_GONE - 1)
    jsr @place
    lda #0
    sta f:OB0 + FR_SIZE, x
    lda #1
    bra @past
@light:
    .a16
    cmp #CE_SONG
    bcs @heard
    pha
    lda #0
    sta f:STG + FI_OWN
    pla
    and #1
    sta f:STG + FI_GLOW
    beq @dark
    ldx #0
    ldy #1
:   lda [US_AT], y
    sta f:STG + FI_GLOW + 2, x
    inx
    inx
    iny
    iny
    cpy #25
    bcc :-
    lda #25
    bra @past
@dark:
    .a16
    lda #1
    bra @past
@heard:
    .a16
    cmp #CE_PIECE
    beq @piece
    cmp #CE_OWN
    beq @own
    cmp #CE_SONG
    bne @sound                      ; (Z from the comparison: the song's layers)
    ldy #1
    lda [US_AT], y
    and #$00FF
    ora #$0100
    sta f:US_MASK
    lda #2
    jmp @past
@sound:
    .a16
    ldy #1
    lda [US_AT], y
    sep #$20
    .a8
    jsr sf_sfx_queue_c
    rep #$20
    .a16
    lda #2
    jmp @past
@own:                               ; cells -> a word a row, a bit a column
    .a16
    lda #0
    ldx #24
:   sta f:STG + FI_OWN, x
    dex
    dex
    bne :-
    inc a
    sta f:STG + FI_OWN
    ldy #1
    lda [US_AT], y
    and #$00FF
    sta z:US_T1                     ; so many
@cell:
    .a16
    iny
    lda [US_AT], y
    and #$00FF
    pha
    lsr a
    lsr a
    lsr a
    and #$001E
    tax                             ; its row x 2
    pla
    and #$000F
    phy
    tay
    lda #1
    dey
    bmi :++
:   asl a
    dey
    bpl :-
:   ply
    ora f:STG + FI_OWN + 2, x
    sta f:STG + FI_OWN + 2, x
    dec z:US_T1
    bne @cell
    iny
    tya
    jmp @past
@piece:                             ; it is copied when the chip stands still (pieces)
    .a16
    lda f:US_PIECES
    cmp #(PIECES * 4)
    bcs :+
    tax
    adc #4
    sta f:US_PIECES
    lda z:US_AT
    sta f:US_PIECE, x
    lda z:US_AT + 2
    sta f:US_PIECE + 2, x
:   ldy #3
    lda [US_AT], y
    and #$00FF
    clc
    adc #4
    jmp @past
@list:
    .a16
    bit #CE_GONE
    beq :+
    jmp @light
:    and #(CE_LIST - 1)
    asl a
    asl a
    asl a
    tax
    ldy #1
    lda [US_AT], y
    sta f:STG + FI_LIST + 0, x
    ldy #3
    lda [US_AT], y
    and #$00FF
    sta f:STG + FI_LIST + 2, x
    lda #4
    jmp @past
@place:                             ; slot A -> X = its record's place
    .a16
    asl a
    asl a
    sta z:US_T1
    asl a
    asl a
    adc z:US_T1
    tax
    rts
.assert FR_BYTES = 20, error, "film: a record is not 20 bytes"
paces:
.repeat ::FILM_LANES, LI
    .word .loword(.ident(.sprintf("FILM_LANE%d", LI))), .ident(.sprintf("FILM_AXIS%d", LI))
.endrepeat

; ---- the valley: rock and ground are recorded pictures on BG1 (tools/alpenglow/tape.py) ----------------
; The tick that states one brings its bytes, ROM -> WRAM; the next one, which starts the GSU, sends them into
; the cart and queues what the band will copy when it is done: the map, the new tiles, and beside the last
; ones what the floor needs back.
tape:
    .a16
    .i16
    lda #0
    sta f:STG + FI_VID
    stz z:FS_VID
    lda z:US_PIC
    sec
    sbc #TAPE_FROM
    bcc @no
    cmp #TAPE_N
    bcs @behind
    pha
    lsr a
    lda #0
    bcc :+
    lda #V_HALF
:   inc a
    sta f:STG + FI_VID              ; its first tile's number, + 1
    lda #(128 - 48 - 1)             ; its half of the map: line 48 is its first
    bcs :+
    lda #.loword(-48 - 1)
:   sta z:FS_VOFS
    lda #1
    sta z:FS_VID
    sta f:US_TAPING
    lda z:US_T0                     ; the sky's table goes with the step
    sec
    sbc #TAPE_STEP
    xba                             ; x 192
    lsr a
    lsr a
    sta z:FS_SKY
    asl a
    clc
    adc z:FS_SKY
    adc #(ES_R_AG_HAZE_ADDR + TAPE_SKY)
    sta z:FS_SKY
    pla
    rts
@behind:
    .a16
    lda f:US_TAPING                 ; the first live one: the canvas is wanted whole again
    cmp #1
    bne @no
    lda #(1 << 15)
    sta f:STG + FI_VID
    lda #2
    sta f:US_TAPING
@no:
    .a16
    rts

; The recorded picture's bytes, first thing of all: they want the lines of the upper bar, and a full stage's
; events may last longer than those. Clobbers A, X, Y.
tape_fetch:
    .a16
    .i16
    lda z:US_PIC
    sec
    sbc #TAPE_FROM
    bcc @no
    cmp #TAPE_N
    bcs @no
    asl a
    asl a
    asl a
    tax
    lda f:ag_tape + TR_BANK, x
    clc
    adc #ES_R_TAPE_00_BANK
    tay
    lda f:ag_tape + TR_BYTES, x
    pha
    lda f:ag_tape + TR_AT, x
    tax
    pla
    jmp fs_fetch
@no:
    .a16
    rts

tape_send:
    .a16
    .i16
    lda f:US_TAPING
    bne :+
    rts
:   cmp #3                          ; the second live one: the picture is as high as ever
    bcc :+
    lda #0
    sta f:US_TAPING
    lda #FS_BOTV
    jmp fs_band_at
:   lda z:FS_VLINE
    cmp #V_LINE
    beq :+
    lda #V_LINE
    jsr fs_band_at
:   ldy #0                          ; Y = the queue's end
    lda f:US_TAPING
    cmp #2
    bne @one
    inc a
    sta f:US_TAPING
    ldx #(ES_R_AG_PALS_T0_ADDR + BACK_PAL)      ; ---- the floor's own colours, the rest of its tiles
    stx z:FS_XPS
    lda #(ES_R_AG_PALS_T0_BANK + BACK_PAL_BANK)
    sta z:FS_XPS + 2
    lda #TAPE_N
    pha
    jmp @loads
@one:                               ; ---- a recorded one
    .a16
    lda z:US_PIC
    sec
    sbc #TAPE_FROM
    lsr a
    ldx #ES_G_FS_CANVAS             ; its colours are its first bytes: the odd ones' stand behind the tiles
    bcc :+
    ldx #(FS_VON + V_ODD)
:   stx z:FS_XPS
    lda #ES_G_FS_CANVAS_BANK
    sta z:FS_XPS + 2
    lda z:US_PIC
    sec
    sbc #TAPE_FROM
    pha
    and #$FFFE                      ; every second one has its own colours for the ranges: 64 bytes
    .repeat 5
    asl a
    .endrepeat
    clc
    adc #ES_R_AG_FIRE_ADDR
    sta z:FS_XPI
    lda #ES_R_AG_FIRE_BANK
    sta z:FS_XPI + 2
    lda 1, s
    asl a
    asl a
    asl a
    tax
    phx
    lda f:ag_tape + TR_BYTES, x
    ldx #ES_FS_VWRAM
    jsr fs_bytes
    plx
    lda f:ag_tape + TR_TILES, x
    sta z:US_T1
    ; ---- the map
    lda 1, s
    and #1
    sta z:US_T0
    lda #FS_VMAP
    sta f:FS_XQ + 0
    lda #ES_G_FS_CANVAS_BANK
    sta f:FS_XQ + 2
    sta f:FS_XQ + 10
    sta f:FS_XQ + 18
    lda #FS_VMAP_B
    sta f:FS_XQ + 4
    lda z:US_T0
    xba
    asl a                           ; x 512
    clc
    adc #(ES_V_M7 + V_MAP)
    sta f:FS_XQ + 6
    ; ---- its tiles
    lda z:US_T0
    beq :+
    lda #(V_HALF * 16)
:   clc
    adc #ES_V_M7
    sta f:FS_XQ + 14
    adc #(V_FIRST * 16)
    sta f:FS_XQ + 22
    ldy #8
    lda z:US_T1
    beq @tiled
    cmp #(V_FIRST + 1)
    bcc :+
    lda #V_FIRST
:   .repeat 5
    asl a
    .endrepeat
    sta f:FS_XQ + 12
    lda #FS_VTILES
    sta f:FS_XQ + 8
    ldy #16
    lda z:US_T1
    sec
    sbc #V_FIRST
    bcc @tiled
    beq @tiled
    .repeat 5
    asl a
    .endrepeat
    sta f:FS_XQ + 20
    lda #FS_VON
    sta f:FS_XQ + 16
    ldy #24
@tiled:
    .a16
    lda z:FS_TAPED - 1              ; the first: the ready tiles too
    cmp #(1 << 8)
    bcs @loads
    tyx
    lda #ES_R_AG_SOLID_ADDR
    sta f:FS_XQ + 0, x
    lda #ES_R_AG_SOLID_BANK
    sta f:FS_XQ + 2, x
    lda #ES_R_AG_SOLID_SIZE
    sta f:FS_XQ + 4, x
    lda #(ES_V_M7 + V_READY)
    sta f:FS_XQ + 6, x
    tya
    clc
    adc #8
    tay
@loads:                             ; ---- what comes back of the floor beside this one (its number is on the stack)
    .a16
    lda f:US_LOAD
    tax
    lda f:ag_tape + TL_WHEN, x
    dec a
    cmp 1, s
    bcs @queued                     ; (later: C = when - 1 >= number)
    cpy #48
    bcs @queued
    phy
    lda f:ag_tape + TL_FROM, x
    pha
    lda f:ag_tape + TL_BYTES, x
    pha
    lda f:ag_tape + TL_TO, x
    tyx
    sta f:FS_XQ + 6, x
    pla
    sta f:FS_XQ + 4, x
    pla
    sta f:FS_XQ + 0, x
    lda #ES_R_AG_FLOOR2_BANK
    sta f:FS_XQ + 2, x
    pla
    clc
    adc #8
    tay
    lda f:US_LOAD
    clc
    adc #8
    sta f:US_LOAD
    bra @loads
@queued:
    .a16
    pla
    sty z:FS_XN
    lda #1
    sta z:FS_XPAL
    rts

; Pieces of meshes and lists go to the chip's pool; the chip stands still. Clobbers A, X, Y, US_T0-T2.
pieces:
    .a16
    .i16
    lda f:US_PIECES
    beq @none
    lda z:US_AT                     ; (the one long pointer there is)
    pha
    lda z:US_AT + 2
    pha
@piece:
    .a16
    lda f:US_PIECES
    sec
    sbc #4
    sta f:US_PIECES
    tax
    lda f:US_PIECE, x
    sta z:US_AT
    lda f:US_PIECE + 2, x
    sta z:US_AT + 2
    ldy #1
    lda [US_AT], y
    tax
    ldy #3
    lda [US_AT], y
    and #$00FF
    clc
    adc #4
    sta z:US_T0                     ; its end
    iny
@w:
    .a16
    lda [US_AT], y
    sta f:FS_CART, x
    inx
    inx
    iny
    iny
    cpy z:US_T0
    bcc @w
    lda f:US_PIECES
    bne @piece
    pla
    sta z:US_AT + 2
    pla
    sta z:US_AT
@none:
    .a16
    rts

; Before the first picture: the stage empty but for the plane. Clobbers A, X.
set:
    .a16
    .i16
    ldx #0
    lda #0
:   sta f:US_LANE, x
    inx
    inx
    cpx #24
    bcc :-
    sta f:US_PIECES
    sta f:US_TAPING
    stz z:US_STAGED
    lda #TAPE_LOADS
    sta f:US_LOAD
    lda #ES_R_FILM_CAST_0_ADDR
    sta z:US_AT
    lda #ES_R_FILM_CAST_0_BANK
    sta z:US_AT + 2
    lda #(ES_G_FS_IN + FI_OBJ)      ; all that is on stage is this picture's own list
    sta f:STG + FI_STAT
    lda #FILM_SLOTS
    sta f:STG + FI_NSTAT
    lda #FILM_REACH                 ; (nothing sinks or grows: what is not to be seen is not on stage)
    sta f:STG + FI_FULL
    sta f:STG + FI_REACH
    lda #0
    sta f:STG + FI_GLOW
    sta f:STG + FI_OWN
    sta f:STG + FI_VID
    lda #FSJ_MESH_SHADE
    sta f:OB0 + 0 * FR_BYTES + FR_MESH
    lda #SHADE_FIRST
    sta f:OB0 + 0 * FR_BYTES + FR_FARD
    lda #FSJ_MESH_BIPLANE
    sta f:OB0 + 2 * FR_BYTES + FR_MESH
    lda #1
    sta f:OB0 + 0 * FR_BYTES + FR_RAW
    sta f:OB0 + 1 * FR_BYTES + FR_RAW
    sta f:OB0 + 2 * FR_BYTES + FR_RAW
    lda #TONE_OWN
    sta f:OB0 + 0 * FR_BYTES + FR_FAR
    sta f:OB0 + 1 * FR_BYTES + FR_FAR
    sta f:OB0 + 2 * FR_BYTES + FR_FAR
    rts

.endscope
