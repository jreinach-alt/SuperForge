; =============================================================================
; gsu_obj.asm — the SuperFX sprite canvas: atlas, STOP IRQ, VBlank copy
; =============================================================================
; See feature.toml for the atlas layout, the budget and the two-buffer
; pipeline. Included inside the scene's scope. The RENDERER that composes it
; supplies two routines by name (gsu_opoly is the first):
;
;   gop_results  A8/I16, X = the buffer whose job just STOPped (0/1): read the
;                job's per-object results from Game Pak RAM (RAN is 0) and
;                write that buffer's OAM image (GOBJ_IMG + X * 34)
;   gop_kick     A8/I16, interrupts masked: start the next job if there is
;                new work and a free buffer (it calls gobj_start); it must
;                refuse while GOBJ_ERR is set (the GSU was stopped)
;   gop_shown    A8/I16, NMI: X = the buffer just copied to OBJ VRAM: record
;                what the renderer keeps per picture as the SHOWN one (the
;                copy is the moment a picture goes on screen)
;
; GSU I/O ports are granted to this file by its gsu_ram claim (no_literals).
; While GO = 1 the 65816 may write only SFR and SCMR; nothing below touches
; another GSU port unless GOBJ_BUSY = 0.

GOBJ_BUSY   = ES_GOBJ_CTL + 0       ; u8: buffer + 1 of the RUNNING job, 0 = idle
GOBJ_READY  = ES_GOBJ_CTL + 1       ; u8: buffer + 1 of a finished, uncopied job
GOBJ_LOCK   = ES_GOBJ_CTL + 2       ; u8: a kick in progress (re-entry guard)
GOBJ_CLSR   = ES_GOBJ_CTL + 3       ; u8: 0 = 10.74 MHz, 1 = 21.48 MHz
GOBJ_SCMR   = ES_GOBJ_CTL + 4       ; u8: the SCMR value in force (RAN bit)
GOBJ_PIPE   = ES_GOBJ_CTL + 5       ; u8: 1 = the STOP IRQ starts the next job,
                                    ;     0 = frame-paced: only the game
                                    ;     loop's commit starts jobs
GOBJ_SHOWN  = ES_GOBJ_CTL + 6       ; u16: pictures copied to VRAM, ever
GOBJ_WTICK  = ES_GOBJ_CTL + 8       ; u16: VBlanks in the current fps window
GOBJ_WSHOWN = ES_GOBJ_CTL + 10      ; u16: pictures copied in the window
GOBJ_FPS    = ES_GOBJ_CTL + 12      ; u16: pictures copied in the last window
GOBJ_DRAWN  = ES_GOBJ_CTL + 14      ; u16: jobs finished, ever
                                    ; +16 u16: free (was the copy-end line;
                                    ;   tests now break on the HDMAEN write)
GOBJ_IRQS   = ES_GOBJ_CTL + 18      ; u16: GSU STOP interrupts taken
GOBJ_LAST   = ES_GOBJ_CTL + 20      ; u8: the buffer the last job drew into
GOBJ_SHOWB  = ES_GOBJ_CTL + 21      ; u8: the buffer the last copy showed
GOBJ_BENCH  = ES_GOBJ_CTL + 22      ; u8: non-zero = start a job at every
                                    ;     STOP even with no new parameters
                                    ;     (DRAWN then counts the GSU's own
                                    ;     throughput; set by measurement
                                    ;     tools, docs/notes/gsu.md §8)
GOBJ_WLEN   = ES_GOBJ_CTL + 24      ; u16: VBlanks per fps window = one second
                                    ;     on this console (60 NTSC, 50 PAL)
GOBJ_ERR    = ES_GOBJ_CTL + 26      ; u16: 0, or GOBJ_ERR_*: the GSU was
                                    ;     stopped and no job starts again
