; =============================================================================
; sffx_view.asm - the chip's pictures through the film player's windows
; =============================================================================
; docs/notes/sffx.md. The schedule, the VRAM layout and the guards are msu1_fmv2's
; (docs/105 has the measurements); its header says why each is as it is. What is
; different: the source is a frame store in cart RAM, so a window that failed is
; answered by uploading the SAME picture again; there is no clock to keep, so a
; picture the chip finishes late is shown late; and the chip is polled and
; started from the same interrupts.
;
;   content lines   0- 39   top band      IRQ line 1     windows 2 and 5
;   content lines  40-183   the picture
;   content lines 184-223   bottom band   IRQ line 185   windows 0 and 3
;   VBlank                                NMI hook       windows 1 and 4
;
;   window   0      1      2      3      4       5
;   bytes    5,632  5,120  5,632  5,632  5,120   5,120 + palette 512 + the flip
;   into     the hidden buffer's own 344 tiles   the 160 shared tiles
;
; A SCENE: sfv_arm at enter, sfv_start and the band IRQ from its tick, then every
; tick: sfv_can_build -> build the list (frame store A) -> sfv_submit; sfv_stop
; and sfv_disarm to leave. The ROM's IRQ vector goes to sfv_irq and its NMI hook
; calls sfv_nmi.

; With sffx_cockpit the game has said SFV_COCKPIT = 8 or 0: the lines of a bar of its own
; tiles right under the picture. The picture's upload is then one chain of transfers and
; not three windows (sffx_cockpit.asm), and the letterbox is a little smaller.
SFV_H_TILES    = 18
.ifdef SFV_COCKPIT
SFV_BAR        = ::SFV_COCKPIT
SFV_TOP        = 40 - SFV_BAR / 2
SFV_X_TILES    = 256                           ; tiles a buffer has of its own
.else
SFV_BAR        = 0
SFV_TOP        = 40
SFV_X_TILES    = 344
.endif
SFV_W_TILES    = 28
SFV_TILES      = SFV_W_TILES * SFV_H_TILES     ; 504
SFV_LINES      = SFV_H_TILES * 8
SFV_LIT        = SFV_LINES + SFV_BAR
SFV_ROW0       = 5                             ; the picture's first map row
SFV_COL0       = 2
SFV_VOFS       = SFV_ROW0 * 8 - SFV_TOP - 1    ; that row on content line SFV_TOP
SFV_WB         = 88 * 64                       ; 5,632
SFV_WV         = 80 * 64                       ; 5,120
SFV_WT         = 88 * 64                       ; 5,632
SFV_PAL_BYTES  = 2 << 8
SFV_Z_TILES    = SFV_TILES - SFV_X_TILES       ; 160: those the two share
SFV_BLANK      = SFV_Z_TILES
SFV_PIX_BYTES  = SFV_TILES * 64                ; the palette follows the tiles
SFV_MAP_CELLS  = 32 * 32
SFV_V_BOTTOM   = SFV_TOP + SFV_LIT + 1         ; 185
SFV_V_TOP      = 1
SFV_V_SPLIT    = 112
SFV_DL_BOTTOM  = 225                           ; VBlank takes writes too
SFV_DL_TOP     = SFV_TOP
SFV_TM_PICTURE = $03                           ; BG1 the picture, BG2 the text
.ifdef SFV_COCKPIT
SFV_TM_NONE    = $02                           ; no picture: the frame stays
.endif
; TICK: ok -- a bound on waiting and the upload's own two display frames; a PAL
; console shows 25 pictures a second by design (docs/notes/sffx.md)
SFV_MAX_WAIT   = 8                             ; display frames a job may take
SFV_PER        = 2                             ; TICK: ok -- display frames a picture

