; =============================================================================
; blank_bands.asm — the forced-blank letterbox gate (docs/105)
; =============================================================================
; One indirect HDMA channel (mode 0, one byte a transfer) onto INIDISP. The
; table, in the bb_table WRAM claim:
;
;   [top    ][ptr -> bb_blank          ]   lines 0 .. top-1        forced blank
;   [n1     ][ptr -> SM_INIDISP_SHADOW ]   the picture, first half
;   [n2     ][ptr -> SM_INIDISP_SHADOW ]   the picture, second half
;   [127    ][ptr -> bb_blank          ]   the rest of the frame   forced blank
;   [0]                                    never reached inside a frame
;
; A non-repeat entry transfers ONCE, on its first line, and the PPU holds the
; value for the entry's count — so the gate costs four one-byte transfers a
; frame. The picture is two entries because one entry counts at most 127
; lines. The data bank (DASB) is $00 for both pointers: bb_blank is a ROM byte
; in bank $00 and the shadow is direct page (DP = $0000 template-wide).
;
; WHY THE SHADOW AND NOT A COPY. scene_mgr owns brightness (sm_display); the
; NMI commits its shadow to INIDISP and the fade ramps that shadow. Pointing
; the picture band at the shadow itself means every shown line carries the
; owner's live value on the frame it is written — a fade through the gate
; looks exactly like a fade without it — and this feature never holds a
; brightness of its own. The allocator admits the claim only because the
; owner consents to it (feature.toml).

BB_FORCED_BLANK = $80
BB_ENTRY_MAX    = 127                  ; a non-repeat entry's largest count
.assert ES_BB_TABLE_SIZE >= 13, error, "blank_bands: the table needs 13 bytes"

; --- bb_arm: build the table and arm the gate channel -----------------------
; CONTRACT bb_arm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = the top band's lines (1..127), X = the picture's lines
;             (2..224-top). The bottom band is the rest of the frame
;   out:      bb_table built; the gate channel's scene_mgr shadow slot
;             programmed (DMAP, BBAD, A1T/A1B, DASB, and A2A/NLTR seeded to
;             the table's start — the mil_band precedent: the NMI copies the
;             whole slot to $43x0-$43xA); the channel's HDMAEN shadow bit set
;   clobbers: A, X, Y, N, Z, C
;   assumes:  scene enter (forced blank, NMI masked), AFTER scene_mgr's
;             transition shadow clear
;   tail:     rts
bb_arm:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "bb_arm"
    ; ---- the counts: top, picture/2 rounded up, the rest of the picture ----
    sep #$20
    .a8
    sta f:ES_BB_TABLE_LONG + 0          ; top band (count < 128: non-repeat)
    rep #$20
    .a16
    txa
    inc a
    lsr a                               ; n1 = (picture + 1) / 2
    pha                                 ; WIDTH-RISK: pushed A16 (2 B),
    sep #$20                            ;   pulled A16 below — balanced
    .a8
    sta f:ES_BB_TABLE_LONG + 3
    rep #$20
    .a16
    txa
    sec
    sbc 1, s                            ; n2 = picture - n1
    sep #$20
    .a8
    sta f:ES_BB_TABLE_LONG + 6
    rep #$20
    .a16
    pla                                 ; drop n1 (A16: the 2 B pushed)
    sep #$20
    .a8
    lda #BB_ENTRY_MAX
    sta f:ES_BB_TABLE_LONG + 9          ; the bottom band, past line 224
    lda #0
    sta f:ES_BB_TABLE_LONG + 12         ; the terminator (never reached)
    rep #$20
    .a16
    ; ---- the pointers (16-bit, bank DASB = $00) -----------------------------
    lda #.loword(bb_blank)
    sta f:ES_BB_TABLE_LONG + 1
    sta f:ES_BB_TABLE_LONG + 10
    lda #SM_INIDISP_SHADOW
    sta f:ES_BB_TABLE_LONG + 4
    sta f:ES_BB_TABLE_LONG + 7
    ; ---- the channel's shadow slot (scene_mgr MVNs it to $43x0 each NMI) ----
    sep #$20
    .a8
    ldx #(ES_H_BB_GATE_CH * 16)
    lda #ES_H_BB_GATE_DMAP
    sta f:ES_SM_HDMA_LONG + 0, x        ; DMAP: indirect, mode 0
    lda #ES_H_BB_GATE_BBAD
    sta f:ES_SM_HDMA_LONG + 1, x        ; BBAD -> INIDISP
    lda #<ES_BB_TABLE
    sta f:ES_SM_HDMA_LONG + 2, x        ; A1T low
    sta f:ES_SM_HDMA_LONG + 8, x        ; A2A low = A1T (mil_band's seed)
    lda #>ES_BB_TABLE
    sta f:ES_SM_HDMA_LONG + 3, x        ; A1T high
    sta f:ES_SM_HDMA_LONG + 9, x        ; A2A high
    lda #ES_BB_TABLE_BANK
    sta f:ES_SM_HDMA_LONG + 4, x        ; A1B: the table's WRAM bank
    lda #^bb_blank
    sta f:ES_SM_HDMA_LONG + 7, x        ; DASB: the pointers' data bank
    lda #1
    sta f:ES_SM_HDMA_LONG + 10, x       ; NLTR: one line, then entry 0 loads
    lda z:ES_SM_NMI + 2
    ora #(1 << ES_H_BB_GATE_CH)
    sta z:ES_SM_NMI + 2                 ; HDMAEN shadow: the NMI enables it
    rep #$20
    .a16
    rts

.assert ^bb_blank = 0, error, "blank_bands: bb_blank must be in bank $00 (DASB is shared with the DP shadow)"
bb_blank:
    .byte BB_FORCED_BLANK
