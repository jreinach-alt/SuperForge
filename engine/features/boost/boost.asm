; =============================================================================
; boost.asm — the game update on the SA-1, the commit on the S-CPU
; =============================================================================
; docs/sa1_boost.md is the author's guide; this file is the mechanism. Shared
; code, top-level. ONE SOURCE, TWO BUILDS: SF_BOOST (allocator-emitted) says
; whether this ROM runs the update on the SA-1 (1) or on the S-CPU (0); every
; difference between the two is a `.if SF_BOOST` here, never in the game.
;
; THE UPDATE CONTRACT (both builds, both CPUs):
;   entry   A16 I16, D = the boost page (SF_BOOST_PAGE on the S-CPU,
;           SF_BOOST_PAGE_SA1 on the SA-1), DB = SF_BOOST_DB
;   exit    A16 I16 (D and DB may be anything: the caller restores them)
;   may     read/write update state: `z:` page symbols (state.toml's @dp vars,
;           ES_BST_* inbox), `a:` block symbols (state.toml's wram vars,
;           ES_BST_OAM) and ROM through `f:` long forms; call bst_mul_q8
;   may NOT touch the PPU, WRAM outside the block, S-CPU direct page or any
;   I/O port: on a boosted build none of them exists for the CPU running it
;
; THE TICK, split (boost_frame, once per frame on the S-CPU):
;   publish   the last update has finished -> its OAM buffer becomes front
;             (the NMI commits front every armed VBlank), and the game's
;             S-CPU present half runs against the finished state
;   kick      the inbox is written (pad, presses since the last start, frames
;             elapsed, which OAM buffer to write) and the next update starts.
;             Boosted: sa1_call and return — the S-CPU goes to sleep in WRAM
;             while the SA-1 works. Plain: the update runs right here, then
;             publishes at once.
; An update that runs past a frame simply misses it: nothing is published,
; the screen keeps the last picture, and the next kick reports dt = 2.

BST_FRONT = ES_BST_CTL + 0
BST_BUSY  = ES_BST_CTL + 2
BST_ACC   = ES_BST_CTL + 4
BST_LASTK = ES_BST_CTL + 6
BST_VEC   = ES_BST_CTL + 8

BST_OAM_IMAGE = ES_BST_OAM_SIZE / 2     ; one 544-byte OAM image
BST_OAM_LOW   = BST_OAM_IMAGE - 32      ; its 512-byte entry table
BST_PARK_Y    = 240                     ; Y = $F0: off the bottom
BSTQ_REGS     = $4300 + ES_H_BSTQ_CH * 16

.assert BST_OAM_IMAGE = 544, error, "boost: bst_oam must hold two OAM images"

