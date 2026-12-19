; =============================================================================
; msu1.asm — the MSU-1 cartridge chip: detection, audio, the data seek
; =============================================================================
; docs/104 is the spec of record. The port map, from the public MSU-1
; specification and re-derived against Mesen2's Msu1.cpp (docs/104 §2):
;
;   W $2000-$2003  data seek pointer, little-endian; the $2003 write COMMITS
;                  it, and the chip raises DATA BUSY until the data is ready
;   R $2000        status: b7 data busy, b6 audio busy, b5 repeat, b4 playing,
;                  b3 track missing, b2-0 revision
;   R $2001        the data port: the next byte, pointer auto-increments
;   R $2002-$2007  "S-MSU1"
;   W $2004-$2005  audio track, little-endian; the $2005 write LOADS it, and
;                  the chip raises AUDIO BUSY until it is ready
;   W $2006        volume 0..255
;   W $2007        control: b0 play, b1 repeat. Ignored while audio busy
;
; THE BUSY CONTRACT, and why it is the load-bearing part of this file: after
; the $2003 write no $2001 read may happen until b7 clears, and after the
; $2005 write no $2007 write (and no b3 check) until b6 clears. Mesen2 never
; raises either bit, so code that skips the waits PASSES IN THE EMULATOR and
; fails on a cart. Every status read below goes through MSU1_STATUS, which
; counts the poll in ES_MSU_POLLS; the MSU1_BUSY_SIM build variant reports
; busy for the first MSU1_BUSY_SIM polls, and tests/test_msu1_demo.py proves
; on that variant that every wait waits.
;
; Every routine is safe without the chip: ES_MSU_ON = 0 makes it a no-op that
; reports "unavailable", so a game composes this unconditionally and falls back
; to its SPC music on the answer.

MSU1_ST_DATA_BUSY  = $80
MSU1_ST_AUDIO_BUSY = $40
MSU1_ST_REPEAT     = $20
MSU1_ST_PLAYING    = $10
MSU1_ST_MISSING    = $08

MSU1_CTL_STOP      = 0
MSU1_CTL_ONCE      = 1              ; b0 play
MSU1_CTL_LOOP      = 3              ; b0 play + b1 repeat

MSU1_VOL_FULL      = 255

; The bounded busy wait: MSU1_WAIT_OUTER x 65536 polls. One poll is ~19 CPU
; cycles (inc dp, lda abs, bit dp, beq, dex, bne), so the bound is ~3 s —
; far past a cart's documented track-open time, short enough that a dead chip
; cannot hang the boot.
MSU1_WAIT_OUTER    = 8

; The bound on the NON-blocking poll (msu1_data_ready, once per VBlank): this
; many polls of one seek still answering busy records MSU1_FAIL_SEEK in
; ES_MSU_FAIL — 120 VBlanks = 2 s NTSC, against an SD seek of a few ms. The
; poll keeps answering busy (the caller holds its last frame, which is safe);
; what the bound adds is a REPORT, so a console run that freezes says why.
; ES_MSU_POLLS counts in its low byte, so the bound must stay below 256. The
; BUSY_SIM twin lowers it (-D MSU1_READY_MAX) to prove the report fires.
.ifndef MSU1_READY_MAX
MSU1_READY_MAX     = 120
.endif
.assert MSU1_READY_MAX > 1 && MSU1_READY_MAX < 256, error, "MSU1_READY_MAX: 2..255 (poll 1 may share the flip VBlank)"

; ES_MSU_FAIL codes (sticky; 0 = none). A game shows them on its status line.
MSU1_FAIL_NONE     = 0
MSU1_FAIL_SEEK     = 1              ; a VBlank seek stayed busy MSU1_READY_MAX polls

; --- MSU1_STATUS: A8 = the status byte, one poll counted -----------------------
; WIDTH-RISK: entry A8 (asserted at every expansion), exit A8. Clobbers N, Z,
; and C only in the BUSY_SIM variant. ES_MSU_POLLS is bumped as a WORD with a
; DP `inc` in A8 — an 8-bit inc of the low byte; the count is reset per wait
; and a wait is bounded far below 256 polls in the sim, so the high byte is
; never carried into (and the real build never reads the count).
.macro MSU1_STATUS
    SF_ASSERT_A 8, "MSU1_STATUS"
    inc z:ES_MSU_POLLS
    lda a:$2000
