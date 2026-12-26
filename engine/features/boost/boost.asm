; =============================================================================
; boost.asm — the game update on the SA-1, the commit on the S-CPU
; =============================================================================
; docs/notes/sa1_boost.md is the author's guide; this file is the mechanism. Shared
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
;
; FAILURE (docs/notes/sa1_boost.md §7). Every carry the sa1 feature returns is
; passed up: boost_init, boost_run and boost_frame return C SET when the
; update CPU failed them. A failure is recorded, never published:
;   BST_SKIP  +1 for every update that was not started (refused) or was
;             abandoned (timed out), and for a failed boot or init job
;   BST_STOP  the cause bits (BST_STOP_*). Non-zero = boost is stopped:
;             no update is started again and nothing is published again, so
;             the screen keeps the last picture an update FINISHED
; together with the sa1 diagnostic record (docs/notes/sa1.md §9), which a game's
; HUD shows so a console failure reads as a cause, not a frozen screen.

BST_FRONT = ES_BST_CTL + 0
BST_BUSY  = ES_BST_CTL + 2
BST_ACC   = ES_BST_CTL + 4
BST_LASTK = ES_BST_CTL + 6
BST_VEC   = ES_BST_CTL + 8
BST_WAITF = ES_BST_CTL + 10             ; frames the running update has taken.
                                        ;   TICK: ok — counts toward the hang bound
BST_SKIP  = ES_BST_CTL + 12             ; updates refused / abandoned (HUD)
BST_STOP  = ES_BST_CTL + 14             ; why boost stopped (0 = running)

