; =============================================================================
; sa1.asm — the SA-1 cart: boot, the call-a-routine API, character conversion
; =============================================================================
; docs/sa1.md is the author's guide; this file is the mechanism. Shared code,
; top-level (global symbols): the mailbox and boot record are global iram
; claims, so every scene sees the same symbols.
;
; TWO CPUs RUN THIS FILE. Routines named sa1_* run on the S-CPU; sa1x_* and
; the three handlers run on the SA-1. Both are 65816s, so the width
; discipline is the same on each side — and each side's widths are its OWN:
; nothing here assumes the other CPU's P register.
;
; Register map (fullsnes "SNES Cart SA-1 I/O Map", re-derived against Mesen2
; Core/SNES/Coprocessors/SA1/Sa1.cpp). The window $2200-$23FF is silicon on
; this board only; the allocator opens it to no_literals for an SA-1 cart.

; The link-time board check: only an SA-1 linker config exports this, so a
; rail that composes `sa1` but links a plain LoROM config fails to link
; (unresolved external) instead of shipping a cart whose header lies.
.import SF_LD_CART_SA1

SA1_SIG_A    = -123             ; the boot record's maths-unit operands:
SA1_SIG_B    = 77               ;   the product only the SA-1 can produce
SA1_MAGIC    = 'S' | ('1' << 8) ; "S1", little-endian
SA1_READY    = $A5              ; boot record +7, written LAST
SA1_BOOT_MSG = $05              ; the CCNT message nibble at release; the
                                ;   SA-1 reads it back through CFR ($2301)

SA1_MB_ROUTINE = ES_I_SA1_MBOX + 0
SA1_MB_ARG     = ES_I_SA1_MBOX + 2
SA1_MB_CALL    = ES_I_SA1_MBOX + 4
SA1_MB_DONE    = ES_I_SA1_MBOX + 6

; =============================================================================
; S-CPU side
; =============================================================================

; --- sa1_boot: vectors, write-enables, release from reset, wait to sign in --
; CONTRACT sa1_boot
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the SA-1 running its idle loop (WAI, IRQ from the S-CPU
;             enabled); the boot record signed; the mailbox's sequences
;             equal (nothing in flight); BW-RAM and I-RAM writable from
;             both CPUs; Super MMC at its default LoROM-compatible banks
;   clobbers: A, N, Z, C
;   assumes:  boot code, once per power-on, before any sa1_call. Blocks
;             until the SA-1 signs in (a few hundred SA-1 cycles)
;   tail:     rts
sa1_boot:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sa1_boot"
    sep #$20
    .a8
    lda #$20
    sta a:$2200                 ; CCNT: hold the SA-1 in reset while we set up
    rep #$20
    .a16
    lda #sa1_reset_handler
    sta a:$2203                 ; CRV (lo, hi): the SA-1's reset vector
    lda #sa1_nmi_handler
    sta a:$2205                 ; CNV
    lda #sa1_irq_handler
    sta a:$2207                 ; CIV
    sep #$20
    .a8
    stz a:$2220                 ; CXB..FXB: the power-on Super MMC banks,
    lda #1                      ;   written rather than assumed — LoROM
    sta a:$2221                 ;   $00-$3F = ROM 0-2 MiB, $80-$BF = 2-4 MiB
    lda #2
    sta a:$2222
    lda #3
    sta a:$2223
    stz a:$2201                 ; SIE: no SA-1 interrupts reach the S-CPU —
                                ;   completion is polled (docs/sa1.md §3)
    lda #$A0
    sta a:$2202                 ; SIC: clear both S-CPU-side flags
    stz a:$2224                 ; BMAPS: BW-RAM block 0 at $6000
    lda #$80
    sta a:$2226                 ; SBWE: S-CPU may write BW-RAM
    lda #$FF
    sta a:$2229                 ; SIWP: S-CPU may write all of I-RAM
    rep #$20
    .a16
    stz a:SA1_MB_CALL           ; nothing in flight. Power-on I-RAM is
    stz a:SA1_MB_DONE           ;   random (rule 5): these are the writes
    stz a:ES_I_SA1_SIG + 6      ;   the handshake reads, and +7 is cleared
                                ;   so a stale READY cannot pass the wait
    sep #$20
    .a8
    lda #SA1_BOOT_MSG
    sta a:$2200                 ; CCNT: reset released, message nibble = 5
