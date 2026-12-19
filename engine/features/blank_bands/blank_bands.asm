; =============================================================================
; blank_bands.asm — the forced-blank letterbox gate (docs/105)
; =============================================================================
; One indirect HDMA channel, TRANSFER PATTERN 1 (two bytes a transfer), from
; BBAD $FF: each transfer writes $21FF (a B-bus address with no register:
; the byte goes nowhere) and then $2100 (INIDISP). The table, in the
; bb_table WRAM claim:
;
;   [top    ][ptr -> bb_blank            ]   lines 0 .. top-1      forced blank
;   [n1     ][ptr -> SM_INIDISP_PAIR     ]   the picture, first half ([v, v])
;   [n2     ][ptr -> SM_INIDISP_PAIR     ]   the picture, second half ([v, v])
;   [127    ][ptr -> bb_blank            ]   the rest of the frame forced blank
;   [0]                                      never reached inside a frame
;
; WHY BBAD $FF AND PATTERN 1 — THE S-CPU-A ERRATUM (audit-1 F1). On the
; 5A22-02 ("S-CPU-A": fullsnes lists it on its 1991 and 1992 boards), "a recent HDMA
; transfer to/from INIDISP (Meaning that BBADn is set to zero $00) can make
; a DMA transfer fail. Nothing will happen and the DMA size registers
; (DASnL, DASnH) will be unchanged". The published workaround: "Set BBADn to
; $ff instead, and set the transfer pattern to 1. This will cause HDMA to
; write to $21ff (nothing) and then $2100 (INIDISP). Both bytes should be
; set to the same value to prevent the INIDISP early read bug." (SNESdev
; wiki, "Errata", fetched 2026-12-17.) S-CPU, S-CPU-B and 1-CHIP consoles
; are not affected; the shape costs them nothing. msu1_fmv2 still checks
; every band transfer's DAS afterwards (belt and braces, docs/105 §9).
;
; THE TWO BYTES, EQUAL IN EVERY ENTRY (rem-2, the F1 residual). Band entries
; point at bb_blank: two equal ROM bytes. Picture entries point at
; SM_INIDISP_PAIR = ES_SM_GATE_PAIR, two DP bytes scene_mgr writes [v, v] in
; the same breath as its commit of v to INIDISP (sm_nmi_core; the allocator
; places the pair only when a composition gates INIDISP). Equal bytes are
; the workaround's own countermeasure for a second, PPU-side glitch on every
; console revision: the PPU "erroneously latches the data-bus too early
; during a write to INIDISP" (undisbeliever's INIDISP page), so the byte the
; $21FF write left on the bus is what INIDISP holds for about a dot. With
; [v, v] that byte IS v. (Until rem-2 the pair was (nmi_ready, shadow),
; which let INIDISP read $00/$01 for that dot at lines 40 and 112.)
;
; BAND VALUE $8F, not $80 (audit-1 F12). The Errata: brightness change is
; "not instant ... on a 1-chip SNES it may be a gradual fade that takes 72
; pixels or more", and recommends forcing blank with "$8F (or $80 ORed with
; whatever the desired brightness is)". At full brightness the picture's
; first line then starts at the level the band already carried. (During a
; fade the picture's level differs from 15 and the ramp can show, as it
; would in any fade.)
;
; A non-repeat entry transfers ONCE, on its first line, and the PPU holds the
; value for the entry's count — so the gate costs four two-byte transfers a
; frame. The picture is two entries because one entry counts at most 127
; lines. The data bank (DASB) is $00 for both pointers: bb_blank is a ROM
; word in bank $00 and the pair is direct page (DP = $0000 template-wide).
;
; WHY THE OWNER'S PAIR AND NOT A COPY OF OUR OWN. scene_mgr owns brightness
; (sm_display); the NMI commits its shadow to INIDISP and the fade ramps
; that shadow. The pair is written BY THE OWNER at the commit, so every
; shown line carries exactly the value committed to INIDISP that VBlank — a
; fade through the gate looks exactly like a fade without it — and this
; feature never holds or writes a brightness of its own. The allocator
; admits the claim only because the owner consents to it (feature.toml).

BB_FORCED_BLANK = $8F                  ; forced blank, brightness 15 (F12)
BB_ENTRY_MAX    = 127                  ; a non-repeat entry's largest count
.assert ES_BB_TABLE_SIZE >= 13, error, "blank_bands: the table needs 13 bytes"
; the workaround's shape, from the DECLARATION (feature.toml): BBAD $FF,
; indirect, transfer pattern 1
.assert ES_H_BB_GATE_BBAD = $FF, error, "blank_bands: the gate must start at $21FF (S-CPU-A erratum)"
.assert ES_H_BB_GATE_DMAP = $41, error, "blank_bands: the gate must be indirect, transfer pattern 1"
; the pair the picture entries point at: scene_mgr's [v, v] (the allocator
; places it whenever a gate like this one is composed)
.ifndef SM_INIDISP_PAIR
    .error "blank_bands: no ES_SM_GATE_PAIR - the allocator places it for an INIDISP gate (docs/105 §3)"
.endif

; --- bb_arm: build the table and arm the gate channel -----------------------
; CONTRACT bb_arm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = the top band's lines (1..127), X = the picture's lines
;             (2..224-top). The bottom band is the rest of the frame
;   out:      bb_table built; the gate channel's scene_mgr shadow slot
;             programmed (DMAP, BBAD, A1T/A1B, DASB, and A2A/NLTR seeded to
;             the table's start — the mil_band precedent, harmless when the
;             NMI core re-arms only bytes 0-7 of each HDMA channel
;             (ES_SM_HDMA_REARM_BYTES): HDMA's line-0 init reloads A2A and
;             NLTR itself); the channel's HDMAEN shadow bit set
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
    ; ---- the pointers (16-bit, bank DASB = $00), two bytes each ------------
    lda #.loword(bb_blank)
    sta f:ES_BB_TABLE_LONG + 1
    sta f:ES_BB_TABLE_LONG + 10
    lda #SM_INIDISP_PAIR
    sta f:ES_BB_TABLE_LONG + 4
    sta f:ES_BB_TABLE_LONG + 7
    ; ---- the channel's shadow slot (scene_mgr re-arms $43x0 from it, NMI) ----
    sep #$20
    .a8
    ldx #(ES_H_BB_GATE_CH * 16)
    lda #ES_H_BB_GATE_DMAP
    sta f:ES_SM_HDMA_LONG + 0, x        ; DMAP: indirect, pattern 1
    lda #ES_H_BB_GATE_BBAD
    sta f:ES_SM_HDMA_LONG + 1, x        ; BBAD $FF: $21FF, then INIDISP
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

.assert ^bb_blank = 0, error, "blank_bands: bb_blank must be in bank $00 (DASB is shared with the DP pair)"
bb_blank:                               ; $21FF's byte, then INIDISP's: EQUAL
    .byte BB_FORCED_BLANK, BB_FORCED_BLANK
