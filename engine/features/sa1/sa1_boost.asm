; =============================================================================
; sa1_boost.asm — the SA-1 side of engine/features/boost (docs/notes/sa1_boost.md)
; =============================================================================
; Included by a BOOSTED rail only (SF_BOOST = 1), after sa1.asm: everything
; here RUNS ON THE SA-1. It lives in the sa1 feature because it is SA-1 port
; code (the $22xx window is open to no_literals per file of a feature that
; declares the board); the S-CPU half is engine/features/boost/boost.asm.

; --- sa1x_boost_enter: run a game routine under THE UPDATE CONTRACT ----------
; WIDTH-RISK: an IRQ job on the SA-1 that moves D (tcd) and DB (SF_SET_DB,
; pea/plb/plb: stack-balanced) and calls a game routine that may return in
; either width; `rep #$30` restores A16/I16 before the rts to the IRQ
; handler, which itself restores D and DB and forces its own widths.
; CONTRACT sa1x_boost_enter
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       from sa1_irq_handler (a sa1_call job); X = the routine, which
;             the mailbox argument word also holds
;   out:      the IRQ handler restores D and DB; the routine has run with D = the boost page in the SA-1's
;             I-RAM view and DB = the boost block's bank
;   clobbers: A, X, Y, D, DB
;   tail:     rts
sa1x_boost_enter:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sa1x_boost_enter"
    lda #SF_BOOST_PAGE_SA1      ; REG-LINT: ok — the boost page is I-RAM,
    tcd                         ;   never a port; the IRQ handler restores D
    SF_SET_DB SF_BOOST_DB       ; the block: BW-RAM
    ldx #0
    jsr (SA1_MB_ARG, x)         ; (abs,x) reads bank $00: the mailbox, I-RAM
    rep #$30
    .a16
    .i16
    rts

; --- sa1x_mul_q8: floor(v * k / 256) on the maths unit ----------------------
; CONTRACT sa1x_mul_q8 (boost.asm's bst_mul_q8 on a boosted build)
;   entry:    A16 I16
;   exit:     A16 I16
;   in:       any D and DB (the ports are reached LONG); A = v, signed 16-bit; X = k, 0..255
;   out:      A = bits 8-23 of the signed product v * k = floor(v * k / 256)
;   clobbers: N, Z. X and Y preserved
;   assumes:  MCNT = 0 (multiply), as sa1_reset_handler leaves it
;   tail:     rts
sa1x_mul_q8:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sa1x_mul_q8"
    sta f:$002251               ; MA (signed)
    txa
    sta f:$002253               ; MB — the $2254 write starts the multiply
    nop                         ; 5 SA-1 cycles to the product: the nop and
    lda f:$002307               ;   this load's 4 fetch cycles cover them.
    rts                         ;   MR bits 8-23