.ifdef MSU1_BUSY_SIM
    ; TEST VARIANT ONLY (make msu1-busysim): report BOTH busy bits for the
    ; first MSU1_BUSY_SIM polls of every wait, the shape a cart produces.
    pha
    lda z:ES_MSU_POLLS
    cmp #(MSU1_BUSY_SIM + 1)
    pla
    bcs :+
    ora #(MSU1_ST_DATA_BUSY | MSU1_ST_AUDIO_BUSY)
:
.endif
.endmacro

; --- msu1_init: zero the state, detect the chip, park it ---------------------
; CONTRACT msu1_init
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      ES_MSU_ON = 1 if "S-MSU1" answered at $2002-$2007, else 0;
;             with the chip: playback stopped ($2007 = 0) and the volume
;             written full (ES_MSU_VOL = ES_MSU_VTGT = 255, no fade)
;   clobbers: A, X, N, Z, C
;   assumes:  once, from MAIN's boot block. Without the chip the six ports
;             read open bus, which for `lda a:$200n` is the operand's high
;             byte $20 — never the ID
;   tail:     rts
msu1_init:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "msu1_init"
    stz z:ES_MSU_ON
    stz z:ES_MSU_VRATE
    stz z:ES_MSU_POLLS
    stz z:ES_MSU_APOLLS
    stz z:ES_MSU_SPOLLS
    stz z:ES_MSU_FAIL                ; no failure reported yet
    lda #$FFFF
    sta z:ES_MSU_TRK
    lda #MSU1_VOL_FULL
    sta z:ES_MSU_VOL
    sta z:ES_MSU_VTGT
    sep #$20
    .a8
    ldx #0
@id:
    .a8
    lda a:$2002, x
    cmp f:msu1_id, x
    bne @absent
    inx
    cpx #6
    bcc @id
    inc z:ES_MSU_ON                 ; low byte 0 -> 1 (the word was zeroed)
    stz a:$2007                     ; stop: a fresh chip may hold a stale track
    lda #MSU1_VOL_FULL
    sta a:$2006
@absent:
    .a8
    rep #$20
    .a16
    rts

msu1_id:
    .byte "S-MSU1"

; --- msu1_wait: block until the status bits in A8's mask are clear -----------
; CONTRACT msu1_wait
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   in:       A = the busy mask (MSU1_ST_DATA_BUSY and/or MSU1_ST_AUDIO_BUSY)
;   out:      C = 0 and A = the status byte once every masked bit is clear;
;             C = 1 if the bound ran out. ES_MSU_POLLS = the polls it took
;   clobbers: A, X, Y, N, Z, C
;   tail:     rts
msu1_wait:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "msu1_wait"
    sta z:ES_MSU_POLLS + 1          ; park the mask in the count's HIGH byte...
    stz z:ES_MSU_POLLS              ; ...and start the count at 0
    ; One DISCARDED status read before the loop. Hardware insurance (audit-1
    ; FXPak note): if a cart raises the busy bit a few cycles AFTER the
    ; $2003/$2005 write that starts the work, the first poll could read
    ; not-busy and, for a track, a stale missing bit. A8, so it can only
    ; touch $2000 (an A16 read would also read $2001 and step the data
    ; pointer). Not MSU1_STATUS: it is not a poll, so it is not counted.
    lda a:$2000
    ldy #MSU1_WAIT_OUTER
@outer:
    .a8
    ldx #0
@poll:
    .a8
    MSU1_STATUS
    bit z:ES_MSU_POLLS + 1          ; Z = no masked bit set
    beq @ready
    dex
    bne @poll
    dey
    bne @outer
    stz z:ES_MSU_POLLS + 1
    sec                             ; timed out: the chip never came ready
    rts
@ready:
    .a8
    stz z:ES_MSU_POLLS + 1          ; the count is the low byte alone
    clc
    rts

; --- msu1_play: select a track, wait for it, start it -------------------------
; CONTRACT msu1_play
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = the track number, X = MSU1_CTL_ONCE or MSU1_CTL_LOOP
;   out:      C = 0: the track is playing. C = 1: it is not — no chip, the
;             track file is missing (status b3), or the chip timed out; A =
;             the status byte (0 with no chip). ES_MSU_TRK = the track
;   clobbers: A, X, Y, N, Z, C
;   assumes:  main thread
;   tail:     rts
msu1_play:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "msu1_play"
    sta z:ES_MSU_TRK
    lda z:ES_MSU_ON
    bne :+
    sec                             ; no chip: A = 0, C = 1
    rts
