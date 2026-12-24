; =============================================================================
; fly_world.asm - alpenglow's VRAM: where everything is at the first picture; the evening
; =============================================================================
FW_STEP  = ES_FW_CTL + 8            ; u16 the palette step going up or in force
FW_CHUNK = ES_FW_CTL + 10           ; u16 its next piece x 2, FW_CHUNKS * 2 = done
FW_SRC   = ES_FW_CTL + 12           ; u16 the step's address in its bank
FW_BANK  = ES_FW_CTL + 14           ; u8
FW_SHEET = ES_FW_CTL + 22           ; u16 bytes of the sheet that have gone up again; the whole of it: done
FW_SHEND = ES_FW_CTL + 24           ; u16 where it is done: behind the evening's sheet, or the last one's
FW_SHEET_B = 1 << 9                    ; a VBlank
FW_CHUNKS = 8
FW_PIECE  = 64                      ; bytes: 32 colours
FW_DREG   = $4300 + ES_D_FW_UP_CH * 16
FW_CHARS  = 4                       ; tile 0 of both layers: 4 x 4 K words, so that every tile word has a number
FS_OPT_MAP = ES_V_FW_MAP            ; rows 0-3 of the ranges' map are never seen: BG3 has them (fly_scene)
FW_SKY_B  = 3 << 10                 ; bytes of tiles in front of the sheet; the rest of the blob is maps and tiles in one piece
.assert ES_V_FW_MAP1 = ES_V_FW_MAP + (2 << 10) && ES_V_FW_TILES = ES_V_FW_MAP1 + (2 << 10) && ES_R_AG_PANO_SIZE = FW_SKY_B + (16 << 10), error, "fly_world: maps and tiles do not lie in one piece"

; WIDTH-RISK: entry A16 I16; exit A16 I16. One VRAM upload of a whole blob.
.macro FW_VRAM dst, src, size
    lda #dst
    sta a:$2116
    lda #.loword(src)
    sta a:FW_DREG + 2
    lda #size
    sta a:FW_DREG + 5
    sep #$20
    .a8
    lda #^(src)
    sta a:FW_DREG + 4
    lda #(1 << ES_D_FW_UP_CH)
    sta a:$420B
    rep #$20
    .a16
.endmacro