BST_STOP_BOOT   = $0001                 ; sa1_boot: the SA-1 never signed in
BST_STOP_RUN    = $0002                 ; boost_run: call refused or wait timed out
BST_STOP_UPDATE = $0004                 ; an update passed the BST_TIMEOUT bound
BST_STOP_REFUSE = $0008                 ; boost_frame: sa1_call refused a kick
BST_TIMEOUT     = 60                    ; frames an update may take before it
                                        ;   is abandoned (the demo's worst: 2).
                                        ;   TICK: ok — a hang bound, ~1 s NTSC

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
;             the commit state idle with image 0 front; BST_SKIP zero.
;             C clear = ready. C SET = sa1_boot timed out (boosted build
;             only): BST_STOP = BST_STOP_BOOT, BST_SKIP = 1, and boost_run /
;             boost_frame refuse from here on
;   clobbers: A, X, N, Z, C
;   tail:     rts
boost_init:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "boost_init"
.if SF_BOOST
    jsr sa1_boot                ; BW-RAM writable from here on (SBWE is set
    lda #0                      ;   before the READY wait, so a boot that
    rol a                       ;   timed out leaves it writable too)
    pha                         ; the verdict: 1 = timed out (2 bytes, A16)
.else
    pea 0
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
    stz z:BST_WAITF
    stz z:BST_SKIP
    stz z:BST_STOP
    lda a:ES_SM_FRAME
    sta z:BST_LASTK
    pla                         ; the boot verdict (A16: the push above)
    beq :+
    lda #BST_STOP_BOOT
    jmp boost_stop              ; C set
:   clc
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
;   out:      C clear: the routine has run to completion on the update
;             CPU. C SET (boosted build only): it did not — boost was
;             already stopped, sa1_call refused, or sa1_wait timed out (the
;             last two raise BST_STOP_RUN and count BST_SKIP). The routine's
;             state must then be treated as never written
;   clobbers: A, X, Y, N, Z, C
;   assumes:  nothing in flight (boot, or between boost_frame calls with no
;             update running). For the game's one-time init
;   tail:     rts
boost_run:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "boost_run"
.if SF_BOOST
    ldy z:BST_STOP
    bne @stopped
    tax                         ; the routine rides in the mailbox argument
    lda #sa1x_boost_enter
    jsr sa1_call
    bcs @failed                 ; refused: nothing was queued
    jsr sa1_wait
    bcs @failed                 ; timed out: the SA-1 is still on it
    rts                         ; C clear
@failed:
    .a16
    lda #BST_STOP_RUN
    jmp boost_stop
@stopped:
    .a16
    sec
    rts
.else
; WIDTH-RISK: the plain arm re-points D at the boost page and DB at the
; block, then calls the game's routine through the page. Entry A16/I16 D=0
; DB=0; the routine may return in either width, so `rep #$30` restores
; A16/I16 before plb/pld put DB and D back. Stack: phd (2) + phb (1) pushed,
; plb (1) + pld (2) popped — the routine itself must leave S balanced.
    sta z:BST_VEC
    phd
    phb
    lda #SF_BOOST_PAGE          ; REG-LINT: ok — the boost page is update
    tcd                         ;   state RAM (S-CPU DP on this build), never
                                ;   a port; phd/pld bracket it
    SF_SET_DB SF_BOOST_DB
    ldx #0
    jsr (BST_VEC, x)            ; (abs,x) reads the PROGRAM bank: $00, or
                                ;   the $80 FastROM mirror on the plain cart —
                                ;   both map low WRAM, so it is the DP word
    rep #$30
    .a16
    .i16
    plb
    pld
    clc                         ; the S-CPU cannot fail its own call
    rts
.endif

; --- boost_stop: record a failure and stop boost ------------------------------
; In: A16 I16 D=0, A = the BST_STOP_* cause. Out: C SET. Clobbers A.
boost_stop:
    .a16
    .i16
    tsb z:BST_STOP
    inc z:BST_SKIP
    sec
    rts

; --- boost_frame: the S-CPU's half of the tick (once per frame) --------------
; CONTRACT boost_frame
;   entry:    A16 I16 DB=0 DP=0
;   exit:     A16 I16 DB=0 DP=0
;   in:       called after input_read, before the frame sync
;   out:      a finished update published (front = its OAM image) and the
;             game's present half run; the next update given its inbox and
;             started — or, boosted, nothing if the SA-1 is still on the
;             last one (the frame keeps the last picture). C clear = normal.
;             C SET (boosted build only) = no update was started this frame
;             because the update CPU failed: boost was already stopped
;             (BST_STOP), or this frame's update was refused, or the running
;             one passed BST_TIMEOUT frames (both count BST_SKIP and stop
;             boost). A refused or abandoned update is NEVER published: the
;             screen keeps the last update that finished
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
.if SF_BOOST
    lda z:BST_STOP
    bne @stopped                ; the update CPU failed: nothing runs again
    lda z:BST_BUSY
    beq @idle
    jsr sa1_poll
    beq @finished
    inc z:BST_WAITF             ; still drawing: this frame shows the last one
    lda z:BST_WAITF
    cmp #BST_TIMEOUT
    bcs @timeout
    clc
    rts
@timeout:
    .a16
    lda #BST_STOP_UPDATE        ; abandoned: its image is never published
    jmp boost_stop
@stopped:
    .a16
    sec
    rts
@finished:
    .a16
    jsr boost_publish
@idle:
    .a16
    ; One job at a time (docs/notes/sa1.md §3): the inbox below is the job's input,
    ; so it is written only once the mailbox says nothing is in flight.
    jsr sa1_poll
    bne @refused
.endif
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
.if SF_BOOST
    ldx #boost_game_update
    lda #sa1x_boost_enter
    jsr sa1_call                ; non-blocking: published at a later frame
    bcs @refused                ; nothing queued: BUSY stays 0, no publish
    lda #1
    sta z:BST_BUSY              ; only now: a job the SA-1 really has
    stz z:BST_WAITF
    clc
    rts
@refused:
    .a16
    lda #BST_STOP_REFUSE
    jmp boost_stop
.else
    lda #1
    sta z:BST_BUSY
    lda #boost_game_update
    jsr boost_run
    jsr boost_publish           ; plain: finished, so publish now
    clc
    rts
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
; WIDTH-RISK: the stub is raw bytes that assume A8 (its `lda dp` has a 1-byte
; operand only in A8) and D = 0. boost_frame_sync enters it after `sep #$20`
; and goes back to A16 with `rep #$20`; the index width is never touched.
; CONTRACT boost_frame_sync
;   entry:    A16 I16 DB=0 DP=0
;   exit:     A16 I16
;   out:      as sm_frame_sync: the NMI armed and consumed exactly once
;   clobbers: A, N, Z
;   assumes:  boost_init copied the stub. WHY IT EXISTS: the SA-1 waits a
;             cycle whenever the S-CPU's bus is on the same memory, and an
;             S-CPU halted in `wai` still "holds" the memory it last fetched
;             from (docs/notes/sa1.md §4). Fetching the wait loop from WRAM leaves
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
; WIDTH-RISK: entered from the NMI hook in A8/I16; toggles to A16 for the
; source address and DAS, and back to A8 before the MDMAEN write. Exit A8.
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
; SA-1's maths unit (sa1x_mul_q8, sa1_boost.asm); plain, the PPU's signed
; 16x8 multiplier ($211B/$211C -> $2134-$2136), which Mode 1 leaves free and
; which answers at once: the S-CPU's fastest general multiply for this shape.
; (Generic: a caller whose k is a constant could do better with shifts, so a
; plain build's speed is this engine routine's, not a hand-tuned S-CPU's.)
.if SF_BOOST
bst_mul_q8 = sa1x_mul_q8
.else
; CONTRACT bst_mul_q8
;   entry:    A16 I16
;   exit:     A16 I16
;   in:       under THE UPDATE CONTRACT; A = v, signed 16-bit; X = k, 0..255
;   out:      A = floor(v * k / 256)
;   clobbers: N, Z, C, V (and M7A, M7B). X and Y preserved
;   assumes:  BG mode 0-6 (in Mode 7 the PPU uses the multiplier while it
;             draws), and no NMI writes M7A-M7Y or BG1HOFS/BG1VOFS: they
;             all share the PPU's one write-twice latch, so an NMI between
;             the two M7A writes would replace v's low byte.
;             sa1_boost_demo's NMI writes INIDISP, OAM, VRAM and HDMAEN only
;   tail:     rts
; The k operand is SIGNED 8-bit: a k of 128..255 multiplies as k - 256, so
; for those v is added back: floor(v * (k - 256) / 256) + v = floor(v*k/256).
bst_mul_q8:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "bst_mul_q8"
    sta z:ES_BST_MT             ; v (added back when k >= 128)
    sep #$20
    .a8
    sta f:$00211B               ; M7A low byte (the latch)
    xba
    sta f:$00211B               ; M7A high byte: M7A = v
    txa
    sta f:$00211C               ; M7B = k as a signed byte: product ready
    rep #$20
    .a16
    lda f:$002135               ; bits 8-23 = floor(v * (int8)k / 256)
    cpx #128
    bcc @done
    clc
    adc z:ES_BST_MT
@done:
    .a16
    rts
.endif
