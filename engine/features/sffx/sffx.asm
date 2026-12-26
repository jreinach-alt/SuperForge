; =============================================================================
; sffx.asm - the SuperForge FX chip: find it, start it, ask it, feed it
; =============================================================================
; docs/notes/sffx.md is the guide. sffx_first has run on a console.
;
; ONE JOB AT A TIME, AND NOBODY WAITS. sffx_start hands the chip a display list
; and returns; sffx_poll says whether it has finished. A caller bounds the wait
; in display frames and calls sffx_abort when the bound is reached (sffx_view
; does both), so a chip that never answers ends in a message, not in a hang.
;
; CART RAM IS WRITTEN ONLY WHILE THE CHIP IS IDLE. A console write just behind a
; chip slot has no proven margin on the cartridge's pins (the chip's ARCHITECTURE,
; section 6.4). So a list is built in WRAM, and sffx_start copies it across and
; then starts the job; sffx_store does the same for a save. Both refuse while a
; job runs, and nothing else in the engine writes there: no_literals.py turns a
; store to an ES_X_ symbol outside this file into a build error.
;
; AND NOT AT ONCE AFTER A JOB WAS CUT SHORT. One byte of the chip's may still be on
; its way after ABORT, after RESET, and after a job that ended with any error: the
; 65816 stays off cart RAM for ABORT_WAIT (the chip's SPEC_GP, section 7) from the
; write to CTRL, or from the first read of STATUS that shows the error. sffx_abort
; and sffx_poll wait before they return (sffx_wait), and every writer here polls
; just before it writes (sffx_hold), so a caller cannot be too early or write
; before the error was read. Code that adds a RESET has to call sffx_wait too. The
; same goes for GO: not within that wait, and never in the one write with ABORT or
; RESET. Here GO is written in one place, alone, at the end of sffx_start.
;
; THE LIST BUILDER. The list is 2,048 bytes: commands (8 bytes each) from the
; bottom, matrices (32 bytes each) from the middle. X is the command cursor from
; sffx_dl_begin to sffx_dl_end; the SFFX_CMD macros store at it and step it:
;
;     lda #buffer                         ; 0 or 1: the frame store
;     jsr sffx_dl_begin                   ; X = the cursor
;     SFFX_CMD_FRAME 224, 144, 0
;     SFFX_CMD SFFX_PALETTE, 0, 0, MY_PALETTE       ; image offsets
;     jsr sffx_mtx_view                   ; ES_SFX_CAM -> a matrix, its pointer
;     SFFX_CMD_PTR SFFX_VIEW, 0, 0        ;   in ES_SFX_PTR
;     SFFX_CMD SFFX_CALL, 0, 0, MY_WORLD
;     SFFX_CMD SFFX_DRAW, 0, 0, 0
;     jsr sffx_dl_end                     ; END; C = 1: the list overflowed
;     jsr sffx_start                      ; C = 1: not now, the chip is busy
.import SF_LD_CART_SFFX                 ; only vendor/rom/sffx.cfg exports it
.assert SF_LD_CART_SFFX = 1, lderror, "sffx: link with vendor/rom/sffx.cfg"
; SlowROM, always: a FastROM read behind a chip slot has too little margin
.assert SF_HDR_MEMSEL = 0, error, "sffx: 65816 code on this cart is SlowROM (docs/notes/sffx.md)"
.assert SF_HDR_MAP_MODE = $20, error, "sffx: the header must say slow LoROM"

; ---- registers ---------------------------------------------------------------
SFFX_CTRL    = $7000                    ; W: b0 GO, b1 ABORT, b7 RESET
SFFX_STATUS  = $7001                    ; b0 BUSY, b1 FRAME, b2 TABLES, b6 ERROR
SFFX_ERROR   = $7002
SFFX_LIST    = $7004                    ; 32 bits: a pointer
SFFX_MULA    = $7010                    ; two s16...
SFFX_MULB    = $7012
SFFX_MULR    = $7014                    ; ...their s32 product, at once
SFFX_PERF    = $7020                    ; the last finished job (docs/notes/sffx.md)
SFFX_ID      = $70F0
SFFX_PROBE   = $70F4                    ; reads the complement of what was written

SFFX_GO      = $01
SFFX_ABORT   = $02
SFFX_ABORT_WAIT = SF_SFFX_ABORT_WAIT    ; 256 chip clocks: 64 master clocks
SFFX_BUSY    = $01
SFFX_ERR     = $40

SFFX_WHY_NO_CHIP = 1                    ; ES_SFX_WHY
SFFX_WHY_ADAPTER = 2

; ---- display-list commands (op) and material bits -----------------------------
SFFX_END = 0
SFFX_CALL = 1
SFFX_JUMP = 2
SFFX_CULL = 3
SFFX_FRAME = 4                          ; TICK: ok -- a command's number
SFFX_DRAW = 5
SFFX_PROJ = 6
SFFX_VIEW = 7
SFFX_MODEL = 8
SFFX_LIGHT = 9
SFFX_FOG = 10
SFFX_MATERIAL = 11
SFFX_COLORMAP = 12
SFFX_PALETTE = 13
SFFX_VERTS = 14
SFFX_TRIS = 15
SFFX_SPRITE = 16
SFFX_TABLES = 17
SFFX_PROGRAM = 18

SFFX_AREA    = ES_X_SFX_LIST_SIZE
SFFX_MTX_AT  = SFFX_AREA / 2            ; matrices start here in a list
SFFX_CMD_MAX = SFFX_MTX_AT / 8          ; commands a list holds, END included
SFFX_MTX_MAX = (SFFX_AREA - SFFX_MTX_AT) / 32
.assert ES_SFX_SHADOW_SIZE = SFFX_AREA, error, "sffx: the WRAM list and its copy differ in size"

; the camera block
SFFX_YAW   = ES_SFX_CAM + 0             ; 65,536 = a turn; 0 looks along +z,
SFFX_PITCH = ES_SFX_CAM + 2             ;   a quarter along +x. Up is positive
SFFX_POSX  = ES_SFX_CAM + 4             ; world units x 256, y up
SFFX_POSY  = ES_SFX_CAM + 8
SFFX_POSZ  = ES_SFX_CAM + 12

; ---- the builder's macros. X = the cursor; A clobbered ------------------------
; WIDTH-RISK: A16 I16 in and out, no width change inside.
.macro SFFX_STEP
    txa
    clc
    adc #8
    tax
.endmacro

; a command of constants; v = a 32-bit chip pointer (image offset, or $01xxxxxx)
.macro SFFX_CMD op, p, w, v
    SF_ASSERT_WIDTH 16, 16, "SFFX_CMD"
    .assert (op) <> SFFX_FRAME, error, "SFFX_CMD: use SFFX_CMD_FRAME, which checks the picture's size"
    lda #((op) | ((p) << 8))
    sta f:ES_SFX_SHADOW_LONG + 0, x
    lda #.loword(w)
    sta f:ES_SFX_SHADOW_LONG + 2, x
    lda #.loword(v)
    sta f:ES_SFX_SHADOW_LONG + 4, x
    lda #.hiword(v)
    sta f:ES_SFX_SHADOW_LONG + 6, x
    SFFX_STEP
.endmacro

; the same with the pointer from ES_SFX_PTR
.macro SFFX_CMD_PTR op, p, w
    SF_ASSERT_WIDTH 16, 16, "SFFX_CMD_PTR"
    .assert (op) <> SFFX_FRAME, error, "SFFX_CMD_PTR: use SFFX_CMD_FRAME, which checks the picture's size"
    lda #((op) | ((p) << 8))
    sta f:ES_SFX_SHADOW_LONG + 0, x
    lda #.loword(w)
    sta f:ES_SFX_SHADOW_LONG + 2, x
    lda z:ES_SFX_PTR
    sta f:ES_SFX_SHADOW_LONG + 4, x
    lda z:ES_SFX_PTR + 2
    sta f:ES_SFX_SHADOW_LONG + 6, x
    SFFX_STEP
.endmacro

; FRAME into the frame store sffx_dl_begin was given. The chip draws no picture
; narrower than SF_SFFX_MIN_WIDTH and does not say so: refused here
.macro SFFX_CMD_FRAME wid, hei, layout
    SF_ASSERT_WIDTH 16, 16, "SFFX_CMD_FRAME"
    .assert (wid) >= SF_SFFX_MIN_WIDTH, error, "SFFX_CMD_FRAME: a picture is at least 32 pixels wide"
    lda z:ES_SFX_BUF
    xba                                 ; p is the high byte
    ora #SFFX_FRAME
    sta f:ES_SFX_SHADOW_LONG + 0, x
    lda #((wid) / 8) | (((hei) / 8) << 8)
    sta f:ES_SFX_SHADOW_LONG + 2, x
    lda #(layout)
    sta f:ES_SFX_SHADOW_LONG + 4, x
    lda #0
    sta f:ES_SFX_SHADOW_LONG + 6, x
    SFFX_STEP
.endmacro

; A = (a x b) >> 14, floor: two 2.14 numbers by the chip's multiplier
.macro SFFX_MUL14 a_, b_
    lda a_
    sta a:SFFX_MULA
    lda b_
    sta a:SFFX_MULB
    lda a:SFFX_MULR + 2
    sta z:ES_SFX_T + 8
    lda a:SFFX_MULR
    asl a
    rol z:ES_SFX_T + 8
    asl a
    rol z:ES_SFX_T + 8
    lda z:ES_SFX_T + 8
.endmacro

; --- sffx_init: is the chip there, and may it run? ------------------------------
; CONTRACT sffx_init
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      ES_SFX_WHY = 0: the chip answered and is idle. SFFX_WHY_NO_CHIP:
;             it did not (plain memory gives back what was written, open bus
;             and another core give neither). SFFX_WHY_ADAPTER: it did, but a
;             multiplayer adapter is in port 2 (the power rule). Z set = 0
;   clobbers: A, N, Z, C
;   assumes:  MAIN's boot block, after tap_check_init, before anything touches
;             cart RAM. When ES_SFX_WHY is not 0 the game must not call
;             anything else here and must not read or write $70-$71
;   tail:     rts
; Nothing but PROBE is written before the chip has identified itself.
sffx_init:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sffx_init"
    lda #SFFX_WHY_NO_CHIP
    sta z:ES_SFX_WHY
    stz z:ES_SFX_HELD
    lda a:SFFX_ID
    cmp #('S' | ('F' << 8))
    bne @no
    sep #$20
    .a8
    lda a:SFFX_ID + 2
    cmp #'X'
    bne @no8
    lda #$5A
    sta a:SFFX_PROBE
    lda a:SFFX_PROBE
    cmp #$A5
    bne @no8
    lda #$C3
    sta a:SFFX_PROBE
    lda a:SFFX_PROBE
    cmp #$3C
    bne @no8
    rep #$20
    .a16
    jsr sffx_abort                      ; nothing from before a reset goes on
    lda z:ES_MTAP_ON
    beq :+
    lda #SFFX_WHY_ADAPTER
:   sta z:ES_SFX_WHY
    rts
@no8:
    .a8
    rep #$20
    .a16
@no:
    .a16
    lda z:ES_SFX_WHY                    ; Z clear
    rts

; --- sffx_start: copy the finished list to the cart and run it -------------------
; CONTRACT sffx_start
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       the list sffx_dl_end closed with C = 0
;   out:      C = 0: the chip runs it; the WRAM list may be built over, the frame
;             store is the chip's until sffx_poll says done. C = 1: refused, and
;             nothing was written: a job is running, or the call interrupted
;             another copy. Try again later
;   clobbers: A, X, Y, N, Z, C
;   assumes:  callable from the main thread and from an interrupt
;   tail:     rts
; Takes about 56 master clocks a byte (20 scanlines for a list of 500 bytes).
sffx_start:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sffx_start"
    jsr sffx_hold
    bcs @no
    lda z:ES_SFX_LEN
    dec a                               ; the commands
    ldx #.loword(ES_SFX_SHADOW)
    ldy #.loword(ES_X_SFX_LIST)
    phb
    mvn #ES_SFX_SHADOW_BANK, #ES_X_SFX_LIST_BANK
    plb
    lda z:ES_SFX_MTX
    sec
    sbc #(SFFX_MTX_AT + 1)              ; the matrices, if any
    bcc :+
    ldx #.loword(ES_SFX_SHADOW + SFFX_MTX_AT)
    ldy #.loword(ES_X_SFX_LIST + SFFX_MTX_AT)
    phb
    mvn #ES_SFX_SHADOW_BANK, #ES_X_SFX_LIST_BANK
    plb
:   lda #.loword(ES_X_SFX_LIST_PTR)
    sta a:SFFX_LIST
    lda #.hiword(ES_X_SFX_LIST_PTR)
    sta a:SFFX_LIST + 2
    sep #$20
    .a8
    lda #SFFX_GO
    sta a:SFFX_CTRL
    rep #$20
    .a16
    stz z:ES_SFX_HELD
    clc
@no:
    .a16
    rts

; The right to write cart RAM: C = 0, and the caller clears ES_SFX_HELD after its
; last write (or after GO). C = 1: a job runs, or the interrupted code holds it.
; An interrupt that starts the chip between the two tests is seen by the second.
; The poll is also what lets the caller write after a job that ended in an error:
; it reads STATUS, however long ago the job ended, and waits if there was one.
; A16 I16 DB=0. Clobbers A.
sffx_hold:
    .a16
    .i16
    lda z:ES_SFX_HELD
    cmp #1
    bcs :++                             ; held
    inc z:ES_SFX_HELD
    jsr sffx_poll
    bcc :+
    stz z:ES_SFX_HELD
:   ; C = BUSY
:   .a16
    rts

; --- sffx_store: bytes from WRAM into the cart's first 64 KB (a save) --------------
; CONTRACT sffx_store
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = bytes (1 or more), X = their address in bank $7E, Y = where to:
;             an sffx_ram data claim's 16-bit symbol (ES_X_name)
;   out:      C = 0: copied. C = 1: refused, a job is running; try again later
;   clobbers: A, X, Y, N, Z, C
;   assumes:  a scene that keeps the chip busy stops first (sfv_stop), or calls
;             this every tick until it succeeds
;   tail:     rts
sffx_store:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sffx_store"
    pha                                 ; WIDTH-RISK: A16 push, pulled on both arms
    jsr sffx_hold
    pla
    bcs :+
    dec a
    phb
    mvn #$7E, #ES_X_SFX_FRAMES_BANK     ; $70, where every data claim lies
    plb
    stz z:ES_SFX_HELD
    clc
:   rts

SFFX_WAIT_MC = SFFX_ABORT_WAIT / 4      ; master clocks

; --- sffx_wait: ABORT_WAIT, on its own ---------------------------------------------
; At least SFFX_ABORT_WAIT chip clocks (4 to a master clock). WIDTH-RISK: called in
; A8 and in A16, and nothing in it depends on a width; no register, no flag changes.
; (No CONTRACT block: its grammar has no word for "any width, and none set". The
; callers are in this file.)
; A nop is two cycles, one of them a fetch: 14 master clocks from SlowROM, 12 from
; memory at its fastest. The count is for the fastest, and leaves out the jsr and
; the rts, so the body alone is long enough. Measured: tests/test_sffx_hall.py.
; WIDTH-LINT: ok — nops and an rts: no byte of it is read by width
sffx_wait:
    .repeat (SFFX_WAIT_MC + 11) / 12
    nop
    .endrepeat
    rts

; Where the wait belongs. In the test twins (docs/notes/sffx.md, section 6) a word goes
; to cart RAM in the very next instruction, with no call or return in between to
; help; SFFX_WAIT_PLANT takes the wait out, and the emulator must then count it.
; WIDTH-RISK: any width in, the same out; flags kept; no register is touched.
.macro SFFX_CUT_SHORT from, safe
from:
.ifndef SFFX_WAIT_PLANT
    jsr sffx_wait
.endif
safe:
.ifdef SFFX_WAIT_SIM
    sta f:ES_X_SFX_LIST_LONG + SFFX_AREA - 4
.endif
.endmacro

; --- sffx_poll: has it finished? --------------------------------------------------
; CONTRACT sffx_poll
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      C = 1: still running. C = 0: idle, and A = the error of the last
;             job. 0: none. 3, 4, 5: something did not fit and was left out, the
;             picture is complete. 1, 2, 6: the job broke off, the picture is not.
;             After an error cart RAM may be written from here on: the wait is over
;   clobbers: A, N, V, Z, C
;   tail:     rts
sffx_poll:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sffx_poll"
    lda #(SFFX_BUSY << 8)
    bit a:SFFX_STATUS - 1               ; a word whose HIGH byte is STATUS (the low
                                        ;   one, CTRL, reads 0): V = its bit 6
.assert SFFX_ERR = $40, error, "sffx_poll: V is STATUS bit 6"
sffx_poll_read:
    bvc :+                              ; no error: no wait
    SFFX_CUT_SHORT sffx_poll_from, sffx_poll_safe
:   bne :+                              ; Z is still the bit test's: BUSY
    lda a:SFFX_ERROR
    and #$000F
    clc
    rts
:   sec                                 ; (an error seen while it runs is read, and
    rts                                 ;   waited for, again after its end)

; --- sffx_abort: stop at once -----------------------------------------------------
; CONTRACT sffx_abort
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the chip is idle and cart RAM may be written (the wait is over); the
;             frame store it was drawing is part old, part new. The next list has
;             to set COLORMAP, PROJ and the MATERIALs
;   clobbers: A, N, Z
;   tail:     rts
; Cart RAM is held meanwhile, so an interrupt in the middle cannot start a list.
sffx_abort:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sffx_abort"
    inc z:ES_SFX_HELD
    sep #$20
    .a8
    lda #SFFX_ABORT
    sta a:SFFX_CTRL
    SFFX_CUT_SHORT sffx_abort_from, sffx_abort_safe
    rep #$20
    .a16
    dec z:ES_SFX_HELD
    rts

.ifdef SFFX_WAIT_SIM
; CONTRACT sffx_go_sim
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      (test twins) the job stopped, and the list in cart RAM started again in
;             the first instruction the wait allows, or, with SFFX_WAIT_PLANT, at once
;   clobbers: A, N, Z
;   tail:     rts
sffx_go_sim:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sffx_go_sim"
    sep #$20
    .a8
    lda #SFFX_ABORT
    sta a:SFFX_CTRL
.ifndef SFFX_WAIT_PLANT
    jsr sffx_wait
.endif
    lda #SFFX_GO
    sta a:SFFX_CTRL
    rep #$20
    .a16
    rts
.endif

; --- sffx_clocks: what the last job took -------------------------------------------
; CONTRACT sffx_clocks
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      A = its chip clocks / 1,024 (11.93 us each)
;   clobbers: A, N, Z, C
;   tail:     rts
sffx_clocks:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sffx_clocks"
    lda a:SFFX_PERF                     ; clocks / 16, 24 bits: >> 6
    and #$00C0
    asl a
    asl a
    xba                                 ; bits 6, 7 -> 0, 1
    pha                                 ; WIDTH-RISK: pushed A16, pulled A16
    lda a:SFFX_PERF + 1
    asl a
    asl a
    ora 1, s
    sta 1, s
    pla
    rts

; --- sffx_hundredths: clocks / 1,024 -> hundredths of a millisecond -----------------
; CONTRACT sffx_hundredths
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = sffx_clocks' number, below 32,768
;   out:      A = hundredths of a ms (x 4,885 / 4,096; exact: 1.1925)
;   clobbers: A, N, Z, C, the multiplier
;   assumes:  the main thread (the multiplier is not shared with interrupts)
;   tail:     rts
sffx_hundredths:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sffx_hundredths"
    sta a:SFFX_MULA
    lda #((19 << 8) + 21)
    sta a:SFFX_MULB
    lda a:SFFX_MULR
    xba
    and #$00FF
    lsr a
    lsr a
    lsr a
    lsr a
    pha                                 ; WIDTH-RISK: pushed A16, pulled A16
    lda a:SFFX_MULR + 2
    asl a
    asl a
    asl a
    asl a
    ora 1, s
    sta 1, s
    pla
    rts

; --- sffx_dl_begin: open a list --------------------------------------------------
; CONTRACT sffx_dl_begin
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = 0 or 1, the frame store SFFX_CMD_FRAME will name. The last
;             list has been started (sffx_start), or is given up
;   out:      X = the command cursor
;   clobbers: A, N, Z, C
;   tail:     rts
sffx_dl_begin:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sffx_dl_begin"
    sta z:ES_SFX_BUF
    lda #SFFX_MTX_AT
    sta z:ES_SFX_MTX
    ldx #0
    rts

; --- sffx_dl_end: END, and did it fit? --------------------------------------------------
; CONTRACT sffx_dl_end
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       X = the cursor
;   out:      C = 0: closed. C = 1: more than SFFX_CMD_MAX commands or
;             SFFX_MTX_MAX matrices, and something was overwritten: do not start
;             it
;   clobbers: A, X, N, Z, C
;   tail:     rts
sffx_dl_end:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sffx_dl_end"
    SFFX_CMD SFFX_END, 0, 0, 0
    stx z:ES_SFX_LEN
    cpx #(SFFX_MTX_AT + 1)
    bcs :+
    lda z:ES_SFX_MTX
    cmp #(SFFX_AREA + 1)
:   rts

; --- sffx_sin / sffx_cos ------------------------------------------------------------------
; CONTRACT sffx_cos
;   entry:    A16 I16
;   exit:     A16 I16
;   in:       as sffx_sin
;   out:      A = its cosine, 2.14
;   clobbers: A, N, Z, C
;   tail:     into sffx_sin
sffx_cos:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sffx_cos"
    clc
    adc #(64 << 8)                      ; a quarter turn on
; CONTRACT sffx_sin
;   entry:    A16 I16
;   exit:     A16 I16
;   in:       A = an angle, 65,536 = a turn (1,024 steps are told apart)
;   out:      A = its sine, 2.14
;   clobbers: A, N, Z, C
;   tail:     rts
sffx_sin:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sffx_sin"
    phx
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    cmp #(1 << 9)                           ; C = the lower half: negative
    php
    and #511
    cmp #257
    bcc :+
    eor #511                            ; 512 - i
    inc a
:   asl a
    tax
    lda f:sffx_sin_tab, x
    plp
    bcc :+
    eor #$FFFF
    inc a
:   plx
    rts

SX_SY = ES_SFX_T + 0
SX_CY = ES_SFX_T + 2
SX_SP = ES_SFX_T + 4
SX_CP = ES_SFX_T + 6

; --- sffx_mtx_view: the camera -> a VIEW matrix ----------------------------------------------
; CONTRACT sffx_mtx_view
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       ES_SFX_CAM (SFFX_YAW, SFFX_PITCH, SFFX_POSX/Y/Z)
;   out:      the matrix in the open list, ES_SFX_PTR = its chip pointer (for
;             SFFX_CMD_PTR SFFX_VIEW). Rows right, down, forward:
;               cos y          0       -sin y
;               sin p sin y   -cos p    sin p cos y
;               cos p sin y    sin p    cos p cos y
;   clobbers: A, Y, N, Z, C, ES_SFX_T, the multiplier. X is kept
;   tail:     rts
sffx_mtx_view:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sffx_mtx_view"
    lda z:SFFX_YAW
    jsr sffx_sin
    sta z:SX_SY
    lda z:SFFX_YAW
    jsr sffx_cos
    sta z:SX_CY
    lda z:SFFX_PITCH
    jsr sffx_sin
    sta z:SX_SP
    lda z:SFFX_PITCH
    jsr sffx_cos
    sta z:SX_CP
    phx
    ldx z:ES_SFX_MTX
    lda z:SX_CY
    sta f:ES_SFX_SHADOW_LONG + 0, x
    lda #0
    sta f:ES_SFX_SHADOW_LONG + 2, x
    sec
    sbc z:SX_SY
    sta f:ES_SFX_SHADOW_LONG + 4, x
    SFFX_MUL14 z:SX_SP, z:SX_SY
    sta f:ES_SFX_SHADOW_LONG + 6, x
    lda #0
    sec
    sbc z:SX_CP
    sta f:ES_SFX_SHADOW_LONG + 8, x
    SFFX_MUL14 z:SX_SP, z:SX_CY
    sta f:ES_SFX_SHADOW_LONG + 10, x
    SFFX_MUL14 z:SX_CP, z:SX_SY
    sta f:ES_SFX_SHADOW_LONG + 12, x
    lda z:SX_SP
    sta f:ES_SFX_SHADOW_LONG + 14, x
    SFFX_MUL14 z:SX_CP, z:SX_CY
    sta f:ES_SFX_SHADOW_LONG + 16, x
    bra sffx_mtx_pos

; --- sffx_mtx_yaw: a model turned about its upright axis -> a MODEL matrix ------------------------
; CONTRACT sffx_mtx_yaw
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = the angle; SFFX_POSX/Y/Z = where its origin stands (the
;             camera's words: write them after sffx_mtx_view has used them)
;   out:      as sffx_mtx_view
;               cos a   0   sin a
;                 0     1     0
;              -sin a   0   cos a
;   clobbers: A, Y, N, Z, C, ES_SFX_T. X is kept
;   tail:     rts
sffx_mtx_yaw:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sffx_mtx_yaw"
    pha                                 ; WIDTH-RISK: pushed A16, pulled A16
    jsr sffx_sin
    sta z:SX_SY
    pla
    jsr sffx_cos
    sta z:SX_CY
    phx
    ldx z:ES_SFX_MTX
    lda z:SX_CY
    sta f:ES_SFX_SHADOW_LONG + 0, x
    sta f:ES_SFX_SHADOW_LONG + 16, x
    lda z:SX_SY
    sta f:ES_SFX_SHADOW_LONG + 4, x
    lda #0
    sta f:ES_SFX_SHADOW_LONG + 2, x
    sta f:ES_SFX_SHADOW_LONG + 6, x
    sta f:ES_SFX_SHADOW_LONG + 10, x
    sta f:ES_SFX_SHADOW_LONG + 14, x
    sec
    sbc z:SX_SY
    sta f:ES_SFX_SHADOW_LONG + 12, x
    lda #(64 << 8)                     ; 1.0
    sta f:ES_SFX_SHADOW_LONG + 8, x
    ; fall into the position

; the tail of both: spare word, position, pointer, the next matrix. X pushed.
sffx_mtx_pos:
    .a16
    .i16
    lda #0
    sta f:ES_SFX_SHADOW_LONG + 18, x
    lda z:SFFX_POSX
    sta f:ES_SFX_SHADOW_LONG + 20, x
    lda z:SFFX_POSX + 2
    sta f:ES_SFX_SHADOW_LONG + 22, x
    lda z:SFFX_POSY
    sta f:ES_SFX_SHADOW_LONG + 24, x
    lda z:SFFX_POSY + 2
    sta f:ES_SFX_SHADOW_LONG + 26, x
    lda z:SFFX_POSZ
    sta f:ES_SFX_SHADOW_LONG + 28, x
    lda z:SFFX_POSZ + 2
    sta f:ES_SFX_SHADOW_LONG + 30, x
    txa
    clc
    adc #.loword(ES_X_SFX_LIST_PTR)     ; where its copy will be
    sta z:ES_SFX_PTR
    lda #.hiword(ES_X_SFX_LIST_PTR)
    sta z:ES_SFX_PTR + 2
    txa
    clc
    adc #32
    sta z:ES_SFX_MTX
    plx
    rts

; sin(i / 1,024 turn), i = 0..256, 2.14 (tools/sffx/dl.py makes and checks it)
sffx_sin_tab:
    .include "sffx_sin.inc"