; CONTRACT fw_arm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       X = the evening's step
;   out:      floor, panorama and the title's sheet in VRAM, all 256 colours, the BG bases,
;             the control words (but BG1SC, which is the scene's: a card has another)
;   clobbers: A, X, Y, N, Z, C
;   assumes:  forced blank, NMI masked
;   tail:     rts
fw_arm:
    rep #$20                        ; resync after the macro definition
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "fw_arm"
    phx
    sep #$20
    .a8
    lda #$80
    sta a:$2115
    lda #ES_D_FW_UP_DMAP
    sta a:FW_DREG + 0
    lda #ES_D_FW_UP_BBAD
    sta a:FW_DREG + 1
    rep #$20
    .a16
    FW_VRAM ES_V_M7, ag_floor, ES_R_AG_FLOOR_SIZE
    FW_VRAM ES_V_FW_SHEET, ag_title, ES_R_AG_TITLE_SIZE      ; the title stands where the night's sprites will
    lda #ES_R_AG_SHEET_SIZE
    sta z:FW_SHEET
    sta z:FW_SHEND
    FW_VRAM ES_V_FW_SKY, ag_pano, FW_SKY_B
    FW_VRAM ES_V_FW_MAP, ag_pano + FW_SKY_B, ES_R_AG_PANO_SIZE - FW_SKY_B
    ; ---- all 256 colours ------------------------------------------------------
    pla
    jsr fw_step
    ldy #FW_CHUNKS
@pal:
    .a16
    sep #$20
    .a8
    jsr fw_colours
    rep #$20
    .a16
    dey
    bne @pal
    sep #$20
    .a8
    lda #ES_V_FW_MAP_SC_BASE        ; 64 x 32, both layers
    sta a:$2108
    lda #(FS_OPT_MAP >> 8)          ; 32 x 32
    sta a:$2109
    lda #((FW_CHARS << 4) | FW_CHARS)
    sta a:$210B
    rep #$20
    .a16
    rts

; CONTRACT fw_sheet_go
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the evening's sprite sheet replaces the title's, a piece a VBlank
;             between pictures; 16 frames
;   clobbers: N, Z
;   tail:     rts
fw_sheet_go:
    .a16
    .i16
    pha
    stz z:FW_SHEET
    lda #(ES_R_AG_SHEET_SIZE / 2)
    sta z:FW_SHEND
    pla
    rts

; CONTRACT fw_end_go
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the last sheet, with the evening's farewell in it, goes up the same way
;   clobbers: N, Z
;   tail:     rts
fw_end_go:
    .a16
    .i16
    pha
    lda #(ES_R_AG_SHEET_SIZE / 2)
    sta z:FW_SHEET
    asl a
    sta z:FW_SHEND
    pla
    rts

; TICK: ok - a step of the evening's palettes, called when the hour changes.
; CONTRACT fw_step
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = a step of the evening, 0..AG_STEPS - 1
;   out:      its 256 colours go up from the next VBlank between pictures on
;   clobbers: A, N, Z, C
;   assumes:  main thread, and no step going up (FW_CHUNK says so)
;   tail:     rts
fw_step:
    .a16
    .i16
    sta z:FW_STEP
    pha
    and #(AG_STEPS / 2 - 1)
    xba
    asl a                           ; x 512
    clc
    adc #ES_R_AG_PALS_T0_ADDR
    sta z:FW_SRC
    pla
    .repeat 6
    lsr a                           ; 64 steps a bank
    .endrepeat
    clc
    adc #ES_R_AG_PALS_T0_BANK
    sep #$20
    .a8
    sta z:FW_BANK
    rep #$20
    .a16
    stz z:FW_CHUNK
    rts

; --- fw_colours: the next 32 colours of the step -----------------------------------
; In/out: A8 I16. Clobbers A, X. Keeps Y. VBlank or forced blank.
fw_colours:
    .a8
    .i16
    lda z:FW_CHUNK
    asl a
    asl a
    asl a
    asl a
    sta a:$2121                     ; CGADD = piece x 32
    ldx z:FW_SRC
    stx a:FW_DREG + 2
    ldx #FW_PIECE
    stx a:FW_DREG + 5
    lda z:FW_BANK
    sta a:FW_DREG + 4
    stz a:FW_DREG + 0               ; CHANNEL-LINT: ok — the same channel as fwq, to CGDATA: one register, one byte at a time
    lda #$22
    sta a:FW_DREG + 1               ; CHANNEL-LINT: ok — CGDATA; the cgram claims declare what it writes
    lda #(1 << ES_D_FW_UP_CH)
    sta a:$420B
fw_pass:                            ; (this piece is not wanted)
    .a8
    rep #$20
    .a16
    lda z:FW_SRC
    clc
    adc #FW_PIECE
    sta z:FW_SRC
    inc z:FW_CHUNK
    inc z:FW_CHUNK
    sep #$20
    .a8
    rts

; --- fw_piece: the next FW_SHEET_B bytes of the sheet ------------------------------
; In/out: A8 I16. Clobbers A, X. VBlank.
fw_piece:
    .a8
    .i16
    lda #$80
    sta a:$2115
    lda #ES_D_FW_UP_DMAP
    sta a:FW_DREG + 0
    lda #ES_D_FW_UP_BBAD
    sta a:FW_DREG + 1
    lda #ES_R_AG_SHEET_BANK
    sta a:FW_DREG + 4
    rep #$20
    .a16
    lda z:FW_SHEET
    clc
    adc #ES_R_AG_SHEET_ADDR
    sta a:FW_DREG + 2
    lda z:FW_SHEET
    and #(ES_R_AG_SHEET_SIZE / 2 - 1)
    lsr a
    clc
    adc #ES_V_FW_SHEET
    sta a:$2116
    lda #FW_SHEET_B
    sta a:FW_DREG + 5
    clc
    adc z:FW_SHEET
    sta z:FW_SHEET
    sep #$20
    .a8
    lda #(1 << ES_D_FW_UP_CH)
    sta a:$420B
    rts

; CONTRACT fw_bg1
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   in:       A = BG1SC, Y = BG12NBA (its low byte)
;   out:      BG1 shows that map with those tiles
;   clobbers: A, N, Z
;   assumes:  VBlank or a dark screen
;   tail:     rts
fw_bg1:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "fw_bg1"
    sta a:$2107
    tya                             ; WIDTH-RISK: A8 I16: the low byte alone, as wanted
    sta a:$210B
    rts

; CONTRACT fw_between
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      the next piece of the evening
;   clobbers: A, X, N, Z, C
;   assumes:  the NMI hook, in a VBlank that shows no new picture (fs_nmi's C = 0)
;   tail:     rts
fw_between:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "fw_between"
    lda z:FW_CHUNK
    cmp #(FW_CHUNKS * 2)
    bcs @sheet
    ldx z:FS_TAPED - 1              ; (its high byte)
    cpx #(1 << 8)
    bcc :+
    cmp #2                          ; the second to the fourth piece are the floor's colours and the ranges': a
    bcc :+                          ;   recorded picture brings its own
    cmp #8
    bcs :+
    jmp fw_pass
:   jsr fw_colours
    bra @sent
@sheet:                             ; (no colours: room for it)
    .a8
    ldx z:FW_SHEET
    cpx z:FW_SHEND
    bcs @sent
    jsr fw_piece
@sent:
    .a8
    rts