; --- boost_init: boot ---------------------------------------------------------
; CONTRACT boost_init
;   entry:    A16 I16 DB=0 DP=0
;   in:       NMI off (MAIN's boot block)
;   exit:     A16 I16
;   out:      the SA-1 booted (boosted build); the WRAM idle stub in place;
;             BOTH OAM images written in full (every sprite parked at Y=$F0,
;             hi tables zero) so the first commit reads initialised bytes;
;             the commit state idle with image 0 front
;   clobbers: A, X, N, Z, C
;   tail:     rts
boost_init:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "boost_init"
.if SF_BOOST
    jsr sa1_boot                ; BW-RAM writable from here on
.endif
    ldx #0
:   lda f:boost_idle_rom, x
    sta f:ES_BST_IDLE_LONG, x
    inx
    inx
    cpx #ES_BST_IDLE_SIZE
    bcc :-
    ; ---- both OAM images: entries parked, hi tables clear -----------------
    ldx #0
    ldy #BST_OAM_LOW            ; image 0: entries end here...
    jsr @image
    ldy #(BST_OAM_IMAGE + BST_OAM_LOW)
    jsr @image                  ; ...image 1
    stz z:BST_FRONT
    stz z:BST_BUSY
    stz z:BST_ACC
    lda a:ES_SM_FRAME
    sta z:BST_LASTK
    rts
; X = the image's first byte, Y = the end of its entry table. Parks the 128
; entries (X = 0, Y = $F0, tile 0, attr 0), then zeroes the 32-byte hi table.
@image:
    .a16
    .i16
    sty z:BST_VEC               ; borrowed: nothing is in flight at boot
@ent:
    .a16
    lda #(BST_PARK_Y << 8)      ; bytes 0-1: X = 0, Y = $F0
    sta f:ES_BST_OAM_LONG, x
    inx
    inx
    lda #0
    sta f:ES_BST_OAM_LONG, x    ; bytes 2-3: tile 0, attr 0
    inx
    inx
    cpx z:BST_VEC
    bcc @ent
    ldy #16
@hi:
    .a16
    lda #0
    sta f:ES_BST_OAM_LONG, x
    inx
    inx
    dey
    bne @hi
    rts

; --- boost_run: run a game routine on the update CPU, and wait ---------------
; CONTRACT boost_run
;   entry:    A16 I16 DB=0 DP=0
;   exit:     A16 I16 DB=0 DP=0
;   in:       A = the routine (bank $00), entered under THE UPDATE CONTRACT
;   out:      the routine has run to completion on the update CPU
;   clobbers: A, X, Y, N, Z, C
;   assumes:  nothing in flight (boot, or between boost_frame calls with no
;             update running). For the game's one-time init
;   tail:     rts
boost_run:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "boost_run"
.if SF_BOOST
    tax                         ; the routine rides in the mailbox argument
    lda #sa1x_boost_enter
    jsr sa1_call
    jmp sa1_wait
.else
    sta z:BST_VEC
    phd
    phb
    lda #SF_BOOST_PAGE          ; REG-LINT: ok — the boost page is update
    tcd                         ;   state RAM (S-CPU DP on this build), never
                                ;   a port; phd/pld bracket it
    SF_SET_DB SF_BOOST_DB
    ldx #0
    jsr (BST_VEC, x)            ; (abs,x) reads bank $00 = the DP word
    rep #$30
    .a16
    .i16
    plb
    pld
    rts
.endif

; --- boost_frame: the S-CPU's half of the tick (once per frame) --------------
; CONTRACT boost_frame
;   entry:    A16 I16 DB=0 DP=0
;   exit:     A16 I16 DB=0 DP=0
;   in:       called after input_read, before the frame sync
;   out:      a finished update published (front = its OAM image) and the
;             game's present half run; the next update given its inbox and
;             started — or, boosted, nothing if the SA-1 is still on the
;             last one (the frame keeps the last picture)
;   clobbers: A, X, Y, N, Z, C
;   assumes:  the rail defines boost_game_update (THE UPDATE CONTRACT) and
;             boost_game_present (S-CPU, A16 I16 DB=0 D=0, reads update
;             state through SF_BOOST_PAGE + page symbol)
;   tail:     rts
boost_frame:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "boost_frame"
    lda z:ES_INP_PRESS
    ora z:BST_ACC
    sta z:BST_ACC               ; presses survive a frame the update spans
    lda z:BST_BUSY
    beq @kick
.if SF_BOOST
    jsr sa1_poll
    beq :+
    rts                         ; still drawing: this frame shows the last one
:   jsr boost_publish
.endif
@kick:
    .a16
    ; ---- the inbox (the page: S-CPU DP or I-RAM — one absolute form) -----
    lda a:ES_SM_FRAME
    tax
    sec
    sbc z:BST_LASTK
    stx z:BST_LASTK
    sta a:SF_BOOST_PAGE + ES_BST_DT
    lda z:ES_INP_CUR
    sta a:SF_BOOST_PAGE + ES_BST_PAD
    lda z:BST_ACC
    sta a:SF_BOOST_PAGE + ES_BST_PRESS
    stz z:BST_ACC
    lda z:BST_FRONT
    eor #BST_OAM_IMAGE          ; the image NOT on screen
    sta a:SF_BOOST_PAGE + ES_BST_OBUF
    lda #1
    sta z:BST_BUSY
.if SF_BOOST
    ldx #boost_game_update
    lda #sa1x_boost_enter
    jmp sa1_call                ; non-blocking: published at a later frame
.else
    lda #boost_game_update
    jsr boost_run
    jmp boost_publish           ; plain: finished, so publish now
.endif

; --- boost_publish: the finished update's image becomes front ----------------
; In/out: A16 I16 DB=0 D=0. Clobbers A, X, Y.
boost_publish:
    .a16
    .i16
    lda a:SF_BOOST_PAGE + ES_BST_OBUF
    sta z:BST_FRONT             ; one 16-bit store: the NMI sees old or new
    stz z:BST_BUSY
    jmp boost_game_present

; --- boost_frame_sync: arm the NMI, sleep in WRAM until it has run -----------
; CONTRACT boost_frame_sync
;   entry:    A16 I16 DB=0 DP=0
;   exit:     A16 I16
;   out:      as sm_frame_sync: the NMI armed and consumed exactly once
;   clobbers: A, N, Z
;   assumes:  boost_init copied the stub. WHY IT EXISTS: the SA-1 waits a
;             cycle whenever the S-CPU's bus is on the same memory, and an
;             S-CPU halted in `wai` still "holds" the memory it last fetched
;             from (docs/sa1.md §4). Fetching the wait loop from WRAM leaves
;             cart ROM to the SA-1 for the whole sleep
;   tail:     rts
boost_frame_sync:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "boost_frame_sync"
    sep #$20
    .a8
    lda #1
    sta z:ES_SM_NMI             ; nmi_ready
    jsl ES_BST_IDLE_LONG        ; returns once the NMI cleared it
    rep #$20
    .a16
    rts

; The stub, entered A8 with D = 0:  wai / lda dp nmi_ready / bne / rtl.
; Copied by boost_init; ES_BST_IDLE_SIZE bytes (the tail is padding).
boost_idle_rom:
    .byte $CB                   ; wai
    .byte $A5, <ES_SM_NMI       ; lda z:ES_SM_NMI (A8)
    .byte $D0, $FB              ; bne -5 (back to the wai)
    .byte $6B                   ; rtl
    .byte $EA, $EA              ; nop padding to the claim's size
.assert ES_BST_IDLE_SIZE = 8, error, "boost: the idle stub is 8 bytes"

; --- boost_nmi_commit: the published OAM image -> OAM (every armed VBlank) ---
; CONTRACT boost_nmi_commit
;   entry:    A8 I16 DB=0
;   in:       the rail's sm_nmi_hook convention
;   exit:     A8 I16
;   out:      hardware OAM = the front image (544 B), OAMADD reset first
;   clobbers: A, N, Z, C
;   tail:     rts
boost_nmi_commit:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "boost_nmi_commit"
    stz a:$2102                 ; OAMADD = 0
    stz a:$2103
    lda #ES_H_BSTQ_DMAP
    sta a:BSTQ_REGS + 0
    lda #ES_H_BSTQ_BBAD
    sta a:BSTQ_REGS + 1
    lda #ES_BST_OAM_BANK
    sta a:BSTQ_REGS + 4         ; A1B: bank $7E, or BW-RAM's $40
    rep #$20
    .a16
    lda #ES_BST_OAM
    clc
    adc z:BST_FRONT
    sta a:BSTQ_REGS + 2         ; A1T
    lda #BST_OAM_IMAGE
    sta a:BSTQ_REGS + 5         ; DAS, re-armed every frame
    sep #$20
    .a8
    lda #(1 << ES_H_BSTQ_CH)
    sta a:$420B
    rts

; --- bst_mul_q8: the update's multiply ---------------------------------------
; A = floor(v * k / 256), the same bits on both builds. Boosted, it is the
; SA-1's maths unit (sa1x_mul_q8, sa1_boost.asm); plain, the S-CPU's 8x8
; multiplier twice, with the rounding made to match.
.if SF_BOOST
bst_mul_q8 = sa1x_mul_q8
.else
; CONTRACT bst_mul_q8
;   entry:    A16 I16
;   exit:     A16 I16
;   in:       under THE UPDATE CONTRACT; A = v, signed 16-bit
;             (|v| < 32768); X = k, 0..255
;   out:      A = floor(v * k / 256)
;   clobbers: N, Z, C (and the multiplier). X and Y preserved
;   tail:     rts
bst_mul_q8:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "bst_mul_q8"
    sta z:ES_BST_MT             ; v (its sign decides the rounding)
    cmp #$8000                  ; sta sets no flags: test the sign here
    bcc :+
    eor #$FFFF
    inc a
:   sta z:ES_BST_MT + 2         ; |v|
    sep #$20
    .a8
    txa
    sta f:$004202               ; WRMPYA = k (held for both products)
    lda z:ES_BST_MT + 2
    sta f:$004203               ; WRMPYB = |v| lo: 8 cycles to the product
    rep #$20
    .a16
    nop
    nop
    lda f:$004216               ; lo * k
    sta z:ES_BST_MT + 4
    sep #$20
    .a8
    lda z:ES_BST_MT + 3
    sta f:$004203               ; WRMPYB = |v| hi
    rep #$20
    .a16
    nop
    nop
    lda z:ES_BST_MT + 5
    and #$00FF                  ; (lo * k) >> 8
    clc
    adc f:$004216               ; + hi * k  = floor(|v| * k / 256)
    bit z:ES_BST_MT
    bpl @done
    ; negative v: floor(-P / 256) = -ceil(P / 256)
    pha
    lda z:ES_BST_MT + 4
    and #$00FF
    cmp #1                      ; C = a fraction was dropped
    pla
    adc #0
    eor #$FFFF
    inc a
@done:
    .a16
    rts
.endif
