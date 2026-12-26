; =============================================================================
; sffx_cockpit.asm - the chip's picture in a frame of the game's own, sent in one go
; =============================================================================
; docs/notes/sffx.md, section 4. sffx_view.asm with SFV_COCKPIT defined, and this file's upload
; in place of its three windows. A game:
;
;   SFV_COCKPIT = 8                 ; the bar's lines, 8 or 0: in main.asm, outside every
;   SFV_EARLY_GO = 1                ;   scope. And this one, 1 or 2 (sffx_view.asm)
;   sfv_arm with A, Y = the bank and address of the frame (tools/sffx/cockpit.py packs
;     it: tiles, map, 32 colours), in place of the font
;   in play: write map words into ES_SFV_TEXT (the frame's last two rows of 32, 64 bytes
;     apart), then ES_SFV_TEXTON = 1; not again before it is back to 0. They go up with
;     the next chain
;   what the bar says should be what the picture shows: a list is on screen two or three
;     pictures after it was built, and the picture on screen is ES_SFV_SHOWN - 1
;
; A frame that changes colour (a hit, an alarm) needs no upload of its own: words 0-31 of
; the palette a picture is sent with are the frame's.
;
; THE CHAIN. All the black there is lies in one piece: from the line after the bar (line
; 189 with a bar of 8), through VBlank, to line 36 of the next frame: 110 lines. One
; interrupt, four lines before it begins, sets the transfers up and then stays:
;
;   the black begins     forced blank; 93 tiles, to just behind line 225
;   the NMI              runs between two transfers: scene_mgr's work and a game's hook. It
;                        gives the screen back, so
;   behind the NMI       forced blank again; the rest of 256 tiles and the live rows, or the
;                        rest of 248, the palette and the flip; the screen back
;
; Tiles go on channel ES_H_SFV_BQ_CH, rows and palette on ES_H_SFV_BC_CH, set up before the
; black begins. Two chains make a picture: 256 tiles into the hidden buffer, then the 248 the
; buffers share.
;
; NO HDMA (sffx_view.asm, sfv_dark, says why). So nothing depends on where a transfer ends,
; line 0 is a line like the others, and VRAM takes every byte whenever it comes. A chain that
; ends late costs that frame the picture's first lines, black, and is counted; it is not
; sent again, for nothing is wrong with it.
;
; ES_SFV_DIAG says how close it is, at worst since sfv_start. SFV_D_END + 0: the line the
; second part started on. With an empty hook it is 227; what a game does in its hook moves it.
; SFV_D_END + 4: the line on which the last write was over. It should stay under SFV_TOP.
; sfv_verify reads a picture back.
.ifndef SFV_COCKPIT
.error "sffx_cockpit: define SFV_COCKPIT = 8 or 0 in main.asm, outside every scope"
.endif
.ifndef SFV_EARLY_GO
.error "sffx_cockpit: define SFV_EARLY_GO = 1 or 2 in main.asm, outside every scope"
.endif
.assert ::SFV_COCKPIT = 8 || ::SFV_COCKPIT = 0, error, "sffx_cockpit: a bar of 8 lines, or none"
.include "sffx_view.asm"

SFV_C_1   = 93                          ; tiles before the NMI
SFV_C_NMI = 246                         ; a NMI that is over later than this left no VBlank:
                                        ;   try again in the next frame
.assert SFV_V_BOTTOM + 1 + (SFV_C_1 * 64 + 162) / 163 <= 227 + (SFV_TOP - 36), error, "sffx_cockpit: part 1 leaves the NMI no time"

; WIDTH-RISK: A16 I16 in and out. Address and source run on from the last part
.macro SFV_FIRE bytes
    lda #(bytes)
    sta a:SFV_BQ_REGS + 5
    sep #$20
    .a8
    lda #(1 << ES_H_SFV_BQ_CH)
    sta a:$420B
    rep #$20
    .a16
    lda a:SFV_BQ_REGS + 5               ; what is left: 0
.endmacro

; --- sfv_chain: half a picture, if there is one, and the live rows ------------------------
; CONTRACT sfv_chain
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the half is up, or will be tried again; the line is one of the next frame's,
;             unless there was nothing to send
;   clobbers: A, X, Y, N, Z, C
;   assumes:  the band's interrupt, on a line from SFV_V_PRE on; no DMA under way
;   tail:     rts
sfv_chain:
    .a16
    .i16
    ldx z:ES_SFV_PHASE
    bpl @half
    lda z:ES_SFV_LIVE
    beq @rows
    lda z:ES_SFV_SHOWN
    cmp z:ES_SFV_DONE                   ; is there one that has not been shown?
    bne :+
@rows:                                  ; no picture: the live rows alone
    .a16
    lda z:ES_SFV_TEXTON
    beq @rts
    jsr sfv_rows_arm
    jsr sfv_black
    jsr sfv_dark
    jsr sfv_rows_go
    jmp sfv_lit