; TWO CHOICES A GAME MAKES, by a symbol before it includes this file; without them
; not a byte here changes (docs/notes/sffx.md, section 4):
;   SFV_EARLY_GO = 1 or 2  the chip gets its next list as soon as it has finished and
;                          the frame store is free: five more looks at it, in
;                          mid-picture. The value says when the game builds a list:
;                          1 a display frame ahead of its GO (5 frames from pad to
;                          screen, as without the option), 2 just before it (4; the
;                          time the game takes for its step is then the chip's loss)
;   SFV_COUNT_LOST = addr  a picture that lost triangles (errors 3, 4, 5) is counted
;                          in the word at this long address and the flight goes on;
;                          without it ES_SFV_PROB says SFV_BAD_ERROR
SFV_V_LOOK     = 64                            ; the first look, the step to the next...
SFV_LOOK_STEP  = 24
.ifdef SFV_COCKPIT
SFV_V_PRE      = SFV_V_BOTTOM - 4              ; the chain's interrupt comes before the black
.else
SFV_V_PRE      = SFV_V_BOTTOM
.endif
SFV_LOOK_LAST  = SFV_V_PRE - 13                ; ...and no look after this line

; the text font, behind buffer Y's tiles (4bpp tiles from its character base)
SFV_FONT       = ES_V_SFV_CHR_Y + SFV_X_TILES * 32
SFV_FONT_TILE  = SFV_X_TILES * 2               ; " " ; then ASCII to "_"
SFV_CLEAR_TILE = SFV_FONT_TILE + 64
SFV_T_ATTR     = 1 << 13                       ; priority, palette row 0
SFV_TEXT_AT    = ES_V_SFV_MAP_TEXT + SFV_ROW0 * 32
.ifdef SFV_COCKPIT
; the frame's own tiles lie where the font does; its map starts at the picture's first
; row. Its last two rows are live: ES_SFV_TEXT holds them, ES_SFV_TEXTON sends them
SFV_HUD_ROWS   = SFV_H_TILES + (SFV_BAR + 7) / 8
SFV_HUD_FIRST  = SFV_HUD_ROWS - 2              ; the first live one
SFV_HUD_BYTES  = 2 * 64
SFV_HUD_COLOURS = 32                           ; CGRAM words 0-31 are the frame's
.assert ES_SFV_TEXT_SIZE >= SFV_HUD_BYTES, error, "sffx_view: SFV_COCKPIT needs sffx_cockpit, not sffx_view"
.endif

SFV_BAD_WAIT   = 1                             ; ES_SFV_PROB: no answer in time
SFV_BAD_ERROR  = 2                             ;   the chip reported an error
SFV_BAD_LIST   = 3                             ;   a list did not fit its area

; ES_SFV_DIAG (words)
SFV_D_END      = 0                             ; +0/+2/+4 latest end line by type
SFV_D_LATE     = 6                             ; windows skipped or past the line
SFV_D_FAILS    = 8                             ; transfers that came back short
SFV_D_SLOW     = 10                            ; pictures up longer than SFV_PER
SFV_D_CLOCKS   = 12                            ; the last job, clocks / 1,024
SFV_D_WORST    = 14                            ; the dearest since sfv_start
SFV_D_ERROR    = 16                            ; the chip's last error code
SFV_D_FLIPAT   = 18                            ; ES_SM_FRAME at the last flip
; TICK: ok -- the rate counter runs on the console's own 60 or 50 (SFV_D_HZ)
SFV_D_RATE     = 20                            ; flips in the last second
SFV_D_RCOUNT   = 22                            ; ...in this one
SFV_D_RLEFT    = 24                            ; TICK: ok -- frames left of it, as SFV_D_RATE
SFV_D_HZ       = 26                            ; 60 or 50
SFV_DIAG_BYTES = 28

.assert ES_SFV_DIAG_SIZE >= SFV_DIAG_BYTES, error, "sffx_view: diag claim size"
.assert ES_X_SFX_FRAMES_BUF_BYTES >= SFV_PIX_BYTES + SFV_PAL_BYTES, error, "sffx_view: a picture fits a frame store"
.ifndef SFV_COCKPIT
.assert SFV_WB + SFV_WT + SFV_PAL_BYTES + 64 = 11840, error, "sffx_view: band bytes drifted from feature.toml"
.endif
.ifdef SFV_EARLY_GO
; (:: - a plain reference in here would make a symbol of this scope, and every later
; .ifdef would then say no)
.assert ::SFV_EARLY_GO = 1 || ::SFV_EARLY_GO = 2, error, "sffx_view: SFV_EARLY_GO is 1 or 2"
.endif
.assert ES_C_SFV_PAL = 0, error, "sffx_view: an 8bpp BG reads CGRAM from word 0"
.assert ES_V_SFV_CHR_Z > ES_V_SFV_CHR_X && ES_V_SFV_CHR_Z > ES_V_SFV_CHR_Y, error, "sffx_view: chr_z below a buffer"
.assert (ES_V_SFV_CHR_Z - ES_V_SFV_CHR_X) / 32 + SFV_BLANK < 1024, error, "sffx_view: chr_z out of reach"
.assert (ES_V_SFV_CHR_Z - ES_V_SFV_CHR_Y) / 32 + SFV_BLANK < 1024, error, "sffx_view: chr_z out of reach"
.ifndef SFV_COCKPIT
.assert ((ES_SM_REARM_MASK >> ES_H_SFV_VQ_CH) & 1) = 0, error, "sffx_view: sfv_vq is in the NMI re-arm mask"
.endif

SFV_BQ_REGS = $4300 + ES_H_SFV_BQ_CH * 16
SFV_BC_REGS = $4300 + ES_H_SFV_BC_CH * 16
.ifndef SFV_COCKPIT
SFV_VQ_REGS = $4300 + ES_H_SFV_VQ_CH * 16
.endif

; the last line a top-band step can start on and still end before the picture
.define SFV_VLATE(nbytes) (SFV_DL_TOP + 1 - ((nbytes) + ES_BAND_BYTES_PER_LINE - 1) / ES_BAND_BYTES_PER_LINE)

; ---- tables: by buffer (0, 2), by window (x 2) ---------------------------------
sfv_sc_tab:   .word ES_V_SFV_MAP_A_SC_BASE, ES_V_SFV_MAP_B_SC_BASE
sfv_nba_tab:  .word ES_V_SFV_CHR_X_NBA | (ES_V_SFV_CHR_Y_NBA << 4)
              .word ES_V_SFV_CHR_Y_NBA | (ES_V_SFV_CHR_Y_NBA << 4)
sfv_excl_tab: .word ES_V_SFV_CHR_X, ES_V_SFV_CHR_Y
sfv_map_tab:  .word ES_V_SFV_MAP_A, ES_V_SFV_MAP_B
sfv_zoff_tab: .word (ES_V_SFV_CHR_Z - ES_V_SFV_CHR_X) / 32
              .word (ES_V_SFV_CHR_Z - ES_V_SFV_CHR_Y) / 32
sfv_src_tab:  .word .loword(ES_X_SFX_FRAMES_LONG)
              .word .loword(ES_X_SFX_FRAMES_LONG + ES_X_SFX_FRAMES_BUF_BYTES)
sfv_bank_tab: .word ^ES_X_SFX_FRAMES_LONG
              .word ^(ES_X_SFX_FRAMES_LONG + ES_X_SFX_FRAMES_BUF_BYTES)

.ifndef SFV_COCKPIT
sfv_w_type:   .word 0, 1, 2, 0, 1, 2
sfv_w_to:     .word 0, SFV_WB / 2, (SFV_WB + SFV_WV) / 2, (SFV_WB + SFV_WV + SFV_WT) / 2
              .word 0, SFV_WV / 2
sfv_w_from:   .word 0, SFV_WB, SFV_WB + SFV_WV, SFV_WB + SFV_WV + SFV_WT
              .word SFV_X_TILES * 64, SFV_X_TILES * 64 + SFV_WV
sfv_w_len:    .word SFV_WB, SFV_WV, SFV_WT, SFV_WB, SFV_WV, SFV_WV
sfv_w_vlate:  .word 0, 0, SFV_VLATE(SFV_WT), 0, 0, SFV_VLATE(SFV_WV + SFV_PAL_BYTES)
SFV_W_SHARED  = 4 * 2                          ; from this window on: chr_z
SFV_W_END     = 6 * 2
.endif

; --- sfv_vcount: A = the V counter now. A16 in and out ----------------------------
; CONTRACT sfv_vcount
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      A = the V counter, latched now
;   clobbers: A, N, Z
;   assumes:  WRIO bit 7 is 1 (sfv_arm)
;   tail:     rts
sfv_vcount:
    .a16
    .i16
    sep #$20
    .a8
    lda a:$2137
    lda a:$213F                     ; reset the read toggles
    lda a:$213D
    xba
    lda a:$213D
    and #1
    xba
    rep #$20
    .a16
    rts

; --- sfv_count: one more in diag word X ---------------------------------------------
; CONTRACT sfv_count
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       X = SFV_D_*
;   out:      the word counted up
;   clobbers: A, N, Z
;   tail:     rts
sfv_count:
    .a16
    .i16
    lda f:ES_SFV_DIAG_LONG, x
    inc a
    sta f:ES_SFV_DIAG_LONG, x
    rts

.ifndef SFV_COCKPIT
; --- sfv_window: one window of the upload, when it is this type's turn ----------------
; In: A = the type (0 bottom, 1 VBlank, 2 top). A16 I16 DB=0, in and out.
; Clobbers A, X, Y.
sfv_window:
    .a16
    .i16
    sta z:ES_SFV_WIN
    ldx z:ES_SFV_PHASE
    bpl @turn
    cmp #0                          ; a picture's upload starts in the bottom band
    bne @no
    lda z:ES_SFV_LIVE
    beq @no
    lda z:ES_SFV_SHOWN
    cmp z:ES_SFV_DONE               ; is there one that has not been shown?
    beq @no
    ldx #0
    stx z:ES_SFV_PHASE
@turn:
    .a16
    lda f:sfv_w_type, x
    cmp z:ES_SFV_WIN
    beq @mine
@no:
    .a16
    rts
@mine:
    .a16
    cmp #2                          ; the top band: too late to finish?
    bne @go
    jsr sfv_vcount
    cmp f:sfv_w_vlate, x
    bcc @go
    jmp sfv_again
@go:
    .a16
    ; ---- the destination: this buffer's own tiles, or the shared ones ----------
    cpx #SFV_W_SHARED
    bcs @shared
    lda f:sfv_w_to, x
    pha                             ; WIDTH-RISK: A16 pushes, A16 pulls
    lda z:ES_SFV_SHOWN
    and #1
    asl a
    tax
    pla
    clc
    adc f:sfv_excl_tab, x
    bra @to
@shared:
    .a16
    sep #$20
    .a8
    stz a:$212C                     ; nothing on screen until a good flip
    rep #$20
    .a16
    lda f:sfv_w_to, x
    clc
    adc #ES_V_SFV_CHR_Z
@to:
    .a16
    sta a:$2116                     ; VMADD
    ; ---- the source: frame store (picture AND 1) -------------------------------
    jsr sfv_source                  ; A = its address, Y = its bank
    ldx z:ES_SFV_PHASE
    clc
    adc f:sfv_w_from, x
    pha
    lda f:sfv_w_len, x
    tax                             ; X = bytes
    pla                             ; A = address, Y = bank
    pei (ES_SFV_PHASE)
    inc z:ES_SFV_PHASE              ; before the transfer: an NMI that lands on
    inc z:ES_SFV_PHASE              ;   a late one finds its own window current
    phx                             ; WIDTH-RISK: I16 push, pulled below
    ldx z:ES_SFV_WIN
    cpx #1
    beq @vbl
    plx
    sta a:SFV_BQ_REGS + 2
    stx a:SFV_BQ_REGS + 5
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
    lda #(1 << ES_H_SFV_BQ_CH)
    sta a:$420B
    rep #$20
    .a16
    lda a:SFV_BQ_REGS + 5           ; DAS left: 0 = the whole of it moved
    bra @moved
@vbl:
    .a16
    plx
    sta a:SFV_VQ_REGS + 2
    stx a:SFV_VQ_REGS + 5
    sep #$20
    .a8
    tya
    sta a:SFV_VQ_REGS + 4
    lda #$80
    sta a:$2115
    lda #ES_H_SFV_VQ_DMAP
    sta a:SFV_VQ_REGS + 0
    lda #ES_H_SFV_VQ_BBAD
    sta a:SFV_VQ_REGS + 1
    lda #(1 << ES_H_SFV_VQ_CH)
    sta a:$420B
    rep #$20
    .a16
    lda a:SFV_VQ_REGS + 5
@moved:
    .a16
    plx                             ; X = this window x 2
    cmp #0
    bne @short
    cpx #SFV_W_END - 2
    beq sfv_flip                    ; the last one: palette and flip
    jsr sfv_vcount
    jsr sfv_note_end                ; C = 1: it ended past its deadline
    bcs @late
    rts
@short:
    .a16
    ldx #SFV_D_FAILS
    jsr sfv_count
@late:
    .a16
    jmp sfv_again

.endif

; --- the screen, blank and back ------------------------------------------------------------
; THE LETTERBOX. The lines above and below the picture show nothing: blank tiles on a black
; backdrop. So the screen can be forced blank there, and given back, at any point of any of
; them, unseen. The interrupt that fires the transfers does it round them, and only when it
; has some. NO HDMA TAKES PART, and none may run in the scene (feature.toml: blank_by_cpu):
; a general DMA that ends in the first 2.24 us of an H-blank while HDMA is in use can stop a
; version 1 processor (SNES Development Manual, Book I, 25.1; docs/01), and ours end wherever
; they end.
; CONTRACT sfv_dark
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      forced blank: VRAM and CGRAM take writes
;   clobbers: A, N, Z
;   assumes:  a line that shows nothing
;   tail:     rts
sfv_dark:
    .a16
    .i16
    sep #$20
    .a8
    jsr sm_blank_force
    rep #$20
    .a16
    rts
; CONTRACT sfv_lit
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the screen as scene_mgr has it, from the next H-blank on
;   clobbers: A, N, Z, V
;   tail:     rts
; In the H-blank, from its beginning: switched on in the middle of a line, the PPU shows for
; some pixels what it fetched last. A line at most, and the picture's first is ahead: what
; ends on line SFV_TOP - 1 is back in SFV_TOP's.
sfv_lit:
    .a16
    .i16
    sep #$20
    .a8
:   bit a:$4212
    bvs :-
:   bit a:$4212
    bvc :-
    jsr sm_blank_release
    rep #$20
    .a16
    rts

; --- sfv_source: where picture ES_SFV_SHOWN lies ----------------------------------------
; CONTRACT sfv_source
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      A = the address, Y = the bank of its frame store, X = the store's number x 2
;   clobbers: A, X, Y, N, Z
;   tail:     rts
sfv_source:
    .a16
    .i16
    lda z:ES_SFV_SHOWN
    and #1
    asl a
    tax
    lda f:sfv_bank_tab, x
    tay
    lda f:sfv_src_tab, x
    rts

; --- sfv_note_end: A = the line a window of type ES_SFV_WIN ended on ------------------
; CONTRACT sfv_note_end
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = the line, ES_SFV_WIN = the window
;   out:      C = 1 when its last bytes may have been dropped (counted by sfv_again)
;   clobbers: A, X, N, Z, C
;   tail:     rts
sfv_note_end:
    .a16
    .i16
.ifdef SFV_COCKPIT
    cmp #SFV_V_BOTTOM
    bcc :+
    clc                             ; still in VBlank: a PAL console's is 50 lines longer
    rts
:
.endif
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    lda z:ES_SFV_WIN
    asl a
    tax
    lda 1, s
    cmp f:ES_SFV_DIAG_LONG + SFV_D_END, x
    bcc :+
    sta f:ES_SFV_DIAG_LONG + SFV_D_END, x
:   pla
    cpx #2
    beq @vb
    cpx #4
    beq @top
    clc                             ; the bottom band runs on into VBlank: safe
    rts
@top:
    .a16
    cmp #SFV_DL_TOP                 ; C = 1 on the line the screen comes back
    rts
@vb:
    .a16
    cmp #225                        ; wrapped to the top of the frame: late
    bcs :+
    sec
    rts
:   clc
    rts

; --- sfv_again: this upload is void; the same picture from its first window --------------
; If the shared tiles were touched the screen is already black, and stays so
; until the flip. A16 I16. Clobbers A, X.
sfv_again:
    .a16
    .i16
    lda #$FFFF
    sta z:ES_SFV_PHASE
    ldx #SFV_D_LATE
    jmp sfv_count

; --- sfv_flip: the palette, then the new picture. A tail of sfv_window --------------------
sfv_flip:
    .a16
    .i16
    jsr sfv_vcount
    cmp #SFV_VLATE(SFV_PAL_BYTES)
    bcs sfv_again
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
    stz a:$2121
    lda #ES_H_SFV_BC_DMAP
    sta a:SFV_BC_REGS + 0
    lda #ES_H_SFV_BC_BBAD
    sta a:SFV_BC_REGS + 1
    lda #(1 << ES_H_SFV_BC_CH)
    sta a:$420B
    rep #$20
    .a16
sfv_flipped:                        ; (sffx_cockpit comes in here)
    .a16
    lda a:SFV_BC_REGS + 5
    beq :+
    ldx #SFV_D_FAILS
    jsr sfv_count
    jmp sfv_again
:   jsr sfv_vcount
.ifdef SFV_COCKPIT
    cmp #SFV_V_BOTTOM               ; (on a PAL console VBlank is not even over)
    bcs :+
    cmp #SFV_DL_TOP
    bcc :+                          ; late, but whole, and the screen is still blank:
    ldx #SFV_D_LATE                 ;   it costs the picture's first lines, once
    jsr sfv_count
:
.else
    cmp #SFV_DL_TOP
    bcs sfv_again
.endif
    lda z:ES_SFV_SHOWN
    and #1
    asl a
    tax
    sep #$20
    .a8
    jsr sfv_show
    lda #SFV_TM_PICTURE
    sta a:$212C
    rep #$20
    .a16
    jsr sfv_vcount
    jsr sfv_note_end                ; for the record: the check was before
    lda #$FFFF
    sta z:ES_SFV_PHASE
    ; ---- longer up than its two display frames? ---------------------------------
    lda f:ES_SM_FRAME_LONG
    sec
    sbc f:ES_SFV_DIAG_LONG + SFV_D_FLIPAT
    cmp #SFV_PER + 1
    bcc :+
    lda z:ES_SFV_SHOWN
    beq :+                          ; the first has no predecessor
    ldx #SFV_D_SLOW
    jsr sfv_count
:   lda f:ES_SM_FRAME_LONG
    sta f:ES_SFV_DIAG_LONG + SFV_D_FLIPAT
    ldx #SFV_D_RCOUNT
    jsr sfv_count
    inc z:ES_SFV_SHOWN
    rts

; --- sfv_show: BG1 on buffer X (0, 2). A8 I16 --------------------------------------------------
sfv_show:
    .a8
    .i16
    lda f:sfv_sc_tab, x
    sta a:$2107
    lda f:sfv_nba_tab, x
    sta a:$210B
    rts

; --- sfv_collect: has the chip finished? ----------------------------------------------------------
; A16 I16 DB=0. Interrupts only. Clobbers A, X.
sfv_collect:
    .a16
    .i16
    lda z:ES_SFV_BUSY
    beq @out
    jsr sffx_poll
    bcc @done
    lda z:ES_SFV_WAIT
    cmp #SFV_MAX_WAIT
    bcc @out
    jsr sffx_abort
    stz z:ES_SFV_BUSY
    lda #SFV_BAD_WAIT
    bra @bad
@done:
    .a16
    stz z:ES_SFV_BUSY
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    jsr sffx_clocks
    sta f:ES_SFV_DIAG_LONG + SFV_D_CLOCKS
    cmp f:ES_SFV_DIAG_LONG + SFV_D_WORST
    bcc :+
    sta f:ES_SFV_DIAG_LONG + SFV_D_WORST
:   pla
    beq @good
    sta f:ES_SFV_DIAG_LONG + SFV_D_ERROR
.ifdef SFV_COUNT_LOST
    cmp #3
    bcc @fatal
    cmp #6
    bcs @fatal
    lda f:::SFV_COUNT_LOST
    inc a
    beq @good                       ; it stays at 65,535
    sta f:::SFV_COUNT_LOST
    bra @good
@fatal:
    .a16
.endif
    ldx z:ES_SFV_PROB
    bne :+
    ldx #SFV_BAD_ERROR
    stx z:ES_SFV_PROB
:   cmp #3                          ; 3, 4, 5: something was left out, the
    bcc @broken                     ;   picture is whole: noted, go on
    cmp #6
    bcc @good
@broken:                            ; 1, 2, 6: it is not, and is not shown
    .a16
    stz z:ES_SFV_LIVE
    rts
@good:
    .a16
    inc z:ES_SFV_DONE
@out:
    .a16
    rts
@bad:
    .a16
    stz z:ES_SFV_LIVE               ; no more pictures: the scene reads PROB
    ldx z:ES_SFV_PROB
    bne :+
    sta z:ES_SFV_PROB
:   rts

; --- sfv_next: start the waiting list, if the chip and its frame store are free ---------------------
; CONTRACT sfv_next
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the list sfv_submit took is with the chip, or still waits (for the
;             chip, for its frame store, or for sfv_start)
;   clobbers: A, X, Y, N, Z, C
;   tail:     rts
; A16 I16 DB=0. From the top band's interrupt (a store has just come free) and
; from the main thread (a list has just been closed). Not from the bottom band:
; the copy takes about 20 lines and the VBlank and top windows follow at once.
; An interrupt that gets in between here and there finds the chip busy or held
; (sffx_hold) and does nothing. Clobbers A, X, Y.
sfv_next:
    .a16
    .i16
    lda z:ES_SFV_LIVE
    beq @out
    lda z:ES_SFV_READY
    beq @out
    lda z:ES_SFV_BUSY
    bne @out
    lda z:ES_SFV_SHOWN              ; its store is free once picture go-2 is out
    inc a
    inc a
    cmp z:ES_SFV_GO
    beq @out
    jsr sffx_start
    bcs @out
    stz z:ES_SFV_READY
    stz z:ES_SFV_WAIT
    inc z:ES_SFV_GO
    inc z:ES_SFV_BUSY               ; last: from here the interrupts collect it
@out:
    .a16
    rts

.ifdef SFV_EARLY_GO
; --- sfv_early: sfv_next in mid-picture, if the copy ends before the bottom band ------------
; A list takes a line for each 24 bytes; 16 are reckoned with. A16 I16 DB=0.
; Interrupts only. Clobbers A, X, Y.
sfv_early:
    .a16
    .i16
    lda z:ES_SFV_READY
    beq @out
    lda z:ES_SFX_MTX
    sec
    sbc #SFFX_MTX_AT
    clc
    adc z:ES_SFX_LEN                ; the list's bytes
    lsr a
    lsr a
    lsr a
    lsr a
    sta z:ES_SFV_WIN                ; (free here: no window is being serviced)
    jsr sfv_vcount
    clc
    adc z:ES_SFV_WIN
    cmp #SFV_V_PRE - 2
    bcs @out
    jmp sfv_next
@out:
    .a16
    rts

; --- sfv_look: a look at the chip, in the picture. In: A = the line now ------------------------
; A16 I16 DB=0. Interrupts only. Clobbers A, X, Y.
sfv_look:
    .a16
    .i16
    clc
    adc #SFV_LOOK_STEP
    cmp #SFV_LOOK_LAST + 1
    bcc :+
    lda #SFV_V_PRE
:   jsr irq_arm_v                   ; the next one, before anything that takes time
    jsr sfv_collect
    jsr sfv_early
    ; into sfv_no_look

; --- sfv_no_look: is there anything to look at in this picture? -------------------------------
; Not when the chip is idle, and not when its job was started in this display frame: none
; is done in so short a time. Then the next interrupt is the bottom band's, which is always
; still ahead here. A16 I16 DB=0. Interrupts only. Clobbers A.
sfv_no_look:
    .a16
    .i16
    lda z:ES_SFV_BUSY
    beq :+
    lda z:ES_SFV_WAIT
    bne :++
:   lda #SFV_V_PRE
    jsr irq_arm_v
:   .a16
    rts
.endif

; =============================================================================
; the interrupts
; =============================================================================
; WIDTH-RISK: interrupt entry, width unknown: full push, explicit widths, DB and
; D set to 0, full restore.
sfv_irq:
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
    plb
    lda a:$4211                     ; TIMEUP: acknowledge
    rep #$20
    .a16
    jsr sfv_vcount                  ; which band? read, not remembered
.ifdef SFV_COCKPIT
    cmp #SFV_V_PRE
    bcs @bottom
    jsr sfv_look
    bra @out
@bottom:                            ; from here to the picture's first line again
    .a16
    jsr sfv_collect                 ; just finished: upload it now
    jsr sfv_chain
    lda #SFV_V_LOOK
    jsr irq_arm_v
    jsr sfv_collect
    jsr sfv_next                    ; a store has just come free
    jsr sfv_no_look
.else
.ifdef SFV_EARLY_GO
    cmp #SFV_V_PRE
    bcs @bottom
    cmp #SFV_V_LOOK
    bcc @top
    jsr sfv_look
    bra @out
@top:
    .a16
    lda #SFV_V_LOOK
.else
    cmp #SFV_V_SPLIT
    bcs @bottom
    lda #SFV_V_BOTTOM
.endif
    jsr irq_arm_v
.ifdef SFV_LATE_SIM                 ; a test build's planted fault, never shipped:
    jsr sfv_late_sim                ;   see below
.endif
    jsr sfv_dark
    lda #2
    jsr sfv_window
    jsr sfv_lit
    jsr sfv_collect
    jsr sfv_next                    ; a store has just come free
.ifdef SFV_EARLY_GO
    jsr sfv_no_look
.endif
    bra @out
@bottom:
    .a16
    lda #SFV_V_TOP
    jsr irq_arm_v
    jsr sfv_collect                 ; just finished: upload it in this band
    jsr sfv_dark
    lda #0
    jsr sfv_window
    jsr sfv_text_out
    jsr sfv_lit
.endif
@out:
    .a16
    pld
    plb
    ply
    plx
    pla
    rti

.ifdef SFV_LATE_SIM
; Every 16th picture, hold up one of its top-band windows (by turns the one into
; its own tiles and the one into the shared tiles; with sffx_cockpit the last part of
; one of its two chains) for about 6 or 14 lines, once: more than the guard's slack.
; tests/test_sffx_hall.py and tests/test_warden.py want the picture after it whole.
; CONTRACT sfv_late_sim
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      nothing but time spent
;   clobbers: A, X, N, Z, C
;   tail:     rts
sfv_late_sim:
    .a16
    .i16
    lda z:ES_SFV_SHOWN
    inc a
    lsr a
    lsr a
    lsr a
    lsr a
    cmp f:ES_SFV_DIAG_LONG + SFV_D_LATE
    beq @no
    bcc @no
    lsr a                           ; odd: window 2, even: window 5
.ifdef SFV_COCKPIT
    lda #2
    bcc :+
    lda #0
.else
    lda #(5 * 2)
    bcc :+
    lda #(2 * 2)
.endif
:   cmp z:ES_SFV_PHASE
    bne @no
.ifdef SFV_COCKPIT
    ldx #480                        ; (14 lines: it has more room)
.else
    ldx #205
.endif
:   dex
    bne :-
@no:
    .a16
    rts
.endif

.ifndef SFV_COCKPIT
; the text line, if one waits and the band still has room
sfv_text_out:
    .a16
    .i16
    lda z:ES_SFV_TEXTON
    beq @no
    jsr sfv_vcount
    cmp #SFV_DL_BOTTOM - 1
    bcs @no
    lda #SFV_TEXT_AT
    sta a:$2116
    lda #.loword(ES_SFV_TEXT)
    sta a:SFV_BQ_REGS + 2
    lda #64
    sta a:SFV_BQ_REGS + 5
    sep #$20
    .a8
    lda #ES_SFV_TEXT_BANK
    sta a:SFV_BQ_REGS + 4
    lda #$80
    sta a:$2115
    lda #ES_H_SFV_BQ_DMAP
    sta a:SFV_BQ_REGS + 0
    lda #ES_H_SFV_BQ_BBAD
    sta a:SFV_BQ_REGS + 1
    lda #(1 << ES_H_SFV_BQ_CH)
    sta a:$420B
    rep #$20
    .a16
    stz z:ES_SFV_TEXTON
@no:
    .a16
    rts
.endif

; CONTRACT sfv_nmi
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      the VBlank window; the wait bound and the rate counted
;   clobbers: A, X, Y, N, Z, C
;   assumes:  called from sm_nmi_hook, the only VRAM writer there
;   tail:     rts
sfv_nmi:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "sfv_nmi"
    rep #$20
    .a16
.ifndef SFV_COCKPIT
    lda #1
    jsr sfv_window
.elseif .defined(SFV_SIM_NMI)
    lda #::SFV_SIM_NMI
    jsr sfv_jitter
.endif
    inc z:ES_SFV_WAIT
    lda f:ES_SFV_DIAG_LONG + SFV_D_RLEFT
    dec a
    bne :+
    lda f:ES_SFV_DIAG_LONG + SFV_D_RCOUNT
    sta f:ES_SFV_DIAG_LONG + SFV_D_RATE
    lda #0
    sta f:ES_SFV_DIAG_LONG + SFV_D_RCOUNT
    lda f:ES_SFV_DIAG_LONG + SFV_D_HZ
:   sta f:ES_SFV_DIAG_LONG + SFV_D_RLEFT
    sep #$20
    .a8
    rts

; =============================================================================
; the scene's calls
; =============================================================================
; CONTRACT sfv_arm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = the font's bank, Y = its address: 64 glyphs, " " to "_", 2bpp
;             tiles whose plane 0 is the glyph. With SFV_COCKPIT: the frame,
;             as tools/sffx/cockpit.py packs it, not across a bank
;   out:      maps, blank tile, font, registers, a black palette
;   clobbers: A, X, Y, N, Z, C, ES_SFX_PTR, ES_SFX_T
;   assumes:  scene enter (forced blank, NMI masked); sffx_init said 0
;   tail:     rts
sfv_arm:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sfv_arm"
    sty z:ES_SFX_PTR
    sta z:ES_SFX_PTR + 2
    stz z:ES_SFV_LIVE
    stz z:ES_SFV_BUSY
    jsr sfv_zero
    sep #$20
    .a8
    lda #$80
    sta a:$2115
    lda a:$213F                     ; STAT78 b4: a PAL console
    and #$10
    rep #$20
    .a16
    beq :+
    lda #50
    bra :++
:   lda #60
:   sta f:ES_SFV_DIAG_LONG + SFV_D_HZ
    sta f:ES_SFV_DIAG_LONG + SFV_D_RLEFT
    ldx #0
    jsr @fill_map
    ldx #2
    jsr @fill_map
    ; ---- the text map: clear cells ------------------------------------------
    lda #ES_V_SFV_MAP_TEXT
    sta a:$2116
.ifdef SFV_COCKPIT
    lda #SFV_FONT_TILE              ; the frame's tile 0 is clear
.else
    lda #(SFV_T_ATTR | SFV_CLEAR_TILE)
.endif
    ldx #SFV_MAP_CELLS
:   sta a:$2118
    dex
    bne :-
.ifndef SFV_COCKPIT
    ldx #62
:   sta f:ES_SFV_TEXT_LONG, x
    dex
    dex
    bpl :-
.endif
    ; ---- the blank tile --------------------------------------------------------
    lda #(ES_V_SFV_CHR_Z + SFV_BLANK * 32)
    sta a:$2116
    ldx #32
:   stz a:$2118
    dex
    bne :-
    ; ---- the font: ink = colour 1, paper = colour 2, on planes 0 and 1 -------------
    lda #SFV_FONT
    sta a:$2116
.ifdef SFV_COCKPIT
    ; the frame: a word (its tiles' bytes), the tiles, the map, 32 colours
    lda [ES_SFX_PTR]
    lsr a
    tax
    ldy #2
:   lda [ES_SFX_PTR], y
    sta a:$2118
    iny
    iny
    dex
    bne :-
    lda #(ES_V_SFV_MAP_TEXT + SFV_ROW0 * 32)
    sta a:$2116
    phy                             ; WIDTH-RISK: I16 push, pulled below
    ldx #(SFV_HUD_ROWS * 32)
:   lda [ES_SFX_PTR], y
    sta a:$2118
    iny
    iny
    dex
    bne :-
    sty z:ES_SFX_T                  ; the colours are here
    pla
    clc
    adc #(SFV_HUD_FIRST * 64)
    tay
    ldx #0
:   lda [ES_SFX_PTR], y             ; the live rows as they are drawn
    sta f:ES_SFV_TEXT_LONG, x
    iny
    iny
    inx
    inx
    cpx #SFV_HUD_BYTES
    bcc :-
.else
    ldy #0
@glyph:
    .a16
    ldx #8
:   lda [ES_SFX_PTR], y             ; plane 0 low, plane 1 high
    and #$00FF
    sta z:ES_SFX_T
    eor #$00FF
    xba
    ora z:ES_SFX_T
    sta a:$2118
    iny
    iny
    dex
    bne :-
    ldx #8
:   stz a:$2118                     ; planes 2 and 3
    dex
    bne :-
    cpy #(64 * 16)
    bcc @glyph
    ldx #32
:   stz a:$2118                     ; the clear cell
    dex
    bne :-
.endif
    ; ---- black ------------------------------------------------------------------
    sep #$20
    .a8
    stz a:$2121
    ldx #SFV_PAL_BYTES
:   stz a:$2122
    dex
    bne :-
.ifdef SFV_COCKPIT
    stz a:$2121
    ldy z:ES_SFX_T
    ldx #(SFV_HUD_COLOURS * 2)
:   lda [ES_SFX_PTR], y
    sta a:$2122
    iny
    dex
    bne :-
.endif
    ; ---- the registers ------------------------------------------------------------
    lda #$FF
    sta a:$4201                     ; WRIO b7: $2137 latches
    lda #$03
    sta a:$2105                     ; mode 3
.ifdef SFV_COCKPIT
    lda #SFV_TM_NONE
    sta a:$212C
.else
    stz a:$212C                     ; nothing until the first picture
.endif
    lda #ES_V_SFV_MAP_TEXT_SC_BASE
    sta a:$2108
    stz a:$210D
    stz a:$210D
    stz a:$210F
    stz a:$210F
.if SFV_VOFS = -1
    lda #<-1
    sta a:$210E                     ; map row r = content lines 8r..8r+7
    sta a:$210E
    sta a:$2110
    sta a:$2110
.else
    lda #<SFV_VOFS
    sta a:$210E
    stz a:$210E
    sta a:$2110
    stz a:$2110
.assert SFV_VOFS >= 0, error, "sffx_view: SFV_VOFS"
.endif
    ldx #0
    jsr sfv_show
    rep #$20
    .a16
    rts

; map X (0, 2): the picture's cell i is tile i of the buffer's own region or tile
; i - 344 of the shared one, the rest blank (msu1_fmv2's @fill_map)
@fill_map:
    .a16
    .i16
    lda f:sfv_map_tab, x
    sta a:$2116
    lda f:sfv_zoff_tab, x
    sta z:ES_SFV_WIN
    ldy #0
    ldx #0
@cell:
    .a16
    txa
    and #31
    cmp #SFV_COL0
    bcc @blank
    cmp #(SFV_COL0 + SFV_W_TILES)
    bcs @blank
    cpx #(SFV_ROW0 * 32)
    bcc @blank
    cpx #((SFV_ROW0 + SFV_H_TILES) * 32)
    bcs @blank
    tya
    cmp #SFV_X_TILES
    bcc :+
    clc
    adc z:ES_SFV_WIN
    sec
    sbc #SFV_X_TILES
:   iny
    bra @put
@blank:
    .a16
    lda z:ES_SFV_WIN
    clc
    adc #SFV_BLANK
@put:
    .a16
    sta a:$2118
    inx
    cpx #SFV_MAP_CELLS
    bcc @cell
    rts

; the counters and the pacing, from nothing. A16 I16. Clobbers A, X
sfv_zero:
    .a16
    .i16
    stz z:ES_SFV_GO
    stz z:ES_SFV_DONE
    stz z:ES_SFV_SHOWN
    stz z:ES_SFV_READY
    stz z:ES_SFV_WAIT
    stz z:ES_SFV_PROB
    stz z:ES_SFV_TEXTON
    lda #$FFFF
    sta z:ES_SFV_PHASE
    ldx #SFV_D_RCOUNT
:   lda #0
    sta f:ES_SFV_DIAG_LONG, x
    dex
    dex
    bpl :-
    rts

; CONTRACT sfv_start
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      picture 0 is next; its list must set COLORMAP, PROJ and every
;             MATERIAL
;   clobbers: A, X, N, Z
;   assumes:  main thread, after sfv_arm, before the band IRQ is enabled or
;             after sfv_stop
;   tail:     rts
sfv_start:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sfv_start"
    jsr sffx_abort
    stz z:ES_SFV_BUSY
    jsr sfv_zero
    lda #1
    sta z:ES_SFV_LIVE
    rts

; CONTRACT sfv_can_build
;   entry:    A16 I16
;   exit:     A16 I16
;   out:      C = 0: build picture ES_SFV_GO's list now, for frame store
;             A = ES_SFV_GO AND 1. C = 1: not yet (one is waiting: this has
;             tried to start it; or stopped)
;   clobbers: A, X, Y, N, Z, C
;   tail:     rts
sfv_can_build:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sfv_can_build"
    jsr sfv_next
    lda z:ES_SFV_LIVE
    beq @no
    lda z:ES_SFV_READY
    bne @no
.ifdef SFV_EARLY_GO
    ; the chip may be ahead of the screen now, the player's hand must not be. List n
    ; waits until picture n-2 has two (or four) of its windows behind it, which is
    ; always just before a tick: so the delay is the same in every picture
    lda z:ES_SFV_GO
    sec
    sbc z:ES_SFV_SHOWN
    cmp #2
    bcc :+
    bne @no
.ifdef SFV_COCKPIT
.if ::SFV_EARLY_GO = 1
    lda z:ES_SFV_PHASE              ; its first chain has run
    cmp #2
    bne @no
.else
    bra @no                         ; not before it is on the screen
.endif
.else
    lda z:ES_SFV_PHASE
    bmi @no
    cmp #(2 * 2 * ::SFV_EARLY_GO)
    bcc @no
.endif
:
.endif
    lda z:ES_SFV_GO
    and #1
    clc
    rts
@no:
    .a16
    sec
    rts

; CONTRACT sfv_submit
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       C = sffx_dl_end's answer
;   out:      it is copied to the cart and started as soon as the chip is idle and
;             the frame store free: now, or by the interrupts. Until then the
;             list belongs to them (sfv_can_build says when not). C was 1:
;             nothing more is drawn, ES_SFV_PROB = SFV_BAD_LIST
;   clobbers: A, X, Y, N, Z, C
;   assumes:  main thread
;   tail:     rts
sfv_submit:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sfv_submit"
    bcs @bad
    lda #1
    sta z:ES_SFV_READY
    jmp sfv_next
@bad:
    .a16
    lda #SFV_BAD_LIST
    sta z:ES_SFV_PROB
    stz z:ES_SFV_LIVE
    rts

; CONTRACT sfv_stop
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      no further GO and no new upload; the picture on screen stays. An
;             upload under way finishes
;   clobbers: nothing
;   tail:     rts
sfv_stop:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sfv_stop"
    stz z:ES_SFV_LIVE
    rts

; CONTRACT sfv_disarm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the chip idle, the band IRQ's timer parked
;   clobbers: A, N, Z
;   assumes:  scene exit (forced blank, NMI masked)
;   tail:     rts
sfv_disarm:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sfv_disarm"
    stz z:ES_SFV_LIVE
    stz z:ES_SFV_BUSY
    lda #$FFFF
    sta z:ES_SFV_PHASE
    jsr sffx_abort
    jmp irq_disarm
