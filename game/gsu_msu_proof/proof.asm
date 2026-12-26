; =============================================================================
; proof.asm — the solids' scene: the tones, the 64 KB loads, the live counters
; =============================================================================
; Everything here runs on the MAIN thread. The VBlank carries nothing it did
; not carry in gsu_m7_demo: one staged 4-cell HUD group. The load takes no DMA
; channel (msu1_read_block is a CPU copy).
.assert .loword(ES_GMP_BUF_LONG) = 0, error, "gmp_buf must start a bank: the loader's offset is 16-bit"
.assert ES_GMP_BUF_SIZE = GMP_QCHUNKS * GMP_CHUNK * 4, error, "gmp_buf is four quarters"
.assert GMP_VSTEPS * GMP_VWORDS * 2 = ES_GMP_BUF_SIZE, error, "the check covers the whole block"

; --- gmp_boot: start the music, check the data file's header ------------------
; In/out: A16/I16, DB=0. MAIN's boot block: NMI and IRQ off, screen blanked, so
; the blocking waits (msu1_play, msu1_seek) belong here. The music is the
; MSU-1 track, or, with no chip or no track, the SPC song.
gmp_boot:
    .a16
    .i16
    stz z:US_GMP_ST
    stz z:US_GMP_Q
    stz z:US_GMP_BAD
    stz z:US_GMP_LOADS
    stz z:US_GMP_PROB
    stz z:US_GMP_MSU
    stz z:US_GMP_FILM
    stz z:US_GMP_RUN
    stz z:US_GMP_TICK
    stz z:US_GMP_LOST
    stz z:US_GMP_LATE
    stz z:US_GMP_SLOT
    stz z:US_GMP_NEG
    lda #0
    sta f:US_GMP_BLK_LONG
    sta f:US_GMP_BLK_LONG + 2
    lda #GMP_WARMUP
    sta z:US_GMP_LEFT
    lda #0
    ldx #(GMP_R_WORDS * 2 - 2)
:   sta f:US_GMP_REP_LONG, x
    dex
    dex
    bpl :-
    sep #$20
    .a8
    lda a:$4210                 ; RDNMI: b0-3 = the CPU's revision
    and #15
    sta f:US_GMP_REP_LONG + GMP_R_REV
    lda a:$213F                 ; STAT78: b0-3 = PPU2's
    and #15
    sta f:US_GMP_REP_LONG + GMP_R_REV + 1
    rep #$20
    .a16
    lda z:ES_MTAP_ON
    beq :+
    lda #GMP_P_POWER
    jsr gmp_fail
:   lda z:ES_MSU_ON
    bne @chip
    lda #GMP_P_NOCHIP
    jsr gmp_fail
    bra @spc
@chip:
    .a16
    jsr gmp_header              ; the seeks first: then the data port is free
    jsr film_probe              ; a film for this console's region?
    bcs :+
    inc z:US_GMP_FILM
:   .a16
    lda #GMP_TRACK
    ldx #MSU1_CTL_LOOP
    jsr msu1_play
    bcs @no_track
    inc z:US_GMP_MSU
    rts
@no_track:
    .a16
    lda #GMP_P_NOTRACK
    jsr gmp_fail
@spc:
    .a16
    sep #$20
    .a8
    lda #Song::drive_song
    jsr Tad_LoadSong
    rep #$20
    .a16
    rts

; this ROM's fields in the file's header: "SFGM", version, 0, the block's offset
gmp_header:
    .a16
    .i16
    ldx #GMP_HDR
    ldy #0
    jsr msu1_seek
    bcc :+
    lda #GMP_P_SEEK
    jmp gmp_fail
