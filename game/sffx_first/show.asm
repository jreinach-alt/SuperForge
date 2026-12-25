; =============================================================================
; show.asm - stage 6: 600 pictures of the nave on a fixed path
; =============================================================================
; The scene is sffx_hall's (fly.asm). This plays its pad from a table in stage 6 and
; is out of the way when the owner flies.
;
; At six pictures of the path it stops building lists until that picture is on the
; screen and the chip is idle, and sums the frame store it is still in: 32,768
; bytes, which takes about three display frames, too long to do in passing. Then it
; reads the picture back from where it is shown, VRAM and CGRAM, a piece in every
; VBlank (read_nmi), and compares it with that store. The picture on the screen
; just stands for half a second. The pictures those stops make late are not counted
; (US_SKIP).
;
; EVERY WAIT HERE ENDS. A job has sffx_view's limit; everything else that could keep a
; picture from the screen (an upload that is late every time and starts again, a
; start that is refused) is caught by watch: a second without a new picture.
; TICK: ok -- the path is counted in PICTURES
.scope show

enter:
    .a16
    .i16
    stz z:US_CPI
    stz z:US_HOLD
    stz z:US_SNAP
    stz z:US_SKIP
    stz z:US_SEEN
    stz z:US_STILL
    stz z:US_BACK
    stz z:US_STALL
    jmp fly::enter

exit:
    .a16
    .i16
    jmp fly::exit

tick:
    .a16
    .i16
    jsr watch
    bcc @moving
    lda z:US_FREE
    bne :+
    jmp stands
:   sta z:US_STALL                  ; the owner's flight: back to the result
    jmp leave
@moving:
    .a16
    lda z:US_FREE
    beq :+
    jmp fly::tick                   ; the pad's; START leaves
:   lda z:fly::US_ARMED
    bne @running
    inc z:fly::US_ARMED             ; as fly::tick does it
    jsr fly::sfv_start
    lda #fly::SFV_V_BOTTOM
    jsr irq_arm_v
    sep #$20
    .a8
    lda #((1 << 7) | (1 << 5) | 1)  ; NMI + V-IRQ + auto-joypad
    sta a:$4200
    rep #$20
    .a16
@running:
    .a16
    lda z:fly::ES_SFV_PROB
    beq :+
    jmp broke
:   ; ---- the stops made late what they made late ----------------------------------
    lda z:US_HOLD
    cmp #2
    bne :+
    ldx z:US_CPI                    ; (already the next one)
    lda f:hall_checks - 2, x
    clc
    adc #4                          ; two pictures after the stop it runs again
    cmp z:fly::ES_SFV_SHOWN
    bcs :+
    lda f:fly::ES_SFV_DIAG_LONG + fly::SFV_D_SLOW
    sec
    sbc z:US_SNAP
    clc
    adc z:US_SKIP
    sta z:US_SKIP
    stz z:US_HOLD
:   ; ---- a picture to check? --------------------------------------------------------
    lda z:fly::ES_SFV_GO
    clc
    adc z:fly::ES_SFV_READY
    sta z:US_CNT                    ; lists built = the number of the next
    ldx z:US_CPI
    lda f:hall_checks, x
    inc a
    cmp z:US_CNT
    bne @fly
    jmp check
@fly:
    .a16
    jsr line
    jsr fly::sfv_can_build
    bcs @out
    ldx #0                          ; the path: (up to picture, pad)
:   lda f:hall_path, x
    cmp z:US_CNT
    beq @next
    bcs @found
@next:
    .a16
    inx
    inx
    inx
    inx
    bra :-
@found:
    .a16
    lda f:hall_path + 2, x
    sta z:fly::US_PAD
    jsr fly::fly_step
    lda z:fly::ES_SFV_GO
    and #1
    jsr sffx_dl_begin
    jsr fly::fly_list
    jsr sffx_dl_end
    jsr fly::sfv_submit
@out:
    .a16
    rts

; "STAGE 6: PICTURE 000 OF 600" over the picture
line:
    .a16
    .i16
    lda z:fly::ES_SFV_TEXTON
    bne @out
    ldx #0
    ldy #0
:   lda f:line_text, x
    and #$00FF
    clc
    adc #fly::T_CHAR
    phx
    tyx
    sta f:fly::ES_SFV_TEXT_LONG + fly::SFV_COL0 * 2, x
    plx
    iny
    iny
    inx
    cpx #28
    bcc :-
    lda z:fly::ES_SFV_SHOWN
    ldx #0