:   phx                             ; the control byte, kept across the wait
    sep #$20
    .a8
    stz a:$2007                     ; stop whatever plays (a selected track
                                    ;   must not start before its $2007)
    lda z:ES_MSU_TRK
    sta a:$2004
    lda z:ES_MSU_TRK + 1
    sta a:$2005                     ; LOADS the track: AUDIO BUSY until ready
    lda #MSU1_ST_AUDIO_BUSY
    jsr msu1_wait
    pha
    lda z:ES_MSU_POLLS
    sta z:ES_MSU_APOLLS             ; the audio wait's own count (low byte;
    stz z:ES_MSU_APOLLS + 1         ;   msu1_wait bounds it far below 256 in
    pla                             ;   the sim — docs/104 §4)
    bcs @fail
    bit #MSU1_ST_MISSING            ; checked only once the load is done
    bne @fail
    rep #$20
    .a16
    pla                             ; the control byte
    sep #$20
    .a8
    sta a:$2007                     ; play (b0), repeat (b1)
    rep #$20
    .a16
    clc
    rts
@fail:
    .a8
    rep #$20
    .a16
    and #255
    plx                             ; drop the control byte, A kept
    sec
    rts

; --- msu1_stop ------------------------------------------------------------------
; CONTRACT msu1_stop
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      playback stopped (no-op without the chip)
;   clobbers: A, N, Z
;   tail:     rts
msu1_stop:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "msu1_stop"
    lda z:ES_MSU_ON
    beq :+
    sep #$20
    .a8
    stz a:$2007
    rep #$20
    .a16
:   rts

; --- msu1_playing: the status byte, Z clear while a track plays -----------------
; CONTRACT msu1_playing
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      A = the status byte AND MSU1_ST_PLAYING (non-zero = playing; 0
;             without the chip or once a play-once track ran out); Z set
;             when nothing plays
;   clobbers: A, N, Z
;   tail:     rts
msu1_playing:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "msu1_playing"
    lda z:ES_MSU_ON
    beq :+
    sep #$20
    .a8
    lda a:$2000                     ; a plain query: not a busy poll
    rep #$20
    .a16
    and #MSU1_ST_PLAYING
:   rts

; --- msu1_volume: set the volume now, cancelling any fade ----------------------
; CONTRACT msu1_volume
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = the volume 0..255
;   out:      $2006 written; ES_MSU_VOL = ES_MSU_VTGT = A; no fade
;   clobbers: A, N, Z
;   tail:     rts
msu1_volume:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "msu1_volume"
    and #255
    sta z:ES_MSU_VOL
    sta z:ES_MSU_VTGT
    stz z:ES_MSU_VRATE
    lda z:ES_MSU_ON
    beq :+
    sep #$20
    .a8
    lda z:ES_MSU_VOL
    sta a:$2006
    rep #$20
    .a16
:   rts

; --- msu1_fade: ramp the volume to a target, one step per msu1_tick ------------
; CONTRACT msu1_fade
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = the target 0..255, X = the step per frame (1..255)
;   out:      the fade armed; msu1_tick moves it
;   clobbers: A, N, Z
;   tail:     rts
msu1_fade:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "msu1_fade"
    and #255
    sta z:ES_MSU_VTGT
    stx z:ES_MSU_VRATE
    rts

; --- msu1_tick: advance a fade by one step (once per frame, main thread) -------
; CONTRACT msu1_tick
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      ES_MSU_VOL one step nearer ES_MSU_VTGT (clamped), written to
;             $2006 when it moved; the fade disarms itself on arrival
;   clobbers: A, N, Z, C
;   assumes:  one call per frame. A fade's length is FRAMES, not seconds: on
;             a 50 Hz console it runs 20% longer (docs/104 §10, disclosed)
;   tail:     rts
msu1_tick:                          ; TICK: ok -- a cosmetic volume ramp, one step a frame by design; 20% longer at 50 Hz is disclosed (docs/104 sec. 10) and nothing keys off its length
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "msu1_tick"
    lda z:ES_MSU_VRATE
    beq @done
    lda z:ES_MSU_VOL
    cmp z:ES_MSU_VTGT
    beq @arrive
    bcs @down
    adc z:ES_MSU_VRATE              ; C = 0 here (VOL < VTGT)
    cmp z:ES_MSU_VTGT
    bcc @store
    bra @arrive