@wait:
    .a8
    lda a:ES_I_SA1_SIG + 7
    cmp #SA1_READY
    bne @wait
    rep #$20
    .a16
    rts

; --- sa1_call: run a routine on the SA-1 (non-blocking) ---------------------
; CONTRACT sa1_call
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = the routine's address (bank $00 — this ROM's CODE), X = a
;             16-bit argument the routine receives in X
;   out:      the job queued and the SA-1 interrupted; it runs the routine
;             with A16 I16 DB=0 and an UNDEFINED D (the routine sets its own
;             — see sa1_irq_handler), then publishes completion
;   clobbers: A, N, Z, C
;   assumes:  nothing in flight (sa1_poll returned Z). One job at a time is
;             the mailbox's contract; a second call before the first ends
;             would overwrite the routine pointer under a running job
;   tail:     rts
sa1_call:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sa1_call"
    sta a:SA1_MB_ROUTINE
    stx a:SA1_MB_ARG
    lda a:SA1_MB_CALL
    inc a
    sta a:SA1_MB_CALL
    sep #$20
    .a8
    and #$0F
    ora #$80                    ; CCNT: IRQ to the SA-1 + the sequence's low
    sta a:$2200                 ;   nibble as the message (reset/wait stay 0)
    rep #$20
    .a16
    rts

; --- sa1_poll: has the last call finished? -----------------------------------
; CONTRACT sa1_poll
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      Z set when the SA-1 has finished the last sa1_call (the done
;             sequence caught up with the call sequence); Z clear while busy
;   clobbers: A, N, Z, C
;   tail:     rts
sa1_poll:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sa1_poll"
    lda a:SA1_MB_CALL
    cmp a:SA1_MB_DONE
    rts

; --- sa1_wait: block until the last call has finished ------------------------
; CONTRACT sa1_wait
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   clobbers: A, N, Z, C
;   assumes:  a call is in flight or already done. The loop reads I-RAM from
;             ROM-resident code, so every iteration can cost the SA-1 a wait
;             cycle on a shared-bus conflict — prefer sa1_poll from a frame
;             loop that blocks in WAI (docs/sa1.md §4)
;   tail:     rts
sa1_wait:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sa1_wait"
:   jsr sa1_poll
    bne :-
    rts

