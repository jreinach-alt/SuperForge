; =============================================================================
; msu1_block.asm — the msu1 occupant's block read: the data port -> WRAM
; =============================================================================
; docs/104 §11. msu1_read is one byte a call; a game that loads levels, songs
; or meshes from the .msu file while it plays wants a CHUNK a frame, on the
; main thread, at a cost it can budget. This is a CPU copy on purpose: it
; holds no DMA channel, fires no GP-DMA (so the channel errata, docs/01, have
; nothing to say about it), an NMI or an IRQ may land anywhere inside it, and
; HDMA runs on beside it.
;
; A separate file, included after msu1.asm by the games that use it, so a
; game that composes only msu1.asm assembles byte for byte what it did.

; --- msu1_read_block: the next Y x 16 bytes of the data file to A:X -----------
; CONTRACT msu1_read_block
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = the destination bank (low byte), X = the destination
;             address in it, Y = the number of 16-byte rows (1..4096)
;   out:      Y x 16 bytes copied, in file order; X = the address after the
;             last one (it wraps to 0 at the end of a bank)
;   clobbers: A, X, Y, N, Z
;   assumes:  the chip present and a completed seek (msu1_seek, or
;             msu1_seek_start + msu1_data_ready answering ready) with no other
;             reader since: the file pointer is the chip's one shared cursor.
;             The block does not cross the end of the bank. Interrupt
;             handlers set their own DB (sm_nmi_core and gobj_irq do)
;   tail:     rts
msu1_read_block:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "msu1_read_block"
    phb
    sep #$20
    .a8
    pha
    plb                             ; DB = the destination bank
@row:
    .a8
    .repeat 16, RI
    lda f:$002001                   ; the port, by its long address: DB is
    sta a:RI, x                     ;   the destination's
    .endrepeat
    rep #$20
    .a16
    txa
    clc
    adc #16
    tax
    sep #$20
    .a8
    dey
    bne @row
    plb
    rep #$20
    .a16
    rts