GOBJ_BAGE   = ES_GOBJ_CTL + 28      ; u16: VBlanks the running job has been
                                    ;     busy (the watchdog's count)
GOBJ_LATEV  = ES_GOBJ_CTL + 30      ; u16: the late-start guard's line: an
                                    ;     NMI entered on it or later skips
                                    ;     the copy this VBlank
GOBJ_LATE   = ES_GOBJ_CTL + 32      ; u16: copies the guard deferred, ever
GOBJ_NMIV   = ES_GOBJ_CTL + 34      ; u16: the line the last collect began on
GOBJ_CRC_RAM  = ES_GOBJ_CTL + 36    ; u16: gobj_crc_ram's last result
GOBJ_CRC_VRAM = ES_GOBJ_CTL + 38    ; u16: gobj_crc_vram's last result
GOBJ_CRC    = ES_GOBJ_CTL + 40      ; u16: the running CRC (scratch)
GOBJ_PTR    = ES_GOBJ_CTL + 42      ; 3 B: the atlas buffer's long address

GOBJ_IMG_STRIDE = 34                ; 8 entries x 4 B + hi-table bytes 0..1
.assert GOBJ_IMG_STRIDE * 2 <= ES_GOBJ_IMG_SIZE, error, "gobj_img holds two OAM images"
.assert ES_O_GOBJ = 0 && ES_O_GOBJ_SPRITES = 8, error, "gsu_obj's OAM image is slots 0..7 (hi-table bytes 0..1)"

GOBJ_FPS_NTSC   = 60                ; VBlanks a second, by region ($213F bit 4)
GOBJ_FPS_PAL    = 50
GOBJ_STAT78_PAL = $10               ; STAT78 ($213F) bit 4: 1 = PAL (50 Hz)
; THE LATE-START GUARD. A normal NMI reaches gobj_nmi_collect on line 225
; (NTSC) and the whole VBlank's work then ends with GOBJ_MARGIN_LINES or more
; to spare before HDMA starts on line 0 (docs/notes/gsu.md §8.3, measured by
; tests/test_gsu_m7_demo.py). An NMI that enters later than that slack allows
; would push the engine's HDMA re-arm past line 0, so the copy waits a frame
; instead (the old picture, and its floor, stay up one more frame).
GOBJ_VBL_NTSC   = 225               ; the first VBlank line
GOBJ_PAL_EXTRA  = 50                ; PAL: 312 - 262 more lines before line 0
GOBJ_LATE_SLACK = 4                 ; lines of lateness the margin absorbs
GOBJ_ERR_GO_TIMEOUT = 1             ; gobj_run_sync: the enter job never STOPped
GOBJ_ERR_WATCHDOG   = 2             ; the NMI watchdog: a running job never did
; THE WATCHDOG. A job that never STOPs raises no IRQ, so nothing would ever
; collect it: the picture AND the floor (which follows the shown picture)
; would freeze. The NMI counts the VBlanks a job has been running; past
; GOBJ_WATCHDOG it writes GO = 0 (SFR is writable while GO = 1), takes the
; RAM back and records GOBJ_ERR_WATCHDOG. The slowest legal job is a
; picture of 8 geospheres at 10.74 MHz, ~3 frames (docs/notes/gsu.md §8.4): 20x.
GOBJ_WATCHDOG   = 60
; gobj_run_sync's bound: GOBJ_SYNC_OUTER x 65536 polls of SFR, ~100 master
; clocks a poll from slow ROM: ~52 M master clocks, ~146 NTSC frames. The
; enter job is the same as any picture (~3 frames at worst): ~50x.
GOBJ_SYNC_OUTER = 8
GOBJ_SCMR_RAN   = $08               ; SCMR: Game Pak RAM to the GSU
GOBJ_SFR_GO     = $20               ; SFR low byte: GO
GOBJ_SFRH_IRQ   = $80               ; SFR high byte: the STOP IRQ flag (read clears)
GOBJ_CFGR_MASK  = $80               ; CFGR: IRQ masked; MS0 = 0 (required at 21 MHz)
GOBJ_OBSEL_SZ   = 3 << 5            ; OBSEL sizes: 16 x 16 small, 32 x 32 large
GOBJ_REGS = $4300 + ES_H_GOBJQ_CH * 16
GOBJO_REGS = $4300 + ES_H_GOBJO_CH * 16
; THE RE-ARM CONTRACT (gsu_v2 audit-2 N1; the engine's per-frame re-arm
; rule, docs/01 + scene_mgr sm_nmi_core). Both channels are `own_channel`
; vblank claims, never an ACTIVE claim in any scene, so they are outside
; ES_SM_REARM_MASK: the NMI core's re-arm writes only channels that carry an
; active claim somewhere, and never rewrites these two from its shadow
; (which holds zeros for them — a re-arm over them used to send the atlas
; to INIDISP: a black screen from a passing build). The asserts below are
; the feature's own belt for that, independent of the allocator (which
; keeps own_channel claims off every HDMA channel, _own_above_rearm). Each
; copy also writes every register it needs (DMAP, BBAD, A1T, A1B, DAS), so
; nothing depends on a register surviving between copies.
; >>> gobj_rearm_guard (tests/test_gsu_m7_demo.py cuts this block for its controls)
.ifndef ES_SM_REARM_MASK
    .error "gsu_obj: no ES_SM_REARM_MASK - the allocator did not say which channels the NMI core re-arms"