; --- sa1_cc1_open: start character conversion type 1 ------------------------
; CONTRACT sa1_cc1_open
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   in:       A = CDMA (bits 0-1 depth: 0 = 8bpp, 1 = 4bpp, 2 = 2bpp; bits
;             2-4 the bitmap width, 2^n tiles), X = the bitmap's BW-RAM
;             offset (an ES_B_*_OFS, aligned to one tile row of the bitmap),
;             Y = the I-RAM buffer's offset (an ES_I_*_OFS, aligned to two
;             tiles' bytes)
;   out:      the conversion running: until sa1_cc1_close, an S-CPU read of
;             BW-RAM at $40:X onward returns the bitmap as PLANAR TILES, in
;             tile order, row-major across the bitmap — point a GP-DMA there
;   clobbers: A, N, Z
;   assumes:  the SA-1 armed DCNT with sa1x_cc1_arm; the bitmap lies in the
;             first 64 KiB of BW-RAM (SDA's top byte is written 0); the
;             S-CPU touches no other BW-RAM until close
;   tail:     rts
sa1_cc1_open:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "sa1_cc1_open"
    sta a:$2231                 ; CDMA: depth + width
    stx a:$2232                 ; SDA lo, mid
    stz a:$2234                 ; SDA hi
    sty a:$2235                 ; DDA lo, mid — the mid write starts it
@ready:
    .a8
    lda a:$2300                 ; SFR bit 5: the first tile is in I-RAM
    and #$20
    beq @ready
    rts

; --- sa1_cc1_close: end character conversion type 1 -------------------------
; CONTRACT sa1_cc1_close
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   in:       A = the same CDMA value sa1_cc1_open was given
;   out:      the conversion terminated (BW-RAM reads are plain bytes again)
;             and the S-CPU-side conversion flag acknowledged
;   clobbers: A, N, Z
;   tail:     rts
sa1_cc1_close:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "sa1_cc1_close"
    ora #$80
    sta a:$2231                 ; CDMA bit 7: terminate
    lda #$20
    sta a:$2202                 ; SIC: acknowledge the conversion flag
    rts

; =============================================================================
; SA-1 side
; =============================================================================

; --- sa1_reset_handler: the SA-1's entry (CRV points here) ------------------
; WIDTH-RISK: a CPU coming out of reset — emulation mode, widths unknown to
; the assembler's tracking. Forces native A16/I16 before anything else.
sa1_reset_handler:
    sei
    clc
    xce
    rep #$30
    .a16
    .i16
    ; CIWP FIRST, and with a LONG store: a reset clears the SA-1's I-RAM
    ; write protection to "all protected", and DB is whatever the reset
    ; left. Until this store lands, a push to the I-RAM stack is silently
    ; dropped — so `pea`/`plb` would load DB from random power-on I-RAM, and
    ; every absolute store after it would go to a random bank (observed: a
    ; seed-dependent boot hang before the long store was added).
    sep #$20
    .a8
    lda #$FF
    sta f:$00222A               ; CIWP: the SA-1 may write all of I-RAM
    rep #$20
    .a16
    ldx #(ES_I_SA1_STACK + ES_I_SA1_STACK_SIZE - 1)
    txs
    SF_SET_DB 0
    sep #$20
    .a8
    lda #$80
    sta a:$2227                 ; CBWE: the SA-1 may write BW-RAM
    stz a:$2225                 ; BMAP: block 0 at $6000, plain (not bitmap)
    stz a:$223F                 ; BBF: the $60 bitmap view is 4 bits/pixel
    stz a:$2210                 ; TMC: H/V timer off
    stz a:$2230                 ; DCNT: no DMA
    lda #$F0
    sta a:$220B                 ; CIC: clear every SA-1-side flag
    lda #$80
    sta a:$220A                 ; CIE: IRQ from the S-CPU only
    ; ---- the boot record: values only this CPU can produce ----------------
    stz a:$2250                 ; MCNT: signed multiply
    rep #$20
    .a16
    lda #.loword(SA1_SIG_A)
    sta a:$2251                 ; MA
    lda #.loword(SA1_SIG_B)
    sta a:$2253                 ; MB — the $2254 write starts the op
    nop                         ; the result takes 5 SA-1 cycles: three
    nop                         ;   NOPs (6) before the first MR read
    nop
    lda a:$2306                 ; MR bits 0-15
    sta a:ES_I_SA1_SIG + 2
    lda a:$2308                 ; MR bits 16-31
    sta a:ES_I_SA1_SIG + 4
    lda #SA1_MAGIC
    sta a:ES_I_SA1_SIG + 0
    sep #$20
    .a8
    lda a:$2301                 ; CFR: the S-CPU's boot message nibble
    sta a:ES_I_SA1_SIG + 6
    lda #SA1_READY
    sta a:ES_I_SA1_SIG + 7      ; signed in — sa1_boot returns on this
    rep #$20
    .a16
    cli
@idle:
    .a16
    wai                         ; sleep until the S-CPU's IRQ
    bra @idle

; --- sa1_nmi_handler: nothing raises the SA-1's NMI in this engine ----------
sa1_nmi_handler:
    rti

; --- sa1_irq_handler: run the mailbox's routine, publish completion ---------
; WIDTH-RISK: interrupt entry on the SA-1. The idle loop arrives A16/I16, but
; the handler states its own widths and restores everything it pushed; the
; job runs inside it (I set: one job at a time). It never touches DP — the
; SA-1's D is whatever the last job left, and the job contract is "set your
; own D", because D=$0000 on the SA-1 IS I-RAM offset 0.
sa1_irq_handler:
    rep #$30
    .a16
    .i16
    pha
    phx
    phy
    phb
    phd
    SF_SET_DB 0
    sep #$20
    .a8
    lda #$80
    sta a:$220B                 ; CIC: acknowledge the S-CPU's IRQ
    rep #$20
    .a16
    lda a:SA1_MB_CALL
    pha                         ; the sequence this run will publish
    ldx a:SA1_MB_ARG
    per @back - 1               ; the job's rts lands on @back
    jmp (SA1_MB_ROUTINE)        ; bank $00: the pointer is read from I-RAM
@back:
    .a16
    .i16
    rep #$30                    ; the job's exit contract is A16/I16; force
    SF_SET_DB 0                 ;   it and DB anyway, so a sloppy job cannot
    pla                         ;   corrupt the publish
    sta a:SA1_MB_DONE           ; done: the S-CPU's sa1_poll now reads Z
    sep #$20
    .a8
    and #$0F
    sta a:$2209                 ; SCNT: the finished sequence's low nibble,
                                ;   readable at $2300 (no IRQ is raised)
    rep #$30
    .a16
    .i16
    pld
    plb
    ply
    plx
    pla
    rti

; --- sa1x_cc1_arm: put the SA-1 DMA unit in character-conversion type 1 ----
; CONTRACT sa1x_cc1_arm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      DCNT = enable + char conversion + type 1. From here the S-CPU
;             drives each conversion with sa1_cc1_open / sa1_cc1_close
;   clobbers: A, N, Z
;   assumes:  RUNS ON THE SA-1 (DCNT is an SA-1-side port). No normal DMA in
;             flight; normal DMA (sa1x_dma_rom_iram) rewrites DCNT
;   tail:     rts
sa1x_cc1_arm:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sa1x_cc1_arm"
    sep #$20
    .a8
    lda #$B0
    sta a:$2230                 ; DCNT: enable | char conv | type 1
    rep #$20
    .a16
    rts

; --- sa1x_dma_rom_iram: normal SA-1 DMA, cart ROM -> I-RAM (10.74 MHz) -----
; CONTRACT sa1x_dma_rom_iram
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       X = a 7-byte descriptor in bank $00: +0 source (24-bit ROM
;             address), +3 destination (an ES_I_*_OFS), +5 byte count
;   out:      the bytes copied, the DMA flag acknowledged, DCNT disabled
;   clobbers: A, N, Z
;   assumes:  RUNS ON THE SA-1. Blocks on CFR bit 5 (the SA-1 stalls on the
;             DMA anyway: same-device). Re-arm character conversion with
;             sa1x_cc1_arm afterwards if a conversion is expected
;   tail:     rts
sa1x_dma_rom_iram:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sa1x_dma_rom_iram"
    sep #$20
    .a8
    lda #$80
    sta a:$2230                 ; DCNT: enable, ROM -> I-RAM
    lda a:0, x
    sta a:$2232                 ; SDA lo
    lda a:1, x
    sta a:$2233                 ; SDA mid
    lda a:2, x
    sta a:$2234                 ; SDA hi
    rep #$20
    .a16
    lda a:5, x
    sta a:$2238                 ; DTC
    lda a:3, x
    sta a:$2235                 ; DDA lo, mid — the mid write starts it
    sep #$20
@busy:
    .a8
    lda a:$2301                 ; CFR bit 5: DMA finished
    and #$20
    beq @busy
    lda #$20
    sta a:$220B                 ; CIC: acknowledge
    stz a:$2230                 ; DCNT: off
    rep #$20
    .a16
    rts
