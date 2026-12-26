; =============================================================================
; big_sprites.asm — pre-rendered objects, streamed from ROM a frame at a time
; =============================================================================
; Scene-scoped. SUPERFORGE GT's cars, without the race: up to six objects on screen,
; each drawn from one of 33 view angles x 7 sizes (the other half circle is mirrored).
; docs/107_big_sprites.md is the how-to.
;
; EVERY FRAME, for each object (X = object * 2), the game writes
;   BSP_SX, BSP_SY   where its ground point is on the screen
;   BSP_VK           how far away it is (any unit; nearer is smaller). BSP_NONE hides it
;   bsp_frame        A = its heading against the view (65536 = a turn), Y = its size tier:
;                    works out the frame it wants
; and then calls bsp_tick once:
;   sort      nearest first — OAM index is sprite priority
;   pick      one object whose VRAM slot is out of date; stage its frame's rows
;   draw      rebuild this feature's 36 OAM entries from the frames the slots HOLD (an
;             object waiting for its upload keeps its old picture, at its new place)
; PER VBLANK bsp_nmi copies the staged rows into the slot: one frame a VBlank, object 0
; first (the player), then the nearest that is out of date.
;
; A FRAME ID is tier << 8 | flip << 7 | angle. BSP_NONE = nothing / not visible.
;
; The including ROM supplies at global scope: bsp_dir_bin, bsp_pal_bin (tools/big_sprites.py),
; its big_sprites.inc, and asserts the frame blob's chunk banks consecutive.
BSP_N      = 6                          ; objects
BSP_STRIDE = BSP_N * 2
.assert BSP_TIERS = 7, error, "big_sprites: the tier tables below are written for seven tiers"
.assert BSP_T0_W = 64 && BSP_T0_H = 48 && BSP_T1_W = 64 && BSP_T1_H = 48, error, "big_sprites: tiers 0/1 are not 64x48"
.assert BSP_T2_W = 48 && BSP_T2_H = 32 && BSP_T3_W = 32 && BSP_T3_H = 32, error, "big_sprites: tier 2 is not 48x32 or tier 3 not 32x32"
.assert BSP_T4_W = 32 && BSP_T4_H = 16 && BSP_T5_W = 16 && BSP_T6_W = 16, error, "big_sprites: tier 4 is not 32x16 or tiers 5/6 not 16 wide"
.assert ES_R_BSP_FRAMES_CHUNKS = BSP_CHUNKS, error, "big_sprites: the frame claim and tools/big_sprites.py disagree on its size"
.assert (ES_O_BSP_OAM & 3) = 0, error, "big_sprites: the OAM block must start on a hi-table byte — its size / x9 arithmetic assumes it"
.assert ES_O_BSP_OAM_SPRITES = BSP_N * 6, error, "big_sprites: the OAM claim is not six sprites an object"


; --- slot state: six words per array, indexed by object * 2 --------------------
BSP_HAVE = ES_BSP_CS + 0 * BSP_STRIDE      ; the frame the slot holds
BSP_WANT = ES_BSP_CS + 1 * BSP_STRIDE      ; the frame the object needs now
BSP_SX   = ES_BSP_CS + 2 * BSP_STRIDE      ; ground point, screen x
BSP_SY   = ES_BSP_CS + 3 * BSP_STRIDE      ; ground point, screen line
BSP_VK   = ES_BSP_CS + 4 * BSP_STRIDE      ; depth key
BSP_ORD  = ES_BSP_CS + 5 * BSP_STRIDE      ; draw order: object * 2, near first
BSP_ROW  = ES_BSP_CS + 6 * BSP_STRIDE      ; which model it is: set before bsp_arm
.assert ES_BSP_CS_SIZE = 7 * BSP_STRIDE, error, "big_sprites: the slot-state claim is not seven arrays"
.assert ES_BSP_CS + ES_BSP_CS_SIZE <= (1 << 13), error, "big_sprites: slot state left the low-RAM mirror — it is addressed with DB=0"
.assert ES_OAM_SHADOW + ES_OAM_SHADOW_SIZE <= (1 << 13), error, "big_sprites: the OAM shadow left the low-RAM mirror"
BSP_HIB  = ES_BSP_HI                          ; per entry: size << 1 | x bit 8
.assert ES_BSP_HI_SIZE = BSP_N * 6, error, "big_sprites: the hi-bit scratch is not one byte per OAM entry"
.assert ES_BSP_HI + ES_BSP_HI_SIZE <= (1 << 13), error, "big_sprites: the hi-bit scratch left the low-RAM mirror"