@rts:
    .a16
    rts
:   ldx #0
    stx z:ES_SFV_PHASE
@half:
    .a16
    jsr sfv_half
    jmp sfv_lit

; one of the two. Leaves the screen blank, or on. A16 I16 DB=0. Clobbers A, X, Y
sfv_half:
    .a16
    .i16
    ; ---- ready before the black begins -------------------------------------------------
    jsr sfv_source                      ; A = its address, Y = its bank, X = buffer x 2
    ldx z:ES_SFV_PHASE
    beq :+
    clc
    adc #(SFV_X_TILES * 64)
:   sta a:SFV_BQ_REGS + 2
    lda #ES_V_SFV_CHR_Z
    cpx #0
    bne :+
    lda z:ES_SFV_SHOWN
    and #1
    asl a
    tax
    lda f:sfv_excl_tab, x
:   sta a:$2116
    sep #$20
    .a8
    tya
    sta a:SFV_BQ_REGS + 4
    lda #$80
    sta a:$2115
    lda #ES_H_SFV_BQ_DMAP
    sta a:SFV_BQ_REGS + 0
    lda #ES_H_SFV_BQ_BBAD
    sta a:SFV_BQ_REGS + 1
    rep #$20
    .a16
    lda z:ES_SFV_PHASE
    beq :+
    jsr sfv_pal_arm
    bra :++
:   jsr sfv_rows_arm
:   jsr sfv_black
    jsr sfv_dark
.ifdef SFV_SIM_IRQ
    lda #::SFV_SIM_IRQ
    jsr sfv_jitter
.endif
    lda z:ES_SFV_PHASE
    beq :+
    sep #$20
    .a8
    lda #SFV_TM_NONE                    ; the shared tiles: nothing on screen until a
    sta a:$212C                         ;   good flip
    rep #$20
    .a16
:   SFV_FIRE SFV_C_1 * 64
    bne @failed
    ; ---- the NMI. An interrupted count can only be an old one: it is asked for again ----
:   jsr sfv_vcount
    cmp #SFV_V_BOTTOM
    bcc @again                          ; line 0 is past
    cmp #226
    bcc :-
    cmp f:ES_SFV_DIAG_LONG + SFV_D_END
    bcc :+
    sta f:ES_SFV_DIAG_LONG + SFV_D_END
:   cmp #SFV_C_NMI
    bcs @again
    jsr sfv_dark                        ; the NMI has given the screen back
.ifdef SFV_LATE_SIM
    jsr sfv_late_sim
.endif
    lda z:ES_SFV_PHASE
    bne @shared
    SFV_FIRE (SFV_X_TILES - SFV_C_1) * 64
    bne @failed
    lda z:ES_SFV_TEXTON
    beq :+
    jsr sfv_rows_go
:   lda #2
    sta z:ES_SFV_PHASE
    sta z:ES_SFV_WIN
    jsr sfv_vcount
    jsr sfv_note_end
    bcc :+
    ldx #SFV_D_LATE                     ; whole, and the screen was blank: see above
    jmp sfv_count
:   rts
@failed:                                ; a transfer that did not move all of it
    .a16
    ldx #SFV_D_FAILS
    jsr sfv_count
@again:
    .a16
    jmp sfv_again
@shared:
    .a16
    SFV_FIRE (SFV_Z_TILES - SFV_C_1) * 64
    bne @failed
    lda #2                              ; sfv_note_end: the top's line
    sta z:ES_SFV_WIN
    sep #$20
    .a8
    stz a:$2121
    lda #(1 << ES_H_SFV_BC_CH)
    sta a:$420B
    rep #$20
    .a16
    jmp sfv_flipped

; wait for the first black line. In: up to four lines before it. A16 I16. Clobbers A
sfv_black:
    .a16
    .i16
:   jsr sfv_vcount
    cmp #SFV_V_BOTTOM
    bcc :-
    rts

; the palette, behind the picture's tiles, set up before the black. A16 I16. Clobbers A, X, Y
sfv_pal_arm:
    .a16
    .i16
    jsr sfv_source
    clc
    adc #SFV_PIX_BYTES
    sta a:SFV_BC_REGS + 2
    lda #SFV_PAL_BYTES
    sta a:SFV_BC_REGS + 5
    sep #$20
    .a8
    tya
    sta a:SFV_BC_REGS + 4
    lda #ES_H_SFV_BC_DMAP
    sta a:SFV_BC_REGS + 0
    lda #ES_H_SFV_BC_BBAD
    sta a:SFV_BC_REGS + 1
    rep #$20
    .a16
    rts