.endif
    .assert ((ES_SM_REARM_MASK >> ES_H_GOBJQ_CH) & 1) = 0, error, "gsu_obj: the gobjq channel is in the NMI core's re-arm mask (ES_SM_REARM_MASK)"
    .assert ((ES_SM_REARM_MASK >> ES_H_GOBJO_CH) & 1) = 0, error, "gsu_obj: the gobjo channel is in the NMI core's re-arm mask (ES_SM_REARM_MASK)"
; <<< gobj_rearm_guard
; THIS FEATURE OWNS OAM (feature.toml, docs/notes/gsu.md §8): it parks all 128
; entries at enter and DMAs only its 34 bytes per picture. oam_sprites
; uploads a whole 544-B shadow every armed VBlank, which would overwrite
; this feature's slots (and spend ~3.5 of the ~6 lines of margin). Until
; the engine's per-frame re-arm rule this composition was refused only
; incidentally (oamq is not own_channel, so there was no short re-arm and
; the guard above's old form fired); the refusal is now explicit.
.ifdef ES_H_OAMQ_CH
    .error "gsu_obj: composed with oam_sprites - gsu_obj owns OAM (it parks all 128 entries and DMAs its own 34 bytes); oam_sprites' 544-B shadow upload would overwrite its slots"
.endif
GOBJ_HIDE_Y = 224                   ; a hidden entry: below the display

; --- gobj_arm: the GSU's static registers and OBSEL (scene enter) -----------
; CONTRACT gobj_arm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      SFR = 0 (GSU stopped, code cache flushed), CFGR (IRQ
;             masked), CLSR from GOBJ_CLSR, PBR = the RAM bank, SCMR = the
;             atlas shape with RAN = 0 (and its shadow), OBSEL; BUSY / READY
;             / LOCK clear; GOBJ_WLEN and GOBJ_LATEV for this console's region
;   clobbers: A, N, Z
;   assumes:  scene enter: forced blank, interrupts masked, GSU stopped
;   tail:     rts
gobj_arm:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "gobj_arm"
    sep #$20
    .a8
    ; ---- a known chip, not power-on state (fullsnes "Writing to Code-Cache":
    ; SFR = 0000h stops the GSU, forces CBR = 0000h and marks every cache
    ; line empty). RAMBR is the GSU's own: every job sets it (`ramb`).
    stz a:$3030                     ; SFR low: GO = 0
    stz a:$3031                     ; SFR high
    ; ---- this console's second and its late-start line ($213F bit 4) ------
    rep #$20
    .a16
    lda #GOBJ_FPS_NTSC
    sta z:GOBJ_WLEN
    lda #(GOBJ_VBL_NTSC + GOBJ_LATE_SLACK)
    sta z:GOBJ_LATEV
    sep #$20
    .a8
    lda a:$213F                     ; STAT78 (also resets the OPVCT flip-flop)
    and #GOBJ_STAT78_PAL
    beq :+
    rep #$20
    .a16
    lda #GOBJ_FPS_PAL
    sta z:GOBJ_WLEN
    lda #(GOBJ_VBL_NTSC + GOBJ_PAL_EXTRA + GOBJ_LATE_SLACK)
    sta z:GOBJ_LATEV
    sep #$20
:   .a8
    lda #GOBJ_CFGR_MASK
    sta a:$3037                     ; CFGR
    lda z:GOBJ_CLSR
    sta a:$3039                     ; CLSR
    lda #ES_G_GOBJ_ATLAS_BANK
    sta a:$3034                     ; PBR: programs run from Game Pak RAM
    lda #ES_G_GOBJ_ATLAS_SCMR
    sta z:GOBJ_SCMR
    sta a:$303A                     ; SCMR: OBJ mode, 16 colours, RAN = RON = 0
    lda #(GOBJ_OBSEL_SZ | ES_V_GOBJ_CHR_OBSEL_BASE)
    sta a:$2101                     ; OBSEL
    stz z:GOBJ_BUSY
    stz z:GOBJ_READY
    stz z:GOBJ_LOCK
    rep #$20
    .a16
    rts

; --- gobj_start: start a job into buffer A (any context, interrupts masked) -
; CONTRACT gobj_start
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   in:       A = the target buffer (0/1), X = the job's program counter
;   out:      SCBR = that buffer, CLSR, RAN = 1, GO set; BUSY = A + 1,
;             LAST = A, BAGE = 0 (the watchdog's count restarts per job)
;   clobbers: A, N, Z
;   assumes:  GOBJ_BUSY = 0 (the GSU ignores its other ports while GO = 1)
;             and GOBJ_ERR = 0; the job's parameters are already in Game Pak
;             RAM; called with the I flag set (gop_kick's contract)
;   tail:     rts
gobj_start:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "gobj_start"
    sta z:GOBJ_LAST
    stz z:GOBJ_BAGE                 ; the watchdog times THIS job: pipelined,
    stz z:GOBJ_BAGE + 1             ;   BUSY never reads 0 at an NMI
    inc a
    sta z:GOBJ_BUSY
    dec a
    beq :+
    lda #ES_G_GOBJ_ATLAS_SCBR1
    bra :++
:   lda #ES_G_GOBJ_ATLAS_SCBR0
:   sta a:$3038                     ; SCBR: the target buffer
    lda z:GOBJ_CLSR
    sta a:$3039                     ; CLSR (L/R toggles it live)
    lda #(ES_G_GOBJ_ATLAS_SCMR | GOBJ_SCMR_RAN)
    sta z:GOBJ_SCMR
    sta a:$303A                     ; RAN = 1: the RAM is the GSU's
    stx a:$301E                     ; R15; the high byte ($301F) sets GO
    rts

; --- gobj_run_sync: one job to STOP, polled and bounded (scene enter only) --
; CONTRACT gobj_run_sync
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = the target buffer, X = the job's program counter
;   out:      C = 0: the job ran to STOP; RAN = 0; BUSY = 0; its OAM image
;             built (gop_results) and READY = buffer + 1. C = 1: GO was
;             still set after the bound (GOBJ_SYNC_OUTER x 65536 polls,
;             ~2.4 s): GO = 0 written (the GSU stops), RAN = 0, BUSY = 0,
;             GOBJ_ERR = GOBJ_ERR_GO_TIMEOUT, nothing collected
;   clobbers: A, X, Y, N, Z, C
;   assumes:  gobj_arm ran (CFGR masks the IRQ); interrupts masked
;   tail:     rts
gobj_run_sync:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "gobj_run_sync"
    sep #$20
    .a8
    jsr gobj_start
    ldx #GOBJ_SYNC_OUTER
@outer:
    .a8
    ldy #0                          ; 65536 polls
@wait:
    .a8
    lda a:$3030
    and #GOBJ_SFR_GO
    beq @done
    dey
    bne @wait
    dex
    bne @outer
    jsr gobj_halt_gsu               ; the bound ran out
    rep #$20
    .a16
    lda #GOBJ_ERR_GO_TIMEOUT
    sta z:GOBJ_ERR
    sec
    rts
@done:
    .a8
    jsr gobj_stopped
    rep #$20
    .a16
    clc
    rts

; --- gobj_halt_gsu: stop a job that never STOPped (sync bound, watchdog) -----
; CONTRACT gobj_halt_gsu
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      GO = 0 (the GSU stops: SFR is the one port the 65816 may write
;             while GO = 1), RAN = 0 and its shadow, BUSY = 0, BAGE = 0.
;             No results are collected: gobj_stopped is NOT called (it is
;             the STOP interrupt's, and not re-entrant)
;   clobbers: A, N, Z
;   tail:     rts
gobj_halt_gsu:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "gobj_halt_gsu"
    stz a:$3030                     ; SFR low: GO = 0
    lda z:GOBJ_SCMR
    and #<~GOBJ_SCMR_RAN
    sta z:GOBJ_SCMR
    sta a:$303A                     ; RAN = 0: the RAM is the 65816's
    stz z:GOBJ_BUSY
    stz z:GOBJ_BAGE
    stz z:GOBJ_BAGE + 1
    rts

; --- gobj_stopped: a job STOPped -> its results, READY (IRQ + sync) --------
; CONTRACT gobj_stopped
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      RAN = 0; gop_results built the buffer's OAM image; READY =
;             that buffer + 1 (a still-uncopied older picture is dropped:
;             newest wins); BUSY = 0; DRAWN + 1
;   clobbers: A, X, Y, N, Z, C
;   assumes:  GOBJ_BUSY != 0 and GO = 0. BUSY is cleared LAST, so an NMI
;             landing in the middle sees the GSU as busy. NOT RE-ENTRANT:
;             only the STOP interrupt (and the masked enter-time sync run)
;             may call it — an NMI-side poll that saw GO = 0 and BUSY != 0
;             would re-enter a handler it interrupted (a measured failure:
;             the re-entered collect pushed the VBlank copy 25 lines late)
;   tail:     rts
gobj_stopped:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "gobj_stopped"
    lda z:GOBJ_SCMR
    and #<~GOBJ_SCMR_RAN
    sta z:GOBJ_SCMR
    sta a:$303A                     ; RAN = 0: the RAM is the 65816's
    lda z:GOBJ_BUSY
    dec a
    rep #$20
    .a16
    and #$00FF
    tax                             ; X = the buffer
    sep #$20
    .a8
    jsr gop_results
    lda z:GOBJ_BUSY
    sta z:GOBJ_READY
    stz z:GOBJ_BUSY
    rep #$20
    .a16
    inc z:GOBJ_DRAWN
    sep #$20
    .a8
    rts

; --- gobj_irq_on: arm the STOP interrupt (scene enter, after the sync job) --
; CONTRACT gobj_irq_on
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      any latched STOP flag read away; CFGR = IRQ enabled
;   clobbers: A, N, Z
;   assumes:  GSU stopped; the caller CLIs when it is ready to take IRQs
;   tail:     rts
gobj_irq_on:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "gobj_irq_on"
    sep #$20
    .a8
    lda a:$3031                     ; SFR high: reading clears the IRQ flag
    stz a:$3037                     ; CFGR: IRQ on, MS0 = 0
    rep #$20
    .a16
    rts

; --- gobj_irq: the 65816 IRQ vector's body ----------------------------------
; The cart IRQ line's only source in a scene composing gsu_obj (the HVIRQ
; claim refuses the H/V timer beside it). Saves everything, runs with D = 0
; and DB = 0, takes the STOP only if SFR says it was the GSU's.
gobj_irq:
    rep #$30
    .a16
    .i16
    pha
    phx
    phy
    phb
    phd
    lda #0
    tcd
    sep #$20
    .a8
    pha
    plb                             ; DB = 0
    lda a:$3031                     ; SFR high: bit 7 = the STOP IRQ (clears)
    bpl @out
    rep #$20
    .a16
    inc z:GOBJ_IRQS
    sep #$20
    .a8
    lda z:GOBJ_BUSY
    beq @out
    jsr gobj_stopped
    lda z:GOBJ_PIPE
    beq @out
    jsr gop_kick                    ; pipelined: the next job starts NOW
@out:
    .a8
    rep #$30
    .a16
    .i16
    pld
    plb
    ply
    plx
    pla
    rti

; --- gobj_copy: buffer X -> OBJ VRAM, one DMA ---------------------------------
; CONTRACT gobj_copy
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   in:       X = the buffer (0/1)
;   out:      ES_G_GOBJ_ATLAS_BUF_BYTES bytes at OBJ tile 0 of gobj_chr
;   clobbers: A, X, N, Z, VMAIN, VMADD, the gobjq channel
;   assumes:  VBlank or forced blank; RAN = 0 for the duration (the caller's)
;   tail:     rts
; Every register the DMA reads is written here, every copy (audit-2 N1's
; runtime belt): the allocator and the asserts at the top keep the NMI
; core's re-arm off this channel, and this keeps the copy correct even if
; something else ever does write it.
; THE ORDER IS gsu.asm's gsu_copy_now, store for store (A1T, DAS, A1B, DMAP,
; BBAD, then MDMAEN; DMAP and BBAD as two byte stores): that copy runs on a
; 1992 NTSC SNES and this routine's former order never has. Which difference
; matters is what game/gsu_copytest asks; the former routine is kept there.
gobj_copy:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "gobj_copy"
    lda #$80
    sta a:$2115                     ; VMAIN: +1 word after the high byte
    rep #$20
    .a16
    lda #ES_V_GOBJ_CHR
    sta a:$2116                     ; VMADD
    cpx #0
    beq :+
    lda #ES_G_GOBJ_ATLAS_B1
    bra :++
:   lda #ES_G_GOBJ_ATLAS_B0
:   sta a:GOBJ_REGS + 2             ; A1T: the buffer
    lda #ES_G_GOBJ_ATLAS_BUF_BYTES
    sta a:GOBJ_REGS + 5             ; DAS (single-shot: armed per copy)
    sep #$20
    .a8
    lda #ES_G_GOBJ_ATLAS_BANK
    sta a:GOBJ_REGS + 4             ; A1B: the atlas bank
    lda #ES_H_GOBJQ_DMAP
    sta a:GOBJ_REGS + 0             ; DMAP
    lda #ES_H_GOBJQ_BBAD
    sta a:GOBJ_REGS + 1             ; BBAD: the VMDATA word port
    lda #(1 << ES_H_GOBJQ_CH)
    sta a:$420B
    rts
.assert ES_G_GOBJ_ATLAS_BUF_BYTES <= ES_V_GOBJ_CHR_WORDS * 2, error, "the atlas outgrew its OBJ VRAM claim"

; --- gobj_oam_commit: buffer X's OAM image -> OAM, two DMAs ---------------
; Slots 0..7 (32 B at OAM word 0) and hi-table bytes 0..1 (OAM word $100).
; The rest of OAM was parked once at enter (gobj_oam_init) and OAM keeps
; it: no 544-B shadow upload per frame, which is what lets the 4 KB atlas,
; the placement and the engine's HDMA re-arm all fit one VBlank (docs/notes/gsu.md
; §8, "the VBlank").
; CONTRACT gobj_oam_commit
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   in:       X = the buffer (0/1)
;   out:      OAM slots 0..7 + their hi bits = the image
;   clobbers: A, X, N, Z, OAMADD, the gobjo channel
;   assumes:  VBlank or forced blank
;   tail:     rts
; Like gobj_copy, it writes every register the DMAs read (DMAP / BBAD / A1B
; once: a GP-DMA changes only A1T and DAS).
gobj_oam_commit:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "gobj_oam_commit"
    stz a:$2102                     ; OAMADD = word 0, no priority rotation
    stz a:$2103
    lda #ES_GOBJ_IMG_BANK
    sta a:GOBJO_REGS + 4            ; A1B: the OAM image's bank
    rep #$20
    .a16
    lda #(ES_H_GOBJO_BBAD << 8) | ES_H_GOBJO_DMAP
    sta a:GOBJO_REGS + 0            ; DMAP + BBAD (OAMDATA), one store
    txa
    beq :+
    lda #GOBJ_IMG_STRIDE
:   clc
    adc #ES_GOBJ_IMG
    sta a:GOBJO_REGS + 2            ; A1T: the image
    tax
    lda #(GOBJ_IMG_STRIDE - 2)
    sta a:GOBJO_REGS + 5            ; DAS: the 8 entries (single-shot)
    sep #$20
    .a8
    lda #(1 << ES_H_GOBJO_CH)
    sta a:$420B
    stz a:$2102                     ; OAMADD = word $100: the hi table
    lda #1
    sta a:$2103
    rep #$20
    .a16
    txa
    clc
    adc #(GOBJ_IMG_STRIDE - 2)
    sta a:GOBJO_REGS + 2            ; A1T: the image's hi bytes
    lda #2
    sta a:GOBJO_REGS + 5            ; DAS (re-armed: single-shot)
    sep #$20
    .a8
    lda #(1 << ES_H_GOBJO_CH)
    sta a:$420B
    rts

; --- gobj_oam_hide: slots 0..7 hidden, small (the watchdog; VBlank) --------
; CONTRACT gobj_oam_hide
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      OAM slots 0..7 x 0, y GOBJ_HIDE_Y, tile 0, attr 0; their
;             hi-table bytes 0..1 = 0
;   clobbers: A, X, N, Z, OAMADD
;   assumes:  VBlank or forced blank
;   tail:     rts
gobj_oam_hide:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "gobj_oam_hide"
    stz a:$2102                     ; OAMADD = word 0
    stz a:$2103
    ldx #ES_O_GOBJ_SPRITES
:   stz a:$2104                     ; x
    lda #GOBJ_HIDE_Y
    sta a:$2104                     ; y: below the display
    stz a:$2104                     ; tile
    stz a:$2104                     ; attr
    dex
    bne :-
    stz a:$2102                     ; OAMADD = word $100: the hi table
    lda #1
    sta a:$2103
    stz a:$2104                     ; slots 0..3
    stz a:$2104                     ; slots 4..7
    rts

; --- gobj_oam_init: every OAM entry hidden, small (scene enter) -------------
; CONTRACT gobj_oam_init
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      all 128 entries x 0, y GOBJ_HIDE_Y, tile 0, attr 0; hi table 0
;   clobbers: A, X, N, Z, OAMADD
;   assumes:  forced blank (OAM is writable)
;   tail:     rts
gobj_oam_init:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "gobj_oam_init"
    sep #$20
    .a8
    stz a:$2102
    stz a:$2103
    ldx #128
:   stz a:$2104                     ; x
    lda #GOBJ_HIDE_Y
    sta a:$2104                     ; y: below the display
    stz a:$2104                     ; tile
    stz a:$2104                     ; attr
    dex
    bne :-
    ldx #32
:   stz a:$2104                     ; hi table: X9 = 0, small
    dex
    bne :-
    rep #$20
    .a16
    rts

; --- gobj_nmi_collect: the ready picture -> VRAM + OAM (NMI hook) ---------
; CONTRACT gobj_nmi_collect
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      C = 1: a ready buffer was copied to OBJ VRAM and its OAM image
;             to OAM slots 0..7 (gobj_oam_commit), GOBJ_SHOWB = that
;             buffer, and the renderer's gop_shown recorded it; C = 0:
;             nothing ready, or the NMI entered on GOBJ_LATEV or later (the
;             late-start guard: GOBJ_LATE + 1, the copy waits a frame) — the
;             old picture stays. Always: the fps window advanced, GOBJ_NMIV
;             = the entry line, and the watchdog ran (a job busy for
;             GOBJ_WATCHDOG VBlanks is stopped: GOBJ_ERR_WATCHDOG)
;   clobbers: A, X, Y, N, Z, C, VMAIN, VMADD, the gobjq / gobjo channels
;   assumes:  FIRST in the NMI hook (the copy is most of the VBlank). A
;             running job (pipelined mode) is parked by RAN = 0 for the
;             copy and resumes after it
;   tail:     rts
gobj_nmi_collect:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "gobj_nmi_collect"
    ; SLHV latches the counters only while WRIO ($4201) bit 7 is set
    ; (fullsnes "213Ch/213Dh - OPHCT/OPVCT": all three latch methods "are
    ; working only if WRIO.Bit7 is (or was) set"). mtap drops WRIO.7 to 0
    ; briefly in the main thread for pads 3/4 and sets it again; a feature
    ; that ever left it 0 at NMI time would make this read a stale line and
    ; the late-start guard below judge the wrong VBlank.
    lda a:$213F                     ; reset the OPVCT read flip-flop
    lda a:$2137                     ; SLHV: latch H/V
    lda a:$213D
    sta z:GOBJ_NMIV
    lda a:$213D
    and #1
    sta z:GOBJ_NMIV + 1
    rep #$20
    .a16
    inc z:GOBJ_WTICK
    lda z:GOBJ_WTICK
    cmp z:GOBJ_WLEN
    bcc @win
    stz z:GOBJ_WTICK
    lda z:GOBJ_WSHOWN
    sta z:GOBJ_FPS
    stz z:GOBJ_WSHOWN
@win:
    .a16
    ; ---- the watchdog: a job that never STOPs ------------------------------
    lda z:GOBJ_BUSY
    and #$00FF
    bne @busy
    stz z:GOBJ_BAGE
    bra @ready
@busy:
    .a16
    inc z:GOBJ_BAGE
    lda z:GOBJ_BAGE
    cmp #GOBJ_WATCHDOG
    bcc @ready
    lda #GOBJ_ERR_WATCHDOG
    sta z:GOBJ_ERR
    sep #$20
    .a8
    jsr gobj_halt_gsu
    stz z:GOBJ_READY                ; nothing more goes up ...
    jsr gobj_oam_hide               ; ... and the stale solids come down
    rep #$20
    .a16
@ready:
    .a16
    lda z:GOBJ_READY
    and #$00FF
    beq @none16
    ; ---- the late-start guard ----------------------------------------------
    ldx z:GOBJ_NMIV
    cpx z:GOBJ_LATEV
    bcc @copy
    inc z:GOBJ_LATE
@none16:
    .a16
    sep #$20
    .a8
    clc
    rts
@copy:
    .a16
    dec a
    tax                             ; X = the buffer (C high byte is 0)
    sep #$20
    .a8
    phx
    lda z:GOBJ_SCMR
    and #<~GOBJ_SCMR_RAN
    sta a:$303A                     ; park a running job; the RAM is ours
    jsr gobj_copy
    lda z:GOBJ_SCMR
    sta a:$303A                     ; RAN as it was: a parked job resumes
    plx
    txa
    sta z:GOBJ_SHOWB
    jsr gobj_oam_commit
    stz z:GOBJ_READY
    rep #$20
    .a16
    inc z:GOBJ_SHOWN
    inc z:GOBJ_WSHOWN
    lda z:GOBJ_SHOWB
    and #$00FF
    tax                             ; X = the buffer shown
    sep #$20
    .a8
    jsr gop_shown                   ; the renderer's record of it
    sec
    rts

; --- the self-check: a CRC of each end of the copy ---------------------------
; gobj_crc_ram (the shown buffer in Game Pak RAM) and gobj_crc_vram (OBJ
; tiles 0..127) walk the same 4 KB in the same byte order (VRAM word low byte
; then high byte), so equal results mean the atlas the GSU drew is the atlas
; the copy left in OBJ VRAM. The CRC is the `gsu` feature's (gsu_crc16.inc):
; tests/test_gsu_m7_demo.py recomputes both in Python from Mesen's memory.
.include "gsu_crc16.inc"

; WIDTH-RISK: entry A8 I16 with the byte in A; exit A8 I16 (GSU_CRC16_BYTE).
.macro GOBJ_CRC_BYTE
    GSU_CRC16_BYTE GOBJ_CRC, gobj_crc_tab
.endmacro

; CONTRACT gobj_crc_ram
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       X = the buffer (0/1)
;   out:      A = GOBJ_CRC_RAM = the CRC of that atlas buffer in Game Pak RAM
;   clobbers: A, X, Y, N, Z, C
;   assumes:  the GSU is stopped and RAN = 0 (the RAM is the 65816's)
;   tail:     rts
gobj_crc_ram:
    rep #$20                        ; resync: the macro definitions above
    .a16                            ;   read to the linter as a fall-through
    .i16
    SF_ASSERT_WIDTH 16, 16, "gobj_crc_ram"
    stz z:GOBJ_CRC
    lda #ES_G_GOBJ_ATLAS_B0
    cpx #0
    beq :+
    lda #ES_G_GOBJ_ATLAS_B1
:   sta z:GOBJ_PTR
    sep #$20
    .a8
    lda #ES_G_GOBJ_ATLAS_BANK
    sta z:GOBJ_PTR + 2
    ldy #0
@b:
    .a8
    lda [GOBJ_PTR], y
    GOBJ_CRC_BYTE
    iny
    cpy #ES_G_GOBJ_ATLAS_BUF_BYTES
    bne @b
    rep #$20
    .a16
    lda z:GOBJ_CRC
    sta z:GOBJ_CRC_RAM
    rts

; CONTRACT gobj_crc_vram
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      A = GOBJ_CRC_VRAM = the CRC of OBJ tiles 0..127 in VRAM
;   clobbers: A, X, Y, N, Z, C, VMAIN, VMADD
;   assumes:  forced blank AND NMI masked (the NMI hook moves VMADD)
;   tail:     rts
gobj_crc_vram:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "gobj_crc_vram"
    stz z:GOBJ_CRC
    sep #$20
    .a8
    lda #$80
    sta a:$2115                     ; VMAIN: +1 word after the high byte
    rep #$20
    .a16
    lda #ES_V_GOBJ_CHR
    sta a:$2116                     ; the VMADD write loads the read prefetch
    sep #$20
    .a8
    ; fullsnes "2139h": a read prefetches from the OLD address before it
    ; steps, so after a VMADD write the first word comes back twice. One
    ; dummy high-byte read re-primes the prefetch and steps to word 1; the
    ; next pair is word 0 (the `gsu` feature's gsu_crc_vram, measured).
    lda a:$213A
    ldy #(ES_G_GOBJ_ATLAS_BUF_BYTES / 2)
@w:
    .a8
    lda a:$2139                     ; RDVRAML
    GOBJ_CRC_BYTE
    lda a:$213A                     ; RDVRAMH (then the address steps)
    GOBJ_CRC_BYTE
    dey
    bne @w
    rep #$20
    .a16
    lda z:GOBJ_CRC
    sta z:GOBJ_CRC_VRAM
    rts

.segment "RODATA"
gobj_crc_tab:                       ; CRC-16/XMODEM, assembler-built
    GSU_CRC16_TABLE
.segment "CODE"