; --- DP scratch (ES_BSP_DP) --------------------------------------------------
UP_ROWS  = ES_BSP_DP + 0       ; tile rows staged for VBlank (0 = none)
UP_SRC   = ES_BSP_DP + 2       ; ROM address of the next row
UP_BANK  = ES_BSP_DP + 4
UP_VADDR = ES_BSP_DP + 6       ; VRAM word address of the next row
UP_ROWB  = ES_BSP_DP + 8       ; bytes per row
UP_NCNT  = ES_BSP_DP + 10      ; the VBlank hook's row counter
P_RX     = ES_BSP_DP + 12      ; a sprite's place on the screen
P_RY     = ES_BSP_DP + 14
P_T0     = ES_BSP_DP + 16
P_T1     = ES_BSP_DP + 18
P_OBJ    = ES_BSP_DP + 20      ; the object being worked on (object * 2)
D_X      = ES_BSP_DP + 22      ; the frame box's top-left on screen
D_Y      = ES_BSP_DP + 24
D_ATTR   = ES_BSP_DP + 26
D_TILE   = ES_BSP_DP + 28
D_N      = ES_BSP_DP + 30      ; next free OAM entry of this feature's block
D_FLIP   = ES_BSP_DP + 32
.assert D_FLIP + 2 - ES_BSP_DP = ES_BSP_DP_SIZE, error, "big_sprites: the scratch layout does not fill its DP claim"

BSP_NONE   = (1 << 16) - 1
BSP_FLIP   = 1 << 7
.assert BSP_ANGLES <= BSP_FLIP, error, "big_sprites: the angle overlaps the frame id's flip bit"
BSP_OAM    = ES_OAM_SHADOW + ES_O_BSP_OAM * 4
BSP_OAM_HI = ES_OAM_SHADOW + 128 * 4 + ES_O_BSP_OAM / 4
BSP_REGS   = $4300 + ES_H_BSP_Q_CH * 16

