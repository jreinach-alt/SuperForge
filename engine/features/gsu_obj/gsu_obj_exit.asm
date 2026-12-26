; =============================================================================
; gsu_obj_exit.asm — leaving a gsu_obj scene: the GSU stopped, its IRQ quiet
; =============================================================================
; docs/notes/gsu.md §9. gsu_m7_demo is one scene and never leaves it. A game that
; switches from a gsu_obj scene to another must stop the job in flight, mask
; the GSU's STOP interrupt and read a latched one away: the cart holds the IRQ
; line until SFR's high byte is read, so a STOP left behind re-enters the next
; scene's IRQ handler for ever. Coming back is the scene's own enter
; (gobj_arm, then the sync job, then gobj_irq_on).
;
; A separate file, included after gsu_obj.asm by the games that use it, so the
; ROMs already proven on a console assemble byte for byte what they did.

; --- gobj_disarm: the GSU off, no STOP interrupt pending or possible ---------
; CONTRACT gobj_disarm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      GO = 0, RAN = 0 (the RAM is the 65816's), CFGR masks the IRQ, a
;             latched STOP flag read away, BUSY = READY = 0. A job that did
;             not STOP within the bound (65,536 polls; the longest legal job
;             is a few frames) is stopped by force
;   clobbers: A, X, N, Z
;   assumes:  scene exit (NMI masked). Runs with IRQs masked and restores the
;             caller's I flag: no STOP handler starts another job behind it
;   tail:     rts
gobj_disarm:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "gobj_disarm"
    php
    sei
    sep #$20
    .a8
    ldx #0
@wait:
    .a8
    lda a:$3030                     ; SFR low (reading it clears nothing)
    and #GOBJ_SFR_GO
    beq @stopped
    dex
    bne @wait
@stopped:
    .a8
    jsr gobj_halt_gsu               ; GO = 0, RAN = 0, BUSY = 0
    lda #GOBJ_CFGR_MASK
    sta a:$3037                     ; CFGR: the STOP interrupt masked
    lda a:$3031                     ; SFR high: the latched flag read away
    stz z:GOBJ_READY                ; no picture is owed to an NMI
    plp
    rep #$20
    .a16
    rts