:   ldx #0
@id:
    .a16
    jsr msu1_read               ; (X kept: msu1_read's contract)
    sep #$20
    .a8
    cmp f:gmp_id, x
    rep #$20
    .a16
    bne @wrong
    inx
    cpx #8
    bcc @id
    ldx #0
@ofs:
    .a16
    jsr msu1_read
    sep #$20
    .a8
    sta f:US_GMP_BLK_LONG, x
    rep #$20
    .a16
    inx
    cpx #4
    bcc @ofs
    rts
@wrong:
    .a16
    lda #GMP_P_FILE
; --- gmp_fail: the FIRST problem is the one the screen names ------------------
; In: A = GMP_P_*. In/out: A16/I16. Clobbers A.
gmp_fail:
    .a16
    .i16
    pha
    lda z:US_GMP_PROB
    cmp #(GMP_P_OK + 1)
    pla
    bcs :+
    sta z:US_GMP_PROB
:   rts

gmp_id: .byte "SFGM", GMP_VERSION, 0, 0, 0

; --- gmp_enter: gsu_m7_demo's scene, under this ROM's HUD ----------------------
; In/out: A16/I16, forced blank, NMI masked (scene_mgr's enter contract).
gmp_enter:
    .a16
    .i16
    jsr fly::enter
    lda #fly::TXT_ATTR
    sta z:ES_TXT_TMP
    ldy #.loword(gmp_l_res)
    ldx #(ES_V_TEXT_MAP + GMP_ROW_RES * 32 + GMP_COL)
    jsr fly::puts
    ldy #.loword(gmp_l_a)
    ldx #(ES_V_TEXT_MAP + GMP_ROW_A * 32 + GMP_COL)
    jsr fly::puts
    ldy #.loword(gmp_l_msu)
    lda z:US_GMP_MSU
    bne :+
    ldy #.loword(gmp_l_spc)
:   .a16
    ldx #(ES_V_TEXT_MAP + GMP_ROW_B * 32 + GMP_COL)
    jmp fly::puts

; --- gmp_pad: no button counts; the camera flies itself ------------------------
; A 4 x 64-tick round trip that keeps the solids in view: in, turning left,
; and back the same way; then the same to the right. In/out: A16/I16. Runs
; between input_read and the scene's tick. TICK: ok — a cosmetic flight path
gmp_pad:
    .a16
    .i16
    stz z:ES_INP_PRESS
    stz z:ES_INP_CUR
    lda z:US_GMP_TICK
    lsr a
    lsr a                       ; 4-tick steps...
    and #63                     ; ...64 of them
    tax
    lda f:gmp_flight, x
    and #15
    xba                         ; b8-11: right, left, down, up (JOY_*)
    sta z:ES_INP_CUR
    rts
.assert JOY_RIGHT = 256 && JOY_LEFT = 512 && JOY_DOWN = 1024 && JOY_UP = 2048, error, "gmp_flight's bits are the pad's"
GF_U = 8
GF_D = 4
GF_L = 2
GF_R = 1
gmp_flight:
    .byte GF_U|GF_L, GF_U|GF_L, GF_U|GF_L, GF_U, GF_U, GF_U, GF_U, GF_U
    .res 8, 0
    .byte GF_D, GF_D, GF_D, GF_D, GF_D, GF_D|GF_R, GF_D|GF_R, GF_D|GF_R
    .res 8, 0
    .byte GF_U|GF_R, GF_U|GF_R, GF_U|GF_R, GF_U, GF_U, GF_U, GF_U, GF_U
    .res 8, 0
    .byte GF_D, GF_D, GF_D, GF_D, GF_D, GF_D|GF_L, GF_D|GF_L, GF_D|GF_L
    .res 8, 0
.assert * - gmp_flight = 64, error, "one flight byte per 4 ticks"

; --- gmp_frame: the scene's tick, then this ROM's work -------------------------
gmp_frame:
    .a16
    .i16
    jsr fly::tick
    lda z:US_GMP_ST
    asl a
    tax
    jsr (gmp_states, x)
    jsr gmp_checks
    lda z:US_GMP_ST             ; done loading (or nothing to load)...
    cmp #GMP_ST_IDLE
    bne @hud
    lda z:US_GMP_TICK           ; ...and flown long enough
    cmp #GMP_SHOW
    bcs gmp_leave
@hud:
    .a16
    jmp gmp_hud

; --- gmp_leave: the scene is over: keep its numbers, go to the film -------------
gmp_leave:
    .a16
    .i16
    stz z:US_GMP_RUN            ; the scene change itself is not judged
    lda z:GOBJ_FPS
    sta f:US_GMP_REP_LONG + GMP_R_FPS
    lda z:GOBJ_ERR
    sta f:US_GMP_REP_LONG + GMP_R_ERR
    lda z:US_GMP_FILM
    beq @no_film
    lda #0
    ldx #GMP_FADE_STEP
    jsr msu1_fade               ; the tones fade out with the picture
    sep #$20
    .a8
    SM_SWITCH "FLY", "FILM"
    rep #$20
    .a16
    rts
@no_film:
    .a16
    sep #$20
    .a8
    SM_SWITCH "FLY", "RESULT"
    rep #$20
    .a16
    rts

; the solids' scene is left: the GSU stopped and its interrupt quiet
gmp_fly_exit:
    .a16
    .i16
    jsr fly::exit
    jmp gobj_disarm

gmp_states: .word gmp_warmup, gmp_seek, gmp_wait, gmp_read, gmp_hold, gmp_verify, gmp_idle

; TICK: ok — a settling time in frames before the counters are judged
gmp_warmup:
    .a16
    .i16
    dec z:US_GMP_LEFT
    bne gmp_idle
    inc z:US_GMP_RUN            ; gmp_judge takes the baselines this frame
    ldx #GMP_ST_SEEK
    lda f:US_GMP_BLK_LONG       ; no block (no chip, or not our file):
    ora f:US_GMP_BLK_LONG + 2   ;   nothing to load
    bne :+
    ldx #GMP_ST_IDLE
:   stx z:US_GMP_ST
gmp_idle:
    .a16
    .i16
    rts

; point the file at the next quarter, without waiting for it
gmp_seek:
    .a16
    .i16
    lda z:US_GMP_Q
    asl a
    tax
    lda f:gmp_order, x
    sta z:US_GMP_OFS
    clc
    adc f:US_GMP_BLK_LONG
    tax
    lda f:US_GMP_BLK_LONG + 2
    adc #0
    tay
    jsr msu1_seek_start
    lda #GMP_ST_WAIT
    sta z:US_GMP_ST
    rts

; the quarters, out of file order: a seek that did nothing would be seen
gmp_order: .word GMP_QCHUNKS * GMP_CHUNK * 3, GMP_QCHUNKS * GMP_CHUNK, 0, GMP_QCHUNKS * GMP_CHUNK * 2

; one poll a frame until the chip has the data
gmp_wait:
    .a16
    .i16
    sep #$20
    .a8
    jsr msu1_data_ready
    bne @busy
    rep #$20
    .a16
    lda #GMP_QCHUNKS
    sta z:US_GMP_LEFT
    lda #GMP_ST_READ
    sta z:US_GMP_ST
    rts
@busy:
    .a8
    rep #$20
    .a16
    lda z:ES_MSU_FAIL           ; msu1's bound (MSU1_READY_MAX polls) ran out
    beq :+
    lda #GMP_P_SEEK
    jsr gmp_fail
    lda #GMP_ST_IDLE
    sta z:US_GMP_ST
:   rts

; TICK: ok — one chunk a frame is the loading budget, measured (docs/notes/gsu.md §9)
gmp_read:
    .a16
    .i16
    lda #^ES_GMP_BUF_LONG
    ldx z:US_GMP_OFS
    ldy #GMP_ROWS
    jsr msu1_read_block
    stx z:US_GMP_OFS
    dec z:US_GMP_LEFT
    bne @done
    ldx #GMP_ST_SEEK
    inc z:US_GMP_Q
    lda z:US_GMP_Q
    cmp #4
    bcc :+
    stz z:US_GMP_Q
    lda #GMP_HOLD
    sta z:US_GMP_LEFT
    ldx #GMP_ST_HOLD
:   stx z:US_GMP_ST
@done:
    .a16
    rts

; TICK: ok — the whole block stands untouched for a few frames (a test reads it)
gmp_hold:
    .a16
    .i16
    dec z:US_GMP_LEFT
    bne :+
    stz z:US_GMP_OFS
    lda #GMP_SEED
    sta z:US_GMP_EXP
    lda #GMP_VSTEPS
    sta z:US_GMP_LEFT
    lda #GMP_ST_VERIFY
    sta z:US_GMP_ST
:   rts

; GMP_VWORDS words against the sequence. Each word is then stored back
; inverted, so a load that did not happen cannot pass on the last one's data.
; TICK: ok — the checking budget per frame, as gmp_read's
gmp_verify:
    .a16
    .i16
    ldx z:US_GMP_OFS
    ldy #GMP_VWORDS
@word:
    .a16
    lda f:ES_GMP_BUF_LONG, x
    cmp z:US_GMP_EXP
    beq :+
    inc z:US_GMP_BAD
    bne :+
    dec z:US_GMP_BAD            ; stay at the top, never wrap to "0 bad"
:   eor #$FFFF
    sta f:ES_GMP_BUF_LONG, x
    lda z:US_GMP_EXP
    asl a
    asl a
    clc
    adc z:US_GMP_EXP
    clc
    adc #GMP_STEP
    sta z:US_GMP_EXP
    inx
    inx
    dey
    bne @word
    stx z:US_GMP_OFS
    dec z:US_GMP_LEFT
    bne @out
    lda #GMP_ST_SEEK
    sta z:US_GMP_ST
    inc z:US_GMP_LOADS
    lda z:US_GMP_LOADS
    cmp #GMP_LOADS
    bcc @out
    lda #GMP_ST_IDLE
    sta z:US_GMP_ST
@out:
    .a16
    rts

; --- gmp_checks: everything that turns the line into a PROBLEM -----------------
gmp_checks:
    .a16
    .i16
    lda z:GOBJ_ERR
    beq :+
    lda #GMP_P_GSU
    jsr gmp_fail
:   .a16
    lda z:US_GMP_RUN
    beq @done
    lda z:US_GMP_BAD
    beq :+
    lda #GMP_P_DATA
    jsr gmp_fail
:   .a16
    lda z:US_GMP_LOST
    beq :+
    lda #GMP_P_LOST
    jsr gmp_fail
:   .a16
    lda z:US_GMP_LATE
    beq :+
    lda #GMP_P_LATE
    jsr gmp_fail
:   .a16
    lda z:US_GMP_MSU
    beq :+
    jsr msu1_playing            ; the chip's own status, not a flag of ours
    bne :+
    lda #GMP_P_MUSIC
    jsr gmp_fail
:   .a16
    lda z:US_GMP_TICK           ; one whole fps window after the warm-up
    cmp #(GMP_WARMUP + 120)
    bcc @done
    lda z:GOBJ_FPS              ; pictures in the last second, against the
    inc a                       ;   region's VBlanks (one of slack)
    cmp z:GOBJ_WLEN
    bcs @done
    lda #GMP_P_SLOW
    jmp gmp_fail
@done:
    .a16
    rts

; --- gmp_judge: the frame counters, once a frame is done -----------------------
; LOST = VBlanks that came with no finished game frame: scene_mgr counts every
; VBlank (ES_SM_FRAME), the tick count is ours. Both from the start of judging.
; In/out: A16/I16. The main loop's last call before sm_frame_sync.
; TICK: ok — it counts frames because lost frames are what it measures
gmp_judge:
    .a16
    .i16
    lda z:US_GMP_TICK
    cmp #$FFFF
    beq :+                      ; ~18 minutes: hold, or the tests above re-arm
    inc a
:   sta z:US_GMP_TICK
    dec z:US_GMP_NEG            ; minus the game frames, modulo 65536
    lda f:ES_SM_FRAME_LONG
    clc
    adc z:US_GMP_NEG            ; VBlanks - frames
    ldx z:US_GMP_RUN
    beq @base
    sec
    sbc z:US_GMP_LOST0
    sta z:US_GMP_LOST
    lda z:GOBJ_LATE
    sec
    sbc z:US_GMP_LATE0
    sta z:US_GMP_LATE
    rts
@base:
    .a16
    sta z:US_GMP_LOST0
    lda z:GOBJ_LATE
    sta z:US_GMP_LATE0
    rts

; --- gmp_hud: one group of four cells a frame ----------------------------------
; A VBlank whose picture changed the pose leaves the staged group for the next
; one (main.asm's hook), so a group still staged is left alone: turning changes
; the pose every other frame, and restaging would drop every other group.
; TICK: ok — a UI cadence, nothing keys off it
gmp_hud:
    .a16
    .i16
    lda z:TXT_Q_DIRTY
    and #255
    beq :+
    rts
:   .a16
    lda #fly::TXT_ATTR
    sta z:ES_TXT_TMP
    lda z:US_GMP_SLOT
    inc a
    cmp #GMP_SLOTS
    bcc :+
    lda #0
:   sta z:US_GMP_SLOT
    cmp #(GMP_LINE_CH / 4)
    bcs @num
    ; ---- the result line, group SLOT ----
    asl a
    asl a
    sta z:TXT_Q_VMADD           ; borrowed: the group's first column
    lda z:US_GMP_PROB
    asl a
    tax
    lda f:gmp_lines, x
    clc
    adc z:TXT_Q_VMADD
    sta z:ES_TXT_PTR
    lda z:TXT_Q_VMADD
    clc
    adc #(ES_V_TEXT_MAP + GMP_ROW_RES * 32 + GMP_COL)
    tax
    sep #$20
    .a8
    lda #^gmp_lines
    sta z:ES_TXT_PTR + 2
    rep #$20
    .a16
    jmp gmp_queue4
@num:
    .a16
    sec
    sbc #(GMP_LINE_CH / 4)
    asl a
    tax
    jmp (gmp_nums, x)

gmp_nums: .word gmp_n_fps, gmp_n_lost, gmp_n_late, gmp_n_loads, gmp_n_bad

gmp_n_fps:
    .a16
    .i16
    lda z:GOBJ_FPS
    and #63
    asl a
    tax
    lda a:gop_bcd, x
    ldx #(ES_V_TEXT_MAP + GMP_ROW_A * 32 + GMP_FPS_C)
    jmp text_queue_hex4
gmp_n_lost:
    .a16
    .i16
    lda z:US_GMP_LOST
    ldx #(ES_V_TEXT_MAP + GMP_ROW_A * 32 + GMP_LOST_C)
    jmp text_queue_hex4
gmp_n_late:
    .a16
    .i16
    lda z:US_GMP_LATE
    ldx #(ES_V_TEXT_MAP + GMP_ROW_A * 32 + GMP_LATE_C)
    jmp text_queue_hex4
gmp_n_loads:
    .a16
    .i16
    lda z:US_GMP_LOADS
    ldx #(ES_V_TEXT_MAP + GMP_ROW_B * 32 + GMP_LOADS_C)
    jmp text_queue_hex4
gmp_n_bad:
    .a16
    .i16
    lda z:US_GMP_BAD
    ldx #(ES_V_TEXT_MAP + GMP_ROW_B * 32 + GMP_BAD_C)
    jmp text_queue_hex4

; four characters at [ES_TXT_PTR] -> the VBlank text queue at VRAM word X
; (text_queue_hex4's shape, for text). In/out: A16/I16. Clobbers A, X, Y.
gmp_queue4:
    .a16
    .i16
    stx z:TXT_Q_VMADD
    ldx #0
    ldy #0
@ch:
    .a16
    lda [<ES_TXT_PTR], y
    and #127
    sec
    sbc #' '
    ora z:ES_TXT_TMP
    sta z:TXT_Q_WORDS, x
    inx
    inx
    iny
    cpy #4
    bcc @ch
    sep #$20
    .a8
    lda #4
    sta z:TXT_Q_COUNT
    sta z:TXT_Q_DIRTY
    rep #$20
    .a16
    rts

gmp_l_a:   .byte "FPS 0000 LOST 0000 LATE 0000  ", 0
gmp_l_msu: .byte "LOADS 0000 BAD 0000 MUSIC MSU ", 0
gmp_l_spc: .byte "LOADS 0000 BAD 0000 MUSIC SPC ", 0
gmp_l_res: .byte "TESTING...                    ", 0

; the result lines, GMP_LINE_CH characters each, in GMP_P_* order
gmp_lines:
    .word .loword(gmp_r0)
    .word .loword(gmp_r1)
    .word .loword(gmp_r2)
    .word .loword(gmp_r3)
    .word .loword(gmp_r4)
    .word .loword(gmp_r5)
    .word .loword(gmp_r6)
    .word .loword(gmp_r7)
    .word .loword(gmp_r8)
    .word .loword(gmp_r9)
    .word .loword(gmp_r10)
    .word .loword(gmp_r11)
    .word .loword(gmp_r12)
    .word .loword(gmp_r13)
    .word .loword(gmp_r14)
    .word .loword(gmp_r15)
    .word .loword(gmp_r16)
    .word .loword(gmp_r17)
gmp_r0: .byte "TESTING...                  "
gmp_r1: .byte "PLAYED OK                   "
gmp_r2: .byte "PROBLEM: NO MSU-1 CHIP      "
gmp_r3: .byte "PROBLEM: NO TRACK 1         "
gmp_r4: .byte "PROBLEM: WRONG DATA FILE    "
gmp_r5: .byte "PROBLEM: DATA SEEK TIMEOUT  "
gmp_r6: .byte "PROBLEM: BAD DATA           "
gmp_r7: .byte "PROBLEM: LOST FRAMES        "
gmp_r8: .byte "PROBLEM: LATE PICTURE COPY  "
gmp_r9: .byte "PROBLEM: MUSIC STOPPED      "
gmp_r10: .byte "PROBLEM: SUPERFX TIMEOUT    "
gmp_r11: .byte "PROBLEM: MULTITAP, GSU OFF  "
gmp_r12: .byte "PROBLEM: SLOW PICTURES      "
gmp_r13: .byte "PROBLEM: NO TRACK 2 (FILM)  "
gmp_r14: .byte "PROBLEM: FILM STALLED       "
gmp_r15: .byte "PROBLEM: FILM DATA          "
gmp_r16: .byte "PROBLEM: FILM LATE          "
gmp_r17: .byte "PROBLEM: FILM MUSIC STOPPED "
.assert gmp_r1 - gmp_r0 = GMP_LINE_CH, error, "a result line is GMP_LINE_CH characters"
.assert gmp_r17 - gmp_r0 = GMP_P_FMUSIC * GMP_LINE_CH, error, "one result line per GMP_P_*"