; --- bsp_arm: slots empty, palettes loaded, OBSEL set (scene enter) --------
; CONTRACT bsp_arm
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       BSP_ROW of every object
;   out:      every slot marked empty, each object's palette in CGRAM
;             (its model's 16 colours),
;             OBSEL written (16x16 + 32x32 sprites at the claimed CHR base)
;   clobbers: A, X, Y, N, Z, C
;   assumes:  forced blank and the NMI masked — the scene_mgr enter contract
;   tail:     rts
bsp_arm:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "bsp_arm"
    ldx #(BSP_STRIDE - 2)
:   lda #BSP_NONE
    sta a:BSP_HAVE, x
    sta a:BSP_WANT, x
    sta a:BSP_VK, x
    txa
    sta a:BSP_ORD, x
    dex
    dex
    bpl :-
    stz z:UP_ROWS
    lda #(BSP_N * 6)
    sta z:D_N                           ; so the first draw parks the whole block
    ldx #0
@pal:
    .a16
    .i16
    stx z:P_OBJ
    txa
    asl
    asl
    asl                                 ; object * 16 colours
    clc
    adc #ES_C_BSP_PALS
    sta z:P_T0                          ; this object's CGRAM base
    lda a:BSP_ROW, x
    asl
    asl
    asl
    asl
    asl                                 ; model * 32 bytes
    tax
    ldy #32
    sep #$20
    .a8
    lda z:P_T0
    sta a:$2121
@m: .a8
    .i16
    lda f:bsp_pal_bin, x
    sta a:$2122
    inx
    dey
    bne @m
    rep #$20
    .a16
    ldx z:P_OBJ
    inx
    inx
    cpx #BSP_STRIDE
    bcs :+
    jmp @pal
:   .a16
    .i16
    sep #$20
    .a8
    lda #((3 << 5) | ES_V_BSP_CHR_OBSEL_BASE)
    sta a:$2101                         ; OBSEL: 16x16 + 32x32, the claimed base
    rep #$20
    .a16
    rts

; --- bsp_tick: sort, pick an upload, build the OAM block ---------------------
; TICK: ok — it draws the frame from the state the game left; it holds no rate of its own
; CONTRACT bsp_tick
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       BSP_SX, BSP_SY, BSP_VK and BSP_WANT (bsp_frame) of every object
;   out:      this feature's 36 OAM shadow entries rewritten; at most one
;             frame upload staged for the next VBlank
;   clobbers: A, X, Y, N, Z, C, V, the bsp_dp scratch
;   assumes:  once per frame from the scene tick
;   tail:     rts
bsp_tick:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "bsp_tick"
    jsr bsp_sort
    jsr bsp_pick
    jsr bsp_draw
    rts

; --- bsp_frame: view angle + tier -> the frame id object X wants --------------
; In: A = the object's heading relative to the view (65536 = a turn), Y = tier,
; X = object * 2. In/out A16 I16. Clobbers A, P_T0.
bsp_frame:
    .a16
    .i16
    clc
    adc #(1 << 9)                       ; round to the nearest of 64 angles
    xba
    and #255
    lsr
    lsr                                 ; 0..63
    cmp #(BSP_ANGLES)
    bcc @keep
    sta z:P_T0
    lda #64
    sec
    sbc z:P_T0                          ; the mirrored angle...
    ora #BSP_FLIP                      ; ...drawn H-flipped
@keep:
    .a16
    .i16
    sta z:P_T0
    tya
    xba
    ora z:P_T0
    sta a:BSP_WANT, x
    rts

; --- bsp_sort: draw order, nearest first -----------------------------------
; Insertion sort of six object indices by depth key (an invisible object's key is
; $FFFF, so it sorts last). In/out A16 I16. Clobbers A, X, Y, P_T0, P_T1.
bsp_sort:
    .a16
    .i16
    ldx #(BSP_STRIDE - 2)
:   txa
    sta a:BSP_ORD, x
    dex
    dex
    bpl :-
    ldy #2
@outer:
    .a16
    .i16
    ldx a:BSP_ORD, y
    stx z:P_T0                          ; the key object
    lda a:BSP_VK, x
    sta z:P_T1                          ; its depth
    tyx
@inner:
    .a16
    .i16
    cpx #0
    beq @place
    phx
    lda a:BSP_ORD - 2, x
    tax
    lda a:BSP_VK, x
    plx
    cmp z:P_T1
    bcc @place
    beq @place
    lda a:BSP_ORD - 2, x
    sta a:BSP_ORD, x
    dex
    dex
    bra @inner
@place:
    .a16
    .i16
    lda z:P_T0
    sta a:BSP_ORD, x
    iny
    iny
    cpy #BSP_STRIDE
    bcc @outer
    rts

; --- bsp_pick: stage one out-of-date object's frame for the next VBlank -------
; Object 0 (the player) first, then the others nearest-first. In/out A16 I16.
bsp_pick:
    .a16
    .i16
    lda z:UP_ROWS
    bne @done                           ; the last one has not gone out yet
    ldx #0
    jsr bsp_try
    bcs @done
    ldy #0
@k:
    .a16
    .i16
    ldx a:BSP_ORD, y
    phy
    jsr bsp_try
    ply
    bcs @done
    iny
    iny
    cpy #BSP_STRIDE
    bcc @k
@done:
    .a16
    .i16
    rts

; bsp_try: X = object * 2. Carry SET when an upload was staged. A flip-only
; change needs no tiles and is simply adopted. In/out A16 I16. Clobbers A, Y,
; P_T0, P_T1; X kept.
bsp_try:
    .a16
    .i16
    lda a:BSP_WANT, x
    cmp #BSP_NONE
    beq @no
    eor a:BSP_HAVE, x
    beq @no
    and #(BSP_NONE - BSP_FLIP)
    bne @need
    lda a:BSP_WANT, x
    sta a:BSP_HAVE, x
@no:
    .a16
    .i16
    clc
    rts
@need:
    .a16
    .i16
    lda a:BSP_WANT, x
    sta a:BSP_HAVE, x
    xba
    and #255
    sta z:P_T0                          ; the tier
    lda a:BSP_ROW, x
    sta z:P_T1                          ; the directory row
    asl
    asl
    asl
    sec
    sbc z:P_T1                          ; row * 7
    clc
    adc z:P_T0
    sta z:P_T1
    asl
    asl
    asl
    asl
    asl
    clc
    adc z:P_T1                          ; * 33 angles
    sta z:P_T1
    lda a:BSP_HAVE, x
    and #(BSP_FLIP - 1)                ; the angle
    clc
    adc z:P_T1
    asl
    asl                                 ; four bytes per directory row
    phx
    tax
    lda f:bsp_dir_bin, x
    clc
    adc #ES_R_BSP_FRAMES_T0_ADDR
    sta z:UP_SRC
    lda f:bsp_dir_bin + 2, x
    and #255
    clc
    adc #ES_R_BSP_FRAMES_T0_BANK
    sta z:UP_BANK
    plx
    lda a:bsp_slot_tile, x
    asl
    asl
    asl
    asl                                 ; 16 VRAM words per tile
    clc
    adc #ES_V_BSP_CHR
    sta z:UP_VADDR
    lda z:P_T0
    asl
    tay
    lda a:bsp_tier_rowb, y
    sta z:UP_ROWB
    lda a:bsp_tier_rows, y
    sta z:UP_ROWS
    sec
    rts

; --- bsp_draw: this feature's OAM block, from the frames the slots hold ----
; In/out A16 I16. Clobbers A, X, Y and the draw scratch.
bsp_draw:
    .a16
    .i16
    ; park all 36 entries (X = 0, Y = 240, tile 0) and clear their hi bits:
    ; a parked sprite must be SMALL — a 32x32 at Y = 240 wraps onto line 0
    ; (only the entries LAST frame filled: the rest are still parked)
    lda z:D_N
    beq @parked
    dec a
    asl
    asl
    tax
:   lda #(240 << 8)
    sta a:BSP_OAM + 0, x
    stz a:BSP_OAM + 2, x
    dex
    dex
    dex
    dex
    bpl :-
@parked:
    .a16
    .i16
    ldx #(BSP_N * 6 - 2)
:   stz a:BSP_HIB, x                   ; every entry small, x bit 8 clear
    dex
    dex
    bpl :-
    stz z:D_N
    ldy #0
@obj:
    .a16
    .i16
    ldx a:BSP_ORD, y
    phy
    jsr bsp_draw_car
    ply
    iny
    iny
    cpy #BSP_STRIDE
    bcc @obj
    ; ---- pack the entries' two bits each into the hi table, four a byte ----
    ; WIDTH-RISK: one A8 window around the whole loop, a balanced sep/rep;
    ; the indices stay 16-bit.
    ldx #0
    ldy #0
    sep #$20
    .a8
@pack:
    .a8
    .i16
    lda a:BSP_HIB + 3, x
    asl
    asl
    ora a:BSP_HIB + 2, x
    asl
    asl
    ora a:BSP_HIB + 1, x
    asl
    asl
    ora a:BSP_HIB + 0, x
    sta a:BSP_OAM_HI, y
    inx
    inx
    inx
    inx
    iny
    cpy #(BSP_N * 6 / 4)
    bcc @pack
    rep #$20
    .a16
    rts

; bsp_draw_car: X = object * 2. In/out A16 I16.
; WIDTH-RISK: OAM bytes are written in A8 windows, each a balanced sep/rep;
; the index registers stay 16-bit throughout. The phx inside the sprite loop
; is pulled on BOTH arms (@skip pulls nothing because it is taken before the
; push).
bsp_draw_car:
    .a16
    .i16
    lda a:BSP_WANT, x
    cmp #BSP_NONE
    bne :+
    rts
:   .a16
    .i16
    lda a:BSP_HAVE, x
    cmp #BSP_NONE
    bne :+
    rts
:   .a16
    .i16
    and #BSP_FLIP
    sta z:D_FLIP
    lda a:BSP_HAVE, x
    xba
    and #255
    asl
    tay                                 ; tier * 2
    lda a:BSP_SX, x
    sec
    sbc a:bsp_tier_ax, y
    sta z:D_X
    lda a:BSP_SY, x
    sec
    sbc a:bsp_tier_ay, y
    dec a                               ; OAM y is drawn one line later
    sta z:D_Y
    lda a:bsp_slot_tile, x
    sta z:D_TILE
    txa                                 ; object * 2 = the palette field
    ora #(2 << 4)                       ; priority 2
    ldx z:D_FLIP
    beq :+
    ora #(1 << 6)                       ; H flip
:   .a16
    .i16
    sta z:D_ATTR
    lda a:bsp_tier_cnt, y
    sta z:P_T1                          ; sprites in this tier's layout
    lda a:bsp_tier_spr, y
    tax                                 ; this tier's first record
@spr:
    .a16
    .i16
    lda z:D_FLIP
    beq @nf
    lda a:bsp_spr_tab + 1, x
    bra @hx
@nf:
    .a16
    .i16
    lda a:bsp_spr_tab + 0, x
@hx:
    .a16
    .i16
    and #255
    clc
    adc z:D_X
    sta z:P_RX                          ; the sprite's x (signed)
    clc
    adc #32
    cmp #((1 << 8) + 32)
    bcs @skip                           ; wholly off the left or right edge
    lda a:bsp_spr_tab + 2, x
    and #255
    clc
    adc z:D_Y
    sta z:P_RY
    cmp #224
    bcs @skip
    phx
    lda z:D_N
    asl
    asl
    tay                                 ; this entry's offset in the low table
    sep #$20
    .a8
    lda z:P_RX
    sta a:BSP_OAM + 0, y
    lda z:P_RY
    sta a:BSP_OAM + 1, y
    rep #$20
    .a16
    lda a:bsp_spr_tab + 3, x
    and #255
    clc
    adc z:D_TILE                        ; 9-bit tile number
    sep #$20
    .a8
    sta a:BSP_OAM + 2, y
    xba
    and #1                              ; the name-table bit
    ora z:D_ATTR
    sta a:BSP_OAM + 3, y
    rep #$20
    .a16
    ; ---- this entry's hi bits: size << 1 | x bit 8 (packed by bsp_draw) ---
    lda a:bsp_spr_tab + 4, x
    and #1
    asl
    sta z:P_T0
    lda z:P_RX
    xba
    and #1
    ora z:P_T0
    ldy z:D_N
    sep #$20
    .a8
    sta a:BSP_HIB, y
    rep #$20
    .a16
    inc z:D_N
    plx
@skip:
    .a16
    .i16
    txa
    clc
    adc #5
    tax
    dec z:P_T1
    beq @sdone
    jmp @spr                            ; (bne is out of range)
@sdone:
    .a16
    .i16
    rts

; --- bsp_nmi: copy the staged frame into its slot (VBlank) -----------------
; CONTRACT bsp_nmi
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   in:       UP_ROWS / UP_SRC / UP_BANK / UP_VADDR / UP_ROWB
;             (staged by bsp_pick)
;   out:      the staged tile rows written to the object's VRAM slot (one GP-DMA per
;             row: a slot's rows are 16 tiles apart in VRAM); UP_ROWS cleared
;   clobbers: A, X, Y, N, Z, C, and the channel's $43xx file
;   assumes:  VBlank. It programs its own VMAIN and VMADD
;   tail:     rts
bsp_nmi:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "bsp_nmi"
    ; ---- the staged frame ----------------------------------------------------
    lda z:UP_ROWS
    beq @none
    sta z:UP_NCNT
    lda #$80
    sta a:$2115                         ; VMAIN: +1 word after the high byte
    lda #ES_H_BSP_Q_DMAP
    sta a:BSP_REGS + 0
    lda #ES_H_BSP_Q_BBAD
    sta a:BSP_REGS + 1
    lda z:UP_BANK
    sta a:BSP_REGS + 4
@row:
    .a8
    .i16
    rep #$20
    .a16
    lda z:UP_VADDR
    sta a:$2116
    clc
    adc #(1 << 8)                       ; the next tile row: 16 tiles on
    sta z:UP_VADDR
    lda z:UP_SRC
    sta a:BSP_REGS + 2
    clc
    adc z:UP_ROWB                       ; a frame's rows are contiguous
    sta z:UP_SRC
    lda z:UP_ROWB
    sta a:BSP_REGS + 5                 ; DAS — re-armed EVERY row
    sep #$20
    .a8
    lda #(1 << ES_H_BSP_Q_CH)
    sta a:$420B
    dec z:UP_NCNT
    bne @row
    stz z:UP_ROWS
    stz z:UP_ROWS + 1
@none:
    .a8
    .i16
    rts

; --- tables ------------------------------------------------------------------
; A slot is 8 x 6 tiles. Slots 0..3 tile the first OBJ name table two across;
; slots 4 and 5 open the second.
bsp_slot_tile:
    .word 0 * 16 + 0, 0 * 16 + 8, 6 * 16 + 0, 6 * 16 + 8
    .word (1 << 8) + 0, (1 << 8) + 8
; per tier: bytes per tile row, tile rows, the ground point's pixel
bsp_tier_rowb:
    .word 8 * 32, 8 * 32, 6 * 32, 4 * 32, 4 * 32, 2 * 32, 2 * 32
bsp_tier_rows:
    .word 6, 6, 4, 4, 2, 2, 2
bsp_tier_ax:
    .word BSP_T0_ANCHOR_X, BSP_T1_ANCHOR_X, BSP_T2_ANCHOR_X
    .word BSP_T3_ANCHOR_X, BSP_T4_ANCHOR_X, BSP_T5_ANCHOR_X
    .word BSP_T6_ANCHOR_X
bsp_tier_ay:
    .word BSP_T0_ANCHOR_Y, BSP_T1_ANCHOR_Y, BSP_T2_ANCHOR_Y
    .word BSP_T3_ANCHOR_Y, BSP_T4_ANCHOR_Y, BSP_T5_ANCHOR_Y
    .word BSP_T6_ANCHOR_Y
; per tier: sprites in its layout, and where its records start below
bsp_tier_cnt:
    .word 6, 6, 3, 1, 2, 1, 1
bsp_tier_spr:
    .word bsp_s64 - bsp_spr_tab, bsp_s64 - bsp_spr_tab
    .word bsp_s48 - bsp_spr_tab, bsp_s32 - bsp_spr_tab
    .word bsp_s3216 - bsp_spr_tab, bsp_s16 - bsp_spr_tab
    .word bsp_s16 - bsp_spr_tab
; sprite records: dx, dx when H-flipped, dy, tile offset in the slot, large?
bsp_spr_tab:
bsp_s64:                               ; 64 x 48: two 32x32 over four 16x16
    .byte  0, 32,  0,  0, 1
    .byte 32,  0,  0,  4, 1
    .byte  0, 48, 32, 64, 0
    .byte 16, 32, 32, 66, 0
    .byte 32, 16, 32, 68, 0
    .byte 48,  0, 32, 70, 0
bsp_s48:                               ; 48 x 32: a 32x32 and two 16x16
    .byte  0, 16,  0,  0, 1
    .byte 32,  0,  0,  4, 0
    .byte 32,  0, 16, 36, 0
bsp_s32:                               ; 32 x 32
    .byte  0,  0,  0,  0, 1
bsp_s3216:                             ; 32 x 16: two 16x16
    .byte  0, 16,  0,  0, 0
    .byte 16,  0,  0,  2, 0
bsp_s16:                               ; 16 x 16
    .byte  0,  0,  0,  0, 0