; the frame's two live rows: set up before the black, sent in it. A16 I16. Clobbers A
sfv_rows_arm:
    .a16
    .i16
    lda #.loword(ES_SFV_TEXT)
    sta a:SFV_BC_REGS + 2
    lda #SFV_HUD_BYTES
    sta a:SFV_BC_REGS + 5
    sep #$20
    .a8
    lda #ES_SFV_TEXT_BANK
    sta a:SFV_BC_REGS + 4
    lda #ES_H_SFV_BQ_DMAP               ; the tiles' way of writing, on the other channel
    sta a:SFV_BC_REGS + 0
    lda #ES_H_SFV_BQ_BBAD
    sta a:SFV_BC_REGS + 1
    lda #$80
    sta a:$2115
    rep #$20
    .a16
    rts
; ...in forced blank. They are off the list once they have got through
sfv_rows_go:
    .a16
    .i16
    lda #(ES_V_SFV_MAP_TEXT + (SFV_ROW0 + SFV_HUD_FIRST) * 32)
    sta a:$2116
    sep #$20
    .a8
    lda #(1 << ES_H_SFV_BC_CH)
    sta a:$420B
    rep #$20
    .a16
    lda a:SFV_BC_REGS + 5
    bne :+
    stz z:ES_SFV_TEXTON
:   rts

; --- sfv_verify: is the picture on screen the one the chip drew? --------------------------
; Reads the 504 tiles and the palette back out of VRAM and CGRAM and compares them with the
; frame store. No guard and no counter can see a byte the console dropped; this does. For a
; result page: ask at scene exit, before sfv_disarm. About a third of a second.
; CONTRACT sfv_verify
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      A = words that differ, 0: none; $FFFF: cannot say (nothing shown yet, or a
;             newer picture was begun)
;   clobbers: A, X, Y, N, Z, C
;   assumes:  scene exit (forced blank, NMI and IRQ masked), and that no list was
;             submitted for the last six display frames (a fade out is longer)
;   tail:     rts
sfv_verify:
    .a16
    .i16
    lda z:ES_SFV_SHOWN
    beq @cannot
    cmp z:ES_SFV_GO
    bne @cannot
    lda z:ES_SFV_PHASE
    bpl @cannot
    stz z:ES_SFV_WIN
    dec z:ES_SFV_SHOWN                  ; (sfv_source names the next one's)
    jsr sfv_source
    inc z:ES_SFV_SHOWN
    sta z:ES_SFX_PTR
    sty z:ES_SFX_PTR + 2
    sep #$20
    .a8
    lda #$80
    sta a:$2115
    rep #$20
    .a16
.ifdef SFV_SIM_DIRT                     ; a test build: one wrong word
    lda #(ES_V_SFV_CHR_Z + 32)
    sta a:$2116
    lda #$5AA5
    sta a:$2118
.endif
    lda f:sfv_excl_tab, x
    ldx #(SFV_X_TILES * 32)
    ldy #0
    jsr @words
    lda #ES_V_SFV_CHR_Z
    ldx #(SFV_Z_TILES * 32)
    jsr @words
    ; ---- the palette lies behind them ---------------------------------------------------
    ldx #SFV_PAL_BYTES
    sep #$20
    .a8
    stz a:$2121
@colour:
    .a8
    lda a:$213B
    xba
    lda a:$213B
    and #$7F                            ; (bit 7 is the bus's)
    xba
    rep #$20
    .a16
    cmp [ES_SFX_PTR], y
    beq :+
    inc z:ES_SFV_WIN
:   sep #$20
    .a8
    iny
    iny
    dex
    dex
    bne @colour
    rep #$20
    .a16
    lda z:ES_SFV_WIN
    rts
@cannot:
    .a16
    lda #$FFFF
    rts
@words:                                 ; X words from VRAM word A, the store from Y on
    .a16
    sta a:$2116
    lda a:$2139                         ; the first read is the one before
:   lda a:$2139
    cmp [ES_SFX_PTR], y
    beq :+
    inc z:ES_SFV_WIN
:   iny
    iny
    dex
    bne :--
    rts

.if .defined(SFV_SIM_IRQ) .or .defined(SFV_SIM_NMI)
; Test builds only.
; CONTRACT sfv_jitter
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = 2^n - 1
;   out:      up to A rounds of nothing (38 are a line), another number each time
;   clobbers: A, X, N, Z, C
;   tail:     rts
sfv_jitter:
    .a16
    .i16
    pha                                 ; WIDTH-RISK: A16 push, pulled below
    lda f:ES_SM_FRAME_LONG
    sta z:ES_SFV_WIN
    asl a
    asl a
    adc z:ES_SFV_WIN
    asl a
    asl a
    asl a
    adc z:ES_SFV_WIN                    ; x 41: no pattern with the picture's two frames
    and 1, s
    tax
    inx
:   dex
    bne :-
    pla
    lda #2
    sta z:ES_SFV_WIN
    rts
.endif