@digit:
    .a16
    ldy #'0' - 1
:   iny
    sec
    sbc f:hundreds, x
    bcs :-
    adc f:hundreds, x               ; (C = 0)
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    tya
    clc
    adc #fly::T_CHAR
    sta f:fly::ES_SFV_TEXT_LONG + (fly::SFV_COL0 + 17) * 2, x
    pla
    inx
    inx
    cpx #6
    bcc @digit
    lda #1
    sta z:fly::ES_SFV_TEXTON
@out:
    .a16
    rts
hundreds:
    .word 100, 10, 1
line_text:
    .byte "STAGE 6: PICTURE 000 OF 600 "

; Wait for the picture, sum its store, compare. Out of tick
check:
    .a16
    .i16
    lda z:US_BACK
    beq :+
    jmp read_back
:   lda z:US_HOLD
    cmp #1
    beq :+
    lda #1
    sta z:US_HOLD
    lda f:fly::ES_SFV_DIAG_LONG + fly::SFV_D_SLOW
    sta z:US_SNAP
:   jsr line
    jsr fly::sfv_next               ; its list may still wait for the chip
    lda z:fly::ES_SFV_READY
    ora z:fly::ES_SFV_BUSY
    bne @out
    lda z:fly::ES_SFV_SHOWN
    cmp z:fly::ES_SFV_GO
    bne @out
    dec a                           ; the picture; its store is its number's
    and #1
    jsr status::sum_store
    lda z:US_CPI
    asl a
    adc #FX_CHECKS                  ; C = 0: the index is small
    tax
    jsr status::compare_sum
    bcs @wrong
    stz z:US_PIECE                  ; the store is right: is the screen?
    lda #1
    sta z:US_BACK
@out:
    .a16
    rts
@wrong:
    .a16
    jsr status::say_wrong_picture
fail:
    .a16
    .i16
    jsr status::fail
leave:
    .a16
    .i16
    sep #$20
    .a8
    SM_SWITCH "FLY", "STATUS"
    rep #$20
    .a16
    rts

; no new picture for FR_STILL display frames, or no piece of one read back
stands:
    .a16
    .i16
    lda z:US_BACK
    bne :+
    jsr status::say_not_shown
    bra fail
:   jsr status::say_unread
    bra fail

; C = 1: nothing has moved for FR_STILL display frames. Once a tick. Clobbers A
watch:
    .a16
    .i16
    lda z:fly::ES_SFV_SHOWN
    cmp z:US_SEEN
    beq :+
    sta z:US_SEEN
    stz z:US_STILL
:   inc z:US_STILL
    lda z:US_STILL
    cmp #FR_STILL
    rts

; ---- the shown picture, back from VRAM and CGRAM ----------------------------------
; A piece: where it is in the frame store, where in its region (words), bytes, and
; which region: 0 this buffer's own tiles, 1 the shared ones, 2 the palette. 4,096
; bytes leave a VBlank window that carries 5,120 a wide margin.
.define FR_PIECE(from, region, bytes) (region) * (SHARED_AT) + (from), (from) / 2, bytes, region
SHARED_AT = fly::SFV_X_TILES * 64
pieces:
    .word FR_PIECE  0 << 12, 0, 1 << 12
    .word FR_PIECE  1 << 12, 0, 1 << 12
    .word FR_PIECE  2 << 12, 0, 1 << 12
    .word FR_PIECE  3 << 12, 0, 1 << 12
    .word FR_PIECE  4 << 12, 0, 1 << 12
    .word FR_PIECE  5 << 12, 0, SHARED_AT - (5 << 12)
    .word FR_PIECE  0 << 12, 1, 1 << 12
    .word FR_PIECE  1 << 12, 1, 1 << 12
    .word FR_PIECE  2 << 12, 1, fly::SFV_Z_TILES * 64 - (2 << 12)
    .word fly::SFV_PIX_BYTES, 0, fly::SFV_PAL_BYTES, 2
pieces_end:

; from sm_nmi_hook, after sfv_nmi: nothing is being uploaded while this has work, so
; the VBlank channel is free. A8 I16 in and out
read_nmi:
    .a8
    .i16
    lda z:US_BACK
    cmp #1
    beq :+
    rts