@down:
    .a16
    sbc z:ES_MSU_VRATE              ; C = 1 here (VOL > VTGT)
    bmi @arrive                     ; went below 0
    cmp z:ES_MSU_VTGT
    bcs @store
@arrive:
    .a16
    stz z:ES_MSU_VRATE
    lda z:ES_MSU_VTGT
@store:
    .a16
    sta z:ES_MSU_VOL
    lda z:ES_MSU_ON
    beq @done
    sep #$20
    .a8
    lda z:ES_MSU_VOL
    sta a:$2006
    rep #$20
    .a16
@done:
    .a16
    rts

; --- msu1_seek_start: point the data port at a byte offset (non-blocking) -------
; CONTRACT msu1_seek_start
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       X = offset bits 0-15, Y = offset bits 16-31
;   out:      the pointer committed; DATA BUSY is now the chip's to clear.
;             ES_MSU_POLLS = 0 (a fresh wait). No $2001 read is legal until
;             msu1_data_ready says so
;   clobbers: A, N, Z
;   assumes:  the chip is present (callers test ES_MSU_ON); no other seek or
;             data read in flight — the seek latch is one shared resource
;   tail:     rts
msu1_seek_start:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "msu1_seek_start"
    stz z:ES_MSU_POLLS
    stx a:$2000                     ; A16 store: $2000 then $2001 (bits 0-15)
    sty a:$2002                     ; $2002, then the COMMITTING $2003
    ; The same discarded status read as msu1_wait's, for the NON-blocking
    ; path: a VBlank streamer may call msu1_data_ready in the very VBlank it
    ; seeks in. A8 — an A16 read here would read $2001 too.
    sep #$20
    .a8
    lda a:$2000
    rep #$20
    .a16
    rts

; --- msu1_data_ready: one non-blocking poll of DATA BUSY ----------------------
; CONTRACT msu1_data_ready
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      Z set = ready (data busy clear); Z clear = still busy. One poll
;             counted in ES_MSU_POLLS. MSU1_READY_MAX busy polls of one seek
;             set ES_MSU_FAIL = MSU1_FAIL_SEEK (sticky): the answer stays
;             busy, the failure is REPORTED
;   clobbers: A, N, Z, C
;   assumes:  a VBlank streamer calls it once per VBlank after a seek and
;             skips its transfer while it answers busy
;   tail:     rts
msu1_data_ready:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "msu1_data_ready"
    MSU1_STATUS
    and #MSU1_ST_DATA_BUSY
    beq @ready
    lda z:ES_MSU_POLLS              ; this seek's polls so far (low byte)
    cmp #MSU1_READY_MAX
    bcc @busy
    lda #MSU1_FAIL_SEEK
    sta z:ES_MSU_FAIL               ; low byte; the high byte is init-zero
@busy:
    .a8
    lda #MSU1_ST_DATA_BUSY          ; Z clear: still busy
@ready:
    .a8
    rts

; --- msu1_seek: point the data port and wait until it is readable -------------
; CONTRACT msu1_seek
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       X = offset bits 0-15, Y = offset bits 16-31
;   out:      C = 0: the data port reads from the offset. C = 1: no chip, or
;             the chip timed out. ES_MSU_SPOLLS = the polls the wait took
;             (kept apart from ES_MSU_POLLS, which a VBlank re-seek reuses)
;   clobbers: A, X, Y, N, Z, C
;   assumes:  main thread, no VBlank streamer running
;   tail:     rts
msu1_seek:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "msu1_seek"
    lda z:ES_MSU_ON
    bne :+
    sec
    rts
:   jsr msu1_seek_start
    sep #$20
    .a8
    lda #MSU1_ST_DATA_BUSY
    jsr msu1_wait
    php                             ; C = the verdict
    lda z:ES_MSU_POLLS
    sta z:ES_MSU_SPOLLS             ; this blocking seek's own count (low
    stz z:ES_MSU_SPOLLS + 1         ;   byte: msu1_wait bounds the sim's)
    plp
    rep #$20
    .a16
    rts

; --- msu1_read: the next data byte ----------------------------------------------
; CONTRACT msu1_read
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      A = the next byte of the data file (high byte 0)
;   clobbers: A, N, Z
;   assumes:  a completed msu1_seek; the chip present
;   tail:     rts
msu1_read:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "msu1_read"
    lda a:$2001                     ; A16: $2001 then $2002 (an ID byte; the
    and #255                        ;   pointer steps only on $2001)
    rts