:   ldx z:US_PIECE
    rep #$20
    .a16
    lda f:pieces + 4, x
    sta a:fly::SFV_VQ_REGS + 5
    lda #.loword(ES_FR_BACK)
    sta a:fly::SFV_VQ_REGS + 2
    lda f:pieces + 6, x
    beq @own
    dec a
    beq @shared
    sep #$20
    .a8
    stz a:$2121                     ; CGRAM from word 0, low byte first
    lda #$80                        ; CHANNEL-LINT: ok — B to A, one register, for a read-back only
    sta a:fly::SFV_VQ_REGS + 0
    lda #$3B                        ; CGDATAREAD
    bra @fire
@own:
    .a16
    phx
    lda z:fly::ES_SFV_SHOWN         ; the picture is SHOWN - 1
    dec a
    and #1
    asl a
    tax
    lda f:fly::sfv_excl_tab, x
    plx
    bra @vram
@shared:
    .a16
    lda #fly::ES_V_SFV_CHR_Z
@vram:
    .a16
    clc
    adc f:pieces + 2, x
    pha                             ; WIDTH-RISK: A16 push, A16 pull
    sep #$20
    .a8
    lda #$80
    sta a:$2115
    rep #$20
    .a16
    pla
    sta a:$2116
    lda a:$2139                     ; the first read gives what was fetched before
    sep #$20
    .a8
    lda #$81                        ; CHANNEL-LINT: ok — B to A, two registers, for a read-back only
    sta a:fly::SFV_VQ_REGS + 0
    lda #$39                        ; VMDATALREAD
@fire:
    .a8
    sta a:fly::SFV_VQ_REGS + 1
    lda #ES_FR_BACK_BANK
    sta a:fly::SFV_VQ_REGS + 4
    lda #(1 << fly::ES_H_SFV_VQ_CH)
    sta a:$420B
    rep #$20
    .a16
    jsr fly::sfv_vcount
    cmp #225
    sep #$20
    .a8
    bcc :+                          ; it ran out of VBlank: again next time
    lda #2
    sta z:US_BACK
:   rts

; tick, while US_BACK is set: compare the piece that is here, ask for the next
read_back:
    .a16
    .i16
    lda z:US_BACK
    cmp #2
    beq :+
    rts
:   lda #1
    sta z:US_BACK
    stz z:US_STILL
    ldx z:US_PIECE
    lda f:pieces + 4, x
    sta z:US_NUM                    ; bytes
    lda #$FFFF
    sta z:US_WANT
    lda f:pieces + 6, x
    cmp #2
    bne :+
    lsr z:US_WANT                   ; a colour has 15 bits
:   lda z:fly::ES_SFV_SHOWN
    dec a
    and #1
    asl a
    phx                             ; WIDTH-RISK: I16 push, I16 pull
    tax
    lda f:fly::sfv_bank_tab, x
    sta z:US_BANK
    lda f:fly::sfv_src_tab, x
    plx
    sta z:US_LO
    clc
    adc f:pieces + 0, x
    tay                             ; the store's address of it
    phb                             ; WIDTH-RISK: 8-bit push and pulls of DB
    pei (US_BANK)
    plb                             ; the bank; its high byte stays pushed
    ldx #0
:   lda f:ES_FR_BACK_LONG, x
    and z:US_WANT
    cmp a:0, y
    bne @differs
    inx
    inx
    iny
    iny
    cpx z:US_NUM
    bcc :-
    sep #$20
    .a8
    pla
    rep #$20
    .a16
    plb
    lda z:US_PIECE
    clc
    adc #8
    sta z:US_PIECE
    cmp #pieces_end - pieces
    bcs @whole
    rts
@differs:
    .a16
    sta z:US_GOT
    lda a:0, y
    sta z:US_WANT
    sep #$20
    .a8
    pla
    rep #$20
    .a16
    plb
    tya                             ; where: bytes from the store's start
    sec
    sbc z:US_LO
    sta z:US_LO
    jsr status::say_shown_wrong
    jmp fail
@whole:                             ; ---- the next stop ---------------------------
    .a16
    stz z:US_BACK
    ldx z:US_CPI
    inx
    inx
    stx z:US_CPI
    lda #2
    sta z:US_HOLD
    cpx #HALL_CHECK_BYTES
    bcs :+
    rts
:   lda z:US_SNAP                   ; all 600: how many were late? Judged at the end
    sec
    sbc z:US_SKIP
    sta z:US_LATE
    jsr status::say_pictures
    lda #7
    sta z:US_STAGE
    jmp leave

; the chip reported an error, did not answer, or a list did not fit
broke:
    .a16
    .i16
    jsr status::say_broke
    jmp fail

    HALL_PATH_TABLES
.endscope
