; =============================================================================
; copytest.asm — the run, the copies, and what a dead run leaves behind
; =============================================================================
; HOW A DEAD RUN IS SHOWN, from the most to the least that is still alive:
;   1. the CPU runs but is lost (a loop, a stray BRK): the NMI's watchdog or
;      the BRK vector goes straight to the result screen (ct_dead);
;   2. the CPU is stopped: the card stays, its COLOUR names the part, and the
;      record in battery RAM (written BEFORE the part ran) names it too;
;   3. the console starts again, by itself or by hand: the boot reads the
;      record first, shows it and halts. Nothing ever runs twice.
; A copy that goes wrong but comes back is noted and the run goes on.
;
; Every routine is A16 / I16, DB = 0, D = 0 in and out unless it says so.

; ---- DP words (ES_CT_DP) ---------------------------------------------------------
CT_MODE    = ES_CT_DP + 0           ; u8: 0 = cards, 1 = the demo's own NMI
CT_INCOPY  = ES_CT_DP + 1           ; u8: a copy is running (a nested NMI only counts)
CT_ARMCOPY = ES_CT_DP + 2           ; u16: copies still to make, one per NMI
CT_STEP    = ES_CT_DP + 4           ; u16: the part running, 0..CT_NSTEPS-1
CT_COPIES  = ES_CT_DP + 6           ; u16: copies made in this part
; TICK: ok — the watchdog's and the cards' NMI counter; nothing moves by it
CT_NMIS    = ES_CT_DP + 8           ; u16: NMIs, ever
CT_HEART   = ES_CT_DP + 10          ; u16: NMIs since the main thread last moved
CT_GUARDED = ES_CT_DP + 12          ; u16: non-zero = the watchdog runs
CT_INI     = ES_CT_DP + 14          ; u8: INIDISP for the cards
CT_SCMR    = ES_CT_DP + 15          ; u8: SCMR for this part's copies
CT_T0      = ES_CT_DP + 16          ; u16 x 4: main-thread scratch
CT_T1      = ES_CT_DP + 18
CT_T2      = ES_CT_DP + 20
CT_T3      = ES_CT_DP + 22
CT_PTR     = ES_CT_DP + 24          ; 3 B: the check's source pointer
CT_BTILE   = CT_PTR                 ; u16: the big font's first tile, while drawing
CT_PLK     = ES_CT_DP + 27          ; u8: plant only: the kind armed for this part
CT_T4      = ES_CT_DP + 28          ; u16: main-thread scratch
CT_T5      = ES_CT_DP + 30          ; u16: the NMI's copy pointer
.assert 32 <= ES_CT_DP_SIZE, error, "ct_dp outgrew its claim"

; ---- the record (battery RAM) -----------------------------------------------------
CTX       = ES_G_CT_REC_LONG
CTX_MAGIC = 0                       ; "CTST"
CTX_VER   = 4                       ; u16: CT_VERSION
CTX_STATE = 6                       ; u16: CTS_*
CTX_STEP  = 8                       ; u16: the part about to run / running
CTX_NSTEP = 10                      ; u16: its complement (a torn write is not a record)
CTX_BOOTS = 12                      ; u16: boots that found this record
CTX_REASON = 14                     ; u16: CTR_*
CTX_REV   = 16                      ; u8 x 3: $4210, $213E, $213F low nibbles; u8 0
CTX_RES   = 32                      ; CT_NSTEPS x 16 B:
CTR_RESULT = 0                      ;   u16: CTV_*
CTR_COPIES = 2                      ;   u16: copies made (1 D: pictures shown)
CTR_DAS    = 4                      ;   u16: DAS after the last copy (0 = it counted down)
CTR_A1T    = 6                      ;   u16: A1T after it (source + $1000)
CTR_BAD    = 8                      ;   u16: VRAM words that differ from the source
CTR_OVER   = 10                     ;   u16: guard words overwritten
CTR_AUX    = 12                     ;   u16 x 2: 1 A: the GSU picture's CRC;
                                    ;   1 D: GOBJ_ERR, label cells lost
CT_VERSION = $0101
CTS_RUN  = 1
CTS_DONE = 2
CTS_STOP = 3
CTR_NONE = 0
CTR_WATCH = 1                       ; the watchdog: the main thread stopped
CTR_BRK  = 2                        ; BRK / COP
CTR_EMU  = 3                        ; an emulation-mode interrupt
CTR_BOOT = 4                        ; found unfinished at boot
CTV_NONE = 0
CTV_RUN  = 1
CTV_OK   = 2
CTV_BAD  = 3
CT_NSTEPS = 9
CT_SCENE  = 3                       ; part 1 D
.assert CTX_RES + CT_NSTEPS * 16 <= ES_G_CT_REC_SIZE, error, "the record outgrew its claim"

; TICK: ok — card lengths in NMIs (PAL shows them 20% longer); nothing moves by them
CT_HOLD_PART = 50                   ; parts A-C: ~0.8 s each
CT_HOLD_TEST = 78                   ; tests 2-6: 1.3 s each
CT_LEAD      = 15                   ; the card is up this long before its first copy
CT_NCOPY     = 30                   ; copies a part, one per VBlank
CT_HOLD_INTRO = 80
; TICK: ok — the demo's length in NMIs (10 s NTSC, 12 s PAL)
CT_SCENE_FRAMES = 10 * 60
CT_SCENE_MIN_SHOWN = CT_SCENE_FRAMES / 2 ; pictures the fixed demo must show
; TICK: ok — a guard window in NMIs (2 s NTSC); only how long the verdict takes changes
CT_WATCH = 120

CT_BIG = 128                        ; the big font's first tile on the cards
CT_BIG_HUD = (ES_V_CT_BIG - ES_V_TEXT_CHR) / 8 ; and in the demo's HUD
CT_ATTR = 1 << 13                   ; BG3 palette 0, priority
CT_COPY_BYTES = ES_G_GOBJ_ATLAS_BUF_BYTES
CT_TGT_WORDS   = CT_COPY_BYTES / 2
CT_GUARD       = ES_V_CT_TARGET + CT_TGT_WORDS
CT_GUARD_WORDS = ES_V_CT_TARGET_WORDS - CT_TGT_WORDS
.assert CT_GUARD_WORDS >= CT_TGT_WORDS, error, "the guard is as long as the copy"
.assert ES_V_CT_TARGET = ES_V_GOBJ_CHR, error, "the copy under test writes where the demo's does"
CT_GUARD_WORD = $5AA5
CT_FILL_WORD  = $FFFF

.define CT_RGB(r, g, b) ((r) | ((g) << 5) | ((b) << 10))

; =============================================================================
; boot
; =============================================================================
MAIN:
    .a16
    .i16
    ; ---- the GSU off BEFORE its RAM is read (a reset can land mid-job) ----
    sep #$20
    .a8
    stz a:$3030                     ; SFR low: GO = 0
    lda a:$3031                     ; SFR high: the STOP flag read away
    lda #GOBJ_CFGR_MASK
    sta a:$3037                     ; CFGR: IRQ masked
    lda #ES_G_GOBJ_ATLAS_SCMR
    sta a:$303A                     ; SCMR: RAN = RON = 0
    rep #$20
    .a16
    ldx #0
:   stz z:ES_CT_DP, x
    inx
    inx
    cpx #ES_CT_DP_SIZE
    bcc :-
    jsr ct_rec_valid
    bcs @fresh
    ; ---- a record: show it, never run again ----------------------------------
    lda f:CTX + CTX_BOOTS
    inc a
    sta f:CTX + CTX_BOOTS
    lda f:CTX + CTX_STEP
    sta z:CT_STEP
    lda f:CTX + CTX_STATE
    cmp #CTS_DONE
    bne :+
    jmp ct_show_end
:   cmp #CTS_STOP
    beq :+
    lda #CTR_BOOT
    sta f:CTX + CTX_REASON
    lda #CTS_STOP
    sta f:CTX + CTX_STATE
:   jmp ct_show_stop
@fresh:
    .a16
    jsr ct_rec_new
    jsr ct_run
    lda #CTS_DONE
    sta f:CTX + CTX_STATE
    jmp ct_show_end

; CONTRACT ct_rec_valid
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      C = 0: a record of this version, whole; C = 1: none
;   clobbers: A, N, Z, C
;   tail:     rts
ct_rec_valid:
    .a16
    .i16
    lda f:CTX + CTX_MAGIC
    cmp #('C' | ('T' << 8))
    bne @no
    lda f:CTX + CTX_MAGIC + 2
    cmp #('S' | ('T' << 8))
    bne @no
    lda f:CTX + CTX_VER
    cmp #CT_VERSION
    bne @no
    lda f:CTX + CTX_STEP
    cmp #CT_NSTEPS
    bcs @no
    eor #$FFFF
    cmp f:CTX + CTX_NSTEP
    bne @no
    lda f:CTX + CTX_STATE
    beq @no
    cmp #(CTS_STOP + 1)
    bcs @no
    clc
    rts
@no:
    .a16
    sec
    rts

; CONTRACT ct_rec_new
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      an empty record, part 0 about to run (the magic last)
;   clobbers: A, X, N, Z, C
;   tail:     rts
ct_rec_new:
    .a16
    .i16
    lda #0
    sta f:CTX + CTX_MAGIC
    ldx #4
:   sta f:CTX, x
    inx
    inx
    cpx #(CTX_RES + CT_NSTEPS * 16)
    bcc :-
    sep #$20
    .a8
    lda a:$4210
    and #$0F
    sta f:CTX + CTX_REV + 0
    lda a:$213E
    and #$0F
    sta f:CTX + CTX_REV + 1
    lda a:$213F
    and #$0F
    sta f:CTX + CTX_REV + 2
    rep #$20
    .a16
    lda #CT_VERSION
    sta f:CTX + CTX_VER
    lda #$FFFF
    sta f:CTX + CTX_NSTEP
    lda #CTS_RUN
    sta f:CTX + CTX_STATE
    lda #('C' | ('T' << 8))
    sta f:CTX + CTX_MAGIC
    lda #('S' | ('T' << 8))
    sta f:CTX + CTX_MAGIC + 2
    rts

; CONTRACT ct_begin
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = the part about to run
;   out:      CT_STEP and the record say so, its result = RUN
;   clobbers: A, X, N, Z, C
;   assumes:  RAN = 0 (the RAM is the 65816's)
;   tail:     rts
ct_begin:
    .a16
    .i16
    sta z:CT_STEP
    stz z:CT_COPIES
    sta f:CTX + CTX_STEP
    eor #$FFFF
    sta f:CTX + CTX_NSTEP
    jsr ct_rec_x
    lda #CTV_RUN
    sta f:CTX + CTX_RES + CTR_RESULT, x
.ifdef CT_PLANT
    ; the plant's two bytes sit below the record: the part and the kind
    sep #$20
    .a8
    stz z:CT_PLK
    lda f:CTP_PART
    cmp z:CT_STEP
    bne :+
    lda f:CTP_KIND
    sta z:CT_PLK
:   rep #$20
    .a16
.endif
    rts

; X = the current part's result row (A16 I16; clobbers A)
ct_rec_x:
    .a16
    .i16
    lda z:CT_STEP
    asl a
    asl a
    asl a
    asl a
    tax
    rts

; =============================================================================
; the run
; =============================================================================
ct_run:
    .a16
    .i16
    lda #0
    jsr ct_begin
    jsr ct_gsu_picture              ; the SuperFX draws one picture first, so
                                    ;   every copy has a real one to move
    lda #0
    jsr ct_part                     ; 1 A: gsu_demo's own copy
    lda #1
    jsr ct_part                     ; 1 B: the picture's address
    lda #2
    jsr ct_part                     ; 1 C: SCMR = the fixed demo's copy
    lda #CT_SCENE
    jsr ct_begin
    jsr ct_scene                    ; 1 D: the fixed demo
    lda #4
    jsr ct_part                     ; 2: the old register order
    lda #5
    jsr ct_part                     ; 3: from ROM
    lda #6
    jsr ct_part                     ; 4: channel 4
    lda #7
    jsr ct_part                     ; 5: channel 5
    lda #8
    jmp ct_part                     ; 6: the old gobj_copy

; --- ct_gsu_picture: gopoly_arm's first job, without its copy ---------------
; The picture (copytest_ref.py's P8, a golden CRC) lands in the atlas buffer at
; $70:3000; the program image below it is what part 1 A copies ($70:2000).
ct_gsu_picture:
    .a16
    .i16
    ldx #0
:   stz z:ES_GOBJ_CTL, x
    inx
    inx
    cpx #ES_GOBJ_CTL_SIZE
    bcc :-
    ldx #0
:   stz z:ES_GOP_ST, x
    inx
    inx
    cpx #ES_GOP_ST_SIZE
    bcc :-
    sep #$20
    .a8
    lda #1
    sta z:GOBJ_CLSR                 ; 21.48 MHz, as the demo
    rep #$20
    .a16
    jsr gobj_arm
    sep #$20
    .a8
    ldx #0
:   lda f:gopoly_bin, x
    sta f:GOP_LONG + GSU_ORG, x
    inx
    cpx #GSU_SIZE
    bne :-
    ldx #0
:   lda a:ct_params, x
    sta f:GOP_LONG + GSU_PARAMS, x
    inx
    cpx #GOP_PARAMS_BYTES
    bne :-
    rep #$20
    .a16
    lda #ES_G_GOBJ_ATLAS_B0
    sta f:GOP_LONG + GSU_P_BUF
    lda #0
    ldx #GSU_FRAME
    jsr gobj_run_sync               ; bounded: C = 1 leaves GOBJ_ERR set
    ldx #0
    jsr gobj_crc_ram
    sta f:CTX + CTX_RES + CTR_AUX   ; part 0's row
    lda z:GOBJ_ERR
    sta f:CTX + CTX_RES + CTR_AUX + 2
    rts

; CONTRACT ct_part
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       A = a copy part (not CT_SCENE)
;   out:      its card shown, its CT_NCOPY copies made in VBlank by the NMI,
;             VRAM checked, its result recorded
;   clobbers: A, X, Y, N, Z, C
;   tail:     rts
ct_part:
    .a16
    .i16
    jsr ct_begin
    jsr ct_part_card
    lda #CT_LEAD
    jsr ct_frames
    ; ---- the copies: the NMI makes one a VBlank -------------------------------
    lda z:CT_STEP
    tax
    sep #$20
    .a8
    lda a:ct_scmr_tab, x
    sta z:CT_SCMR
    rep #$20
    .a16
    lda #CT_NCOPY
    sta z:CT_ARMCOPY
:   jsr ct_frame
    lda z:CT_ARMCOPY
    bne :-
    lda z:CT_STEP
    ldy #(CT_HOLD_TEST - CT_LEAD - CT_NCOPY)
    cmp #CT_SCENE
    bcs :+
    ldy #(CT_HOLD_PART - CT_LEAD - CT_NCOPY)
:   tya
    jsr ct_frames
    jmp ct_part_check

ct_scmr_tab:                        ; SCMR per part (RAN = RON = 0 in all)
    .byte $01, $01                  ; 1 A, 1 B: gsu_demo's (BG order, 128 high)
    .repeat CT_NSTEPS - 2
    .byte ES_G_GOBJ_ATLAS_SCMR      ; from 1 C on: the demo's sprite mode
    .endrepeat

; --- the copy's result: the registers, the target, the guard ------------------
ct_part_check:
    .a16
    .i16
    jsr ct_rec_x
    lda z:CT_COPIES
    sta f:CTX + CTX_RES + CTR_COPIES, x
    phx
    lda z:CT_STEP
    asl a
    tax
    lda a:ct_dma_tab, x             ; the part's channel register base
    tay
    plx
    lda a:5, y
    sta f:CTX + CTX_RES + CTR_DAS, x
    lda a:2, y
    sta f:CTX + CTX_RES + CTR_A1T, x
    jsr ct_blank                    ; VRAM reads: forced blank, NMI off
    lda #ES_V_CT_TARGET
    sta a:$2116                     ; VMADD (loads the read prefetch)
    lda a:$2139                     ; word 0 comes back twice after a VMADD
                                    ;   write (fullsnes "2139h"): drop one
    lda z:CT_STEP
    asl a
    tax
    lda a:ct_src_tab, x
    sta z:CT_PTR
    lda a:ct_bank_tab, x
    sep #$20
    .a8
    sta z:CT_PTR + 2
    rep #$20
    .a16
    stz z:CT_T0
    ldy #0
@v:
    .a16
    lda a:$2139
    cmp [CT_PTR], y
    beq :+
    inc z:CT_T0
:   iny
    iny
    cpy #CT_COPY_BYTES
    bne @v
    stz z:CT_T1                     ; the guard follows the target
    ldy #CT_GUARD_WORDS
@g:
    .a16
    lda a:$2139
    cmp #CT_GUARD_WORD
    beq :+
    inc z:CT_T1
:   dey
    bne @g
    jsr ct_rec_x
    lda z:CT_T0
    sta f:CTX + CTX_RES + CTR_BAD, x
    lda z:CT_T1
    sta f:CTX + CTX_RES + CTR_OVER, x
    ora z:CT_T0
    ora f:CTX + CTX_RES + CTR_DAS, x
    bne @bad
    lda z:CT_COPIES
    cmp #CT_NCOPY
    bne @bad
    lda #CTV_OK
    bra @put
@bad:
    .a16
    lda #CTV_BAD
@put:
    .a16
    sta f:CTX + CTX_RES + CTR_RESULT, x
    rts

; the channel each part uses, its source and its bank (part CT_SCENE: unused)
CT_R1 = $4300 + ES_D_CT_C1_CH * 16
CT_R4 = $4300 + ES_D_CT_C4_CH * 16
CT_R5 = $4300 + ES_D_CT_C5_CH * 16
CT_SRC_A  = ES_G_GOBJ_ATLAS_B0 - $1000   ; $70:2000, gsu_demo's canvas address
CT_SRC    = ES_G_GOBJ_ATLAS_B0           ; $70:3000
CT_ROMSRC = ES_R_GOPOLY_BIN_ADDR + $1000 ; 4 KB of ROM
.assert CT_SRC_A = $2000, error, "part 1 A copies from gsu_demo's canvas address"
ct_dma_tab:  .word CT_R1, CT_R1, CT_R1, 0, CT_R1, CT_R1, CT_R4, CT_R5, CT_R5
ct_src_tab:  .word CT_SRC_A, CT_SRC, CT_SRC, 0, CT_SRC, CT_ROMSRC, CT_ROMSRC, CT_ROMSRC, CT_SRC
ct_bank_tab: .word ES_G_GOBJ_ATLAS_BANK, ES_G_GOBJ_ATLAS_BANK, ES_G_GOBJ_ATLAS_BANK, 0
             .word ES_G_GOBJ_ATLAS_BANK, ES_R_GOPOLY_BIN_BANK, ES_R_GOPOLY_BIN_BANK, ES_R_GOPOLY_BIN_BANK
             .word ES_G_GOBJ_ATLAS_BANK
ct_copy_tab: .word ct_copy_1a, ct_copy_1b, ct_copy_1b, ct_no_scene
             .word ct_copy_2, ct_copy_3, ct_copy_4, ct_copy_5, ct_copy_6

; =============================================================================
; the copies under test (A8 I16 DB=0, X = 0; from the NMI, in VBlank)
; =============================================================================
; WIDTH-RISK: A8 I16 in and out. gsu.asm's gsu_nmi_collect, store for store:
; VMAIN, VMADD, A1T, DAS (X, 16-bit), A1B, DMAP, BBAD (bytes), MDMAEN.
.macro CT_COPY_V1 regs, dmap, bbad, ch, bank, addr
    .a8
    .i16
    lda #$80
    sta a:$2115
    rep #$20
    .a16
    lda #ES_V_CT_TARGET
    sta a:$2116
    ldx #addr
    stx a:regs + 2
    ldx #CT_COPY_BYTES
    stx a:regs + 5
    sep #$20
    .a8
    lda #bank
    sta a:regs + 4
    lda #dmap
    sta a:regs + 0
    lda #bbad
    sta a:regs + 1
    lda #(1 << ch)                  ; CHANNEL-LINT: ok — ch is an ES_D_CT_C<n>_CH at every use of the macro
    sta a:$420B
    rts
.endmacro

; WIDTH-RISK: A8 I16 in and out. gsu_obj's gobj_copy as it was when it died
; (c2580ef1), store for store: VMAIN, A1B, DMAP + BBAD (one 16-bit store),
; A1T, VMADD, DAS, MDMAEN.
.macro CT_COPY_V2 regs, dmap, bbad, ch, bank, addr
    .local b1, put
    .a8
    .i16
    lda #$80
    sta a:$2115
    lda #bank
    sta a:regs + 4
    rep #$20
    .a16
    lda #((bbad << 8) | dmap)
    sta a:regs + 0
    cpx #0
    beq b1
    lda #ES_G_GOBJ_ATLAS_B1
    bra put
b1: lda #addr
put:
    sta a:regs + 2
    lda #ES_V_CT_TARGET
    sta a:$2116
    lda #CT_COPY_BYTES
    sta a:regs + 5
    sep #$20
    .a8
    lda #(1 << ch)                  ; CHANNEL-LINT: ok — ch is an ES_D_CT_C<n>_CH at every use of the macro
    sta a:$420B
    rts
.endmacro

ct_copy_1a: CT_COPY_V1 CT_R1, ES_D_CT_C1_DMAP, ES_D_CT_C1_BBAD, ES_D_CT_C1_CH, ES_G_GOBJ_ATLAS_BANK, CT_SRC_A
ct_copy_1b: CT_COPY_V1 CT_R1, ES_D_CT_C1_DMAP, ES_D_CT_C1_BBAD, ES_D_CT_C1_CH, ES_G_GOBJ_ATLAS_BANK, CT_SRC
ct_copy_2:  CT_COPY_V2 CT_R1, ES_D_CT_C1_DMAP, ES_D_CT_C1_BBAD, ES_D_CT_C1_CH, ES_G_GOBJ_ATLAS_BANK, CT_SRC
ct_copy_3:  CT_COPY_V2 CT_R1, ES_D_CT_C1_DMAP, ES_D_CT_C1_BBAD, ES_D_CT_C1_CH, ES_R_GOPOLY_BIN_BANK, CT_ROMSRC
ct_copy_4:  CT_COPY_V2 CT_R4, ES_D_CT_C4_DMAP, ES_D_CT_C4_BBAD, ES_D_CT_C4_CH, ES_R_GOPOLY_BIN_BANK, CT_ROMSRC
ct_copy_5:  CT_COPY_V2 CT_R5, ES_D_CT_C5_DMAP, ES_D_CT_C5_BBAD, ES_D_CT_C5_CH, ES_R_GOPOLY_BIN_BANK, CT_ROMSRC
ct_copy_6:  CT_COPY_V2 CT_R5, ES_D_CT_C5_DMAP, ES_D_CT_C5_BBAD, ES_D_CT_C5_CH, ES_G_GOBJ_ATLAS_BANK, CT_SRC

; =============================================================================
; the vectors
; =============================================================================
; WIDTH-RISK: interrupt entry from ANY context; explicit widths, full push and
; pull. Cards mode: the watchdog, INIDISP, and one copy under test when armed.
; Demo mode: the watchdog, then the engine's own sm_nmi_core.
; An NMI that lands inside a copy (or inside the demo's hook) — a copy that
; ran on past the VBlank — only counts, so nothing can nest twice.
ct_nmi:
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
    plb                             ; DB = 0
    lda a:$4210                     ; RDNMI: acknowledge
    rep #$20
    .a16
    inc z:CT_NMIS
    lda z:CT_GUARDED
    beq @on
    inc z:CT_HEART
    cmp z:CT_HEART
    bcs @on
    lda #CTR_WATCH
    jmp ct_dead                     ; the main thread has not moved: the result
@on:
    .a16
    sep #$20
    .a8
    lda z:CT_INCOPY
    bne @out
    lda z:CT_MODE
    beq @cards
    rep #$30
    .a16
    .i16
    pld
    plb
    ply
    plx
    pla
    jmp sm_nmi_core                 ; the engine's NMI, as the demo runs it
@cards:
    .a8
    lda z:CT_INI
    sta a:$2100                     ; REG-LINT: ok $2100 — the cards own the display; no scene_mgr NMI runs in this mode
    rep #$20
    .a16
    lda z:CT_ARMCOPY
    beq @out16
    dec z:CT_ARMCOPY
    lda z:CT_STEP
    asl a
    tax
    lda a:ct_copy_tab, x
    sta z:CT_T5
    sep #$20
    .a8
    lda #1
    sta z:CT_INCOPY
    lda z:CT_SCMR
    sta a:$303A                     ; as the demo's VBlank does before its copy
    ldx #0                          ; buffer 0
.ifdef CT_PLANT
    jsr ct_plant_copy
.endif
    jsr ct_copy_go
.ifdef CT_PLANT
    jsr ct_plant_after
.endif
    stz z:CT_INCOPY
    rep #$20
    .a16
    inc z:CT_COPIES
@out16:
    .a16
@out:
    rep #$30
    .a16
    .i16
    pld
    plb
    ply
    plx
    pla
    rti
ct_copy_go:
    .a8
    .i16
    jmp (CT_T5)

; WIDTH-RISK: BRK / COP from any width; an emulation-mode interrupt first
; goes back to native (8-bit everything, no bank pushed).
ct_dead_emu:
    clc
    xce
    rep #$30
    .a16
    .i16
    lda #CTR_EMU
    bra ct_dead
ct_dead_brk:
    rep #$30
    .a16
    .i16
    lda #CTR_BRK
; --- ct_dead: the run is over; A = CTR_*. Nothing it had is trusted ----------
ct_dead:
    .a16
    .i16
    sei
    tay
    ldx #SYS_STACK_TOP
    txs
    lda #0
    tcd
    sep #$20
    .a8
    pha
    plb
    jsr ct_all_off
    rep #$20
    .a16
    tya
    sta f:CTX + CTX_REASON
    lda #CTS_STOP
    sta f:CTX + CTX_STATE
    lda f:CTX + CTX_STEP
    sta z:CT_STEP
    jmp ct_show_stop

; CONTRACT ct_all_off
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      NMI, HDMA and the display off; the GSU stopped, its IRQ masked,
;             Game Pak RAM the 65816's
;   clobbers: A, N, Z
;   tail:     rts
ct_all_off:
    .a8
    .i16
    stz a:$4200
    lda a:$4210                     ; no stale NMI on the next enable
    stz a:$420C
    lda #$80
    sta a:$2100                     ; REG-LINT: ok $2100 — forced blank while the screen is rebuilt, NMI off
    stz a:$3030                     ; SFR low: GO = 0
    lda a:$3031                     ; SFR high: the STOP flag read away
    lda #GOBJ_CFGR_MASK
    sta a:$3037
    lda #ES_G_GOBJ_ATLAS_SCMR
    sta a:$303A
    sta z:GOBJ_SCMR
    stz z:GOBJ_BUSY
    stz z:GOBJ_READY
    stz z:GOBJ_LOCK
    stz z:CT_MODE
    stz z:CT_INCOPY
    stz z:CT_GUARDED
    stz z:CT_GUARDED + 1
    stz z:CT_ARMCOPY
    stz z:CT_ARMCOPY + 1
    rts

; =============================================================================
; waiting
; =============================================================================
ct_frame:                           ; one NMI; the watchdog's heartbeat
    .a16
    .i16
    stz z:CT_HEART
    lda z:CT_NMIS
:   wai
    cmp z:CT_NMIS
    beq :-
    rts

ct_frames:                          ; A = NMIs to wait (>= 1)
    .a16
    .i16
    sta z:CT_T0
:   jsr ct_frame
    dec z:CT_T0
    bne :-
    rts

ct_blank:                           ; NMI off, forced blank, VMAIN = word step
    .a16
    .i16
    sep #$20
    .a8
    stz a:$4200
    lda a:$4210
    lda #$80
    sta a:$2100                     ; REG-LINT: ok $2100 — forced blank with NMI off, to reach VRAM
    sta a:$2115
    rep #$20
    .a16
    rts

; =============================================================================
; the cards
; =============================================================================
; CONTRACT ct_card_open
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       CT_STEP (the colour), or C = 1: the white end card
;   out:      forced blank; Mode 1, BG3 only; fonts, an empty map, the target
;             filled and the guard set, the card's colours
;   clobbers: A, X, Y, N, Z, C
;   tail:     rts
ct_card_open:
    .a16
    .i16
    php
    jsr ct_blank
    sep #$20
    .a8
    stz a:$420C
    lda #SB_MODE_TOP
    sta a:$2105                     ; Mode 1, BG3 priority
    lda #SB_TM_TOP
    sta a:$212C                     ; BG3 only
    lda #ES_V_CT_MAP_SC_BASE
    sta a:$2109
    lda #ES_V_CT_CHR_NBA
    sta a:$210C
    stz a:$2111
    stz a:$2111
    stz a:$2112
    stz a:$2112
    rep #$20
    .a16
    ; ---- the target and the guard behind it ------------------------------------
    lda #ES_V_CT_TARGET
    sta a:$2116
    lda #CT_FILL_WORD
    ldx #CT_TGT_WORDS
:   sta a:$2118
    dex
    bne :-
    lda #CT_GUARD_WORD
    ldx #CT_GUARD_WORDS
:   sta a:$2118
    dex
    bne :-
    ; ---- fonts and an empty map -------------------------------------------------
    ldx #ES_V_CT_CHR
    ldy #.loword(font_bin)
    lda #^font_bin
    jsr text_upload_font
    ldx #(ES_V_CT_CHR + CT_BIG * 8)
    jsr ct_big_upload
    lda #CT_ATTR
    ldx #ES_V_CT_MAP
    ldy #ES_V_CT_MAP_WORDS
    jsr text_clear_map
    lda #ES_V_CT_MAP
    sta z:CT_T2                     ; where ct_big / ct_small write
    lda #CT_ATTR
    sta z:CT_T1                     ; and in what palette
    lda #CT_BIG
    sta z:CT_BTILE
    ; ---- the colours: 0 = the card, 1 = outline, 3 = ink ------------------------
    plp
    bcs @white
    lda z:CT_STEP
    asl a
    tax
    ldy a:ct_colour_tab, x
    ldx #$0000                      ; black outline
    lda #$7FFF                      ; white ink
    bra @pal
@white:
    .a16
    ldy #$7FFF
    ldx #$7FFF
    lda #$0000
@pal:
    .a16
    sta z:CT_T0
    sep #$20
    .a8
    lda #ES_C_CT_PAL
    sta a:$2121
    rep #$20
    .a16
    tya
    jsr ct_cg
    txa
    jsr ct_cg
    txa
    jsr ct_cg
    lda z:CT_T0
ct_cg:                              ; A16: one colour word to CGDATA
    .a16
    sep #$20
    .a8
    sta a:$2122
    xba
    sta a:$2122
    rep #$20
    .a16
    rts

ct_big_upload:                      ; X = the VRAM word address (forced blank)
    .a16
    .i16
    stx a:$2116
    ldx #0
:   lda a:ct_big_bin, x
    sta a:$2118
    inx
    inx
    cpx #CT_BIG_BYTES
    bcc :-
    rts
CT_BIG_BYTES = 59 * 64
.assert CT_BIG * 8 + CT_BIG_BYTES / 2 <= ES_V_CT_CHR_WORDS, error, "the fonts outgrew their claim"
.assert CT_BIG_BYTES / 2 <= ES_V_CT_BIG_WORDS, error, "the big font outgrew its claim in the demo scene"

ct_card_show:                       ; the display on, NMI and the watchdog on
    .a16
    .i16
    sep #$20
    .a8
    lda #$0F
    sta z:CT_INI
    lda #$81
    sta a:$4200                     ; NMITIMEN: NMI + auto-joypad, as the demo
    rep #$20
    .a16
    stz z:CT_HEART
    lda #CT_WATCH
    sta z:CT_GUARDED
    jmp ct_frame

; CONTRACT ct_big
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   in:       Y = a 0-terminated string in bank 0 (' '..'Z', <= 14), A = the
;             map row of its top half, CT_T2 = the map, CT_T1 = the attribute
;   out:      the string centred in 16 x 16 glyphs
;   clobbers: A, X, Y, N, Z, C, CT_T0, CT_T3
;   assumes:  forced blank, VMAIN = word step
;   tail:     rts
ct_big:
    .a16
    .i16
    jsr ct_row_addr
    sty z:CT_T3
    jsr ct_len                      ; X = the length
    stx z:CT_T0
    lda #16
    sec
    sbc z:CT_T0                     ; the first cell
    clc
    adc z:CT_T4
    sta z:CT_T4
    ldx #0                          ; the top halves, then the bottom ones
@half:
    .a16
    lda z:CT_T4
    sta a:$2116
    clc
    adc #32
    sta z:CT_T4
    ldy z:CT_T3
@ch:
    .a16
    lda a:0, y                      ; WIDTH-LINT: ok — A16 word read, low byte used
    and #$00FF
    beq @end
    sec
    sbc #' '
    asl a
    asl a
    clc
    adc z:CT_BTILE
    sta z:CT_T0
    txa
    clc
    adc z:CT_T0
    ora z:CT_T1
    sta a:$2118
    inc a
    sta a:$2118
    iny
    bra @ch
@end:
    .a16
    inx
    inx
    cpx #4
    bcc @half
    rts

; CONTRACT ct_small: as ct_big, 8 x 8 glyphs, <= 28 characters
ct_small:
    .a16
    .i16
    jsr ct_row_addr
    sty z:CT_T3
    jsr ct_len
    txa
    lsr a
    sta z:CT_T0
    lda #16
    sec
    sbc z:CT_T0
    clc
    adc z:CT_T4
    sta a:$2116
    ldy z:CT_T3
@ch:
    .a16
    lda a:0, y                      ; WIDTH-LINT: ok — A16 word read, low byte used
    and #$00FF
    beq @end
    sec
    sbc #' '
    ora z:CT_T1
    sta a:$2118
    iny
    bra @ch
@end:
    .a16
    rts

ct_row_addr:                        ; A = a row -> CT_T4 = its VRAM address
    .a16
    .i16
    asl a
    asl a
    asl a
    asl a
    asl a
    clc
    adc z:CT_T2
    sta z:CT_T4
    rts

ct_len:                             ; Y = a string -> X = its length
    .a16
    .i16
    ldx #0
:   lda a:0, y                      ; WIDTH-LINT: ok — A16 word read, low byte used
    and #$00FF
    beq :+
    iny
    inx
    bra :-
:   rts

; the running part's label on its card: "TEST n OF 6", and "PART x" in test 1
ct_part_card:
    .a16
    .i16
    clc
    jsr ct_card_open
    lda z:CT_STEP
    asl a
    tax
    ldy a:ct_test_tab, x
    lda #10
    jsr ct_big
    lda z:CT_STEP
    asl a
    tax
    ldy a:ct_part_tab, x
    beq :+
    lda #14
    jsr ct_big
:   jmp ct_card_show

; --- STOPPED AT: the saved part, on its colour, for good -----------------------
ct_show_stop:
    .a16
    .i16
    ldy #.loword(s_stopped)
    bra ct_verdict

; --- the end: ALL 6 TESTS WORKED, or the first test that went wrong -----------
ct_show_end:
    .a16
    .i16
    ldx #0
    stz z:CT_STEP
@find:
    .a16
    lda f:CTX + CTX_RES + CTR_RESULT, x
    cmp #CTV_OK
    bne @wrong
    txa
    clc
    adc #16
    tax
    inc z:CT_STEP
    lda z:CT_STEP
    cmp #CT_NSTEPS
    bcc @find
    sec
    jsr ct_card_open
    ldy #.loword(s_all)
    lda #9
    jsr ct_big
    ldy #.loword(s_worked)
    lda #13
    jsr ct_big
    ldy #.loword(s_off)
    lda #19
    jsr ct_small
    bra ct_halt
@wrong:
    .a16
    ldy #.loword(s_wrong)
; Y = the first line: then the test, the part, the colour, what it tested
ct_verdict:
    .a16
    .i16
    phy
    clc
    jsr ct_card_open
    ply
    lda #5
    jsr ct_big
    lda z:CT_STEP
    asl a
    tax
    ldy a:ct_short_tab, x
    lda #9
    jsr ct_big
    lda z:CT_STEP
    asl a
    tax
    ldy a:ct_part_tab, x
    beq :+
    lda #12
    jsr ct_big
:   lda z:CT_STEP
    asl a
    tax
    ldy a:ct_name_tab, x
    lda #16
    jsr ct_big
    lda z:CT_STEP
    asl a
    tax
    ldy a:ct_what_tab, x
    lda #21
    jsr ct_small
; --- the last screen: the display on, every interrupt off, for good -----------
ct_halt:
    .a16
    .i16
    sei
    sep #$20
    .a8
    stz a:$4200
    lda #$0F
    sta a:$2100                     ; REG-LINT: ok $2100 — the last screen; no NMI runs any more
:   bra :-

; =============================================================================
; part 1 D: the fixed demo
; =============================================================================
; gsu_m7_demo's MAIN, step for step, for CT_SCENE_FRAMES, flying itself: the
; pads are never looked at. The label sits in its HUD band; the demo's own
; readouts are dropped (the queue is emptied before every NMI).
ct_scene:
    .a16
    .i16
    clc
    jsr ct_card_open
    ldy #.loword(s_t1)
    lda #7
    jsr ct_big
    ldy #.loword(s_watch)
    lda #12
    jsr ct_big
    ldy #.loword(s_shapes)
    lda #16
    jsr ct_big
    jsr ct_card_show
    lda #CT_HOLD_INTRO
    jsr ct_frames
    ; ---- the demo's boot, forced blank, NMI for the watchdog alone ------------
    jsr ct_blank
    sep #$20
    .a8
    lda #$80
    sta z:CT_INI
    sta a:$4200                     ; auto-read off: mtap_init requires it, and
:   lda a:$4212                     ;   one already under way must end first
    and #1
    bne :-
    rep #$20
    .a16
    stz z:CT_HEART
    lda #(CT_WATCH * 3)             ; the enter is ~50 frames without a heartbeat
    sta z:CT_GUARDED
    jsr sm_init
    jsr input_init
    jsr input2_init
    jsr mtap_init
    jsr fade_init
    jsr text_dp_init
    ldx #(SCENE_FLY * 2)
    jsr (sm_enter_tab, x)
    jsr ct_scene_label
    jsr ct_label_sum
    sta z:CT_T1                     ; the label, as it reads back now
    sep #$20
    .a8
    lda #1
    sta z:CT_MODE                   ; the engine's NMI behind the watchdog
    lda #$81
    sta a:$4200                     ; NMITIMEN: NMI + auto-joypad
    cli                             ; the GSU's STOP interrupt (CFGR armed it)
    jsr fade_start_in               ; called in A8 (fade_start_in is .a8)
    rep #$20
    .a16
    lda #CT_WATCH
    sta z:CT_GUARDED
    stz z:CT_COPIES                 ; the frame
@loop:
    .a16
    stz z:CT_HEART
    jsr input_read
    jsr ct_autopilot
.ifdef CT_PLANT
    jsr ct_plant_scene_main
.endif
    jsr sm_tick
    stz z:ES_TXT_Q                  ; the demo's HUD readouts stay off
    jsr fade_tick
    jsr sm_frame_sync
    inc z:CT_COPIES
    lda z:CT_COPIES
    cmp #CT_SCENE_FRAMES
    bcc @loop
    ; ---- out: everything off, then what it did -------------------------------
    sei
    sep #$20
    .a8
    jsr ct_all_off
    lda #$80
    sta a:$2115
    rep #$20
    .a16
    jsr ct_label_sum
    eor z:CT_T1
    sta z:CT_T0                     ; 0: the label survived (no copy ran on)
    jsr ct_rec_x
    lda z:GOBJ_SHOWN
    sta f:CTX + CTX_RES + CTR_COPIES, x
    lda z:GOBJ_CRC_RAM
    eor z:GOBJ_CRC_VRAM             ; the first picture, checked at its enter
    sta f:CTX + CTX_RES + CTR_BAD, x
    lda z:CT_T0
    sta f:CTX + CTX_RES + CTR_OVER, x
    lda z:GOBJ_ERR
    sta f:CTX + CTX_RES + CTR_AUX, x
    lda z:GOP_HALT
    sta f:CTX + CTX_RES + CTR_AUX + 2, x
    ora z:GOBJ_ERR
    ora z:CT_T0
    ora f:CTX + CTX_RES + CTR_BAD, x
    bne @bad
    lda z:GOBJ_SHOWN
    cmp #CT_SCENE_MIN_SHOWN
    bcc @bad
    lda #CTV_OK
    bra @put
@bad:
    .a16
    lda #CTV_BAD
@put:
    .a16
    sta f:CTX + CTX_RES + CTR_RESULT, x
    jmp gobj_arm                    ; the GSU's registers as part 1 C had them

; back and forward again (32 frames a leg, 64 px), with a slow sway of a few
; poses: the camera never passes the shapes, so some are always in view
ct_autopilot:
    .a16
    .i16
    stz z:ES_INP_PRESS              ; no button does anything
    ldx #JOY_DOWN
    lda z:CT_COPIES
    and #32
    beq :+
    ldx #JOY_UP
:   stx z:ES_INP_CUR
    lda z:CT_COPIES
    and #14
    bne @straight                        ; one turn step every 16 frames
    ldx #JOY_LEFT
    lda z:CT_COPIES
    clc
    adc #32
    and #64
    beq :+
    ldx #JOY_RIGHT
:   txa
    ora z:ES_INP_CUR
    sta z:ES_INP_CUR
@straight:
    .a16
    rts

ct_scene_label:                     ; the label in the demo's HUD (forced blank)
    .a16
    .i16
    sep #$20
    .a8
    lda #$80
    sta a:$2115
    rep #$20
    .a16
    ldx #ES_V_CT_BIG
    jsr ct_big_upload
    lda #fly::TXT_ATTR
    ldx #ES_V_TEXT_MAP
    ldy #ES_V_TEXT_MAP_WORDS
    jsr text_clear_map
    lda #ES_V_TEXT_MAP
    sta z:CT_T2
    lda #fly::TXT_ATTR
    sta z:CT_T1
    lda #CT_BIG_HUD
    sta z:CT_BTILE
    ldy #.loword(s_t1)
    lda #1
    jsr ct_big
    ldy #.loword(s_flying)
    lda #3
    jmp ct_small
.assert CT_BIG_HUD + CT_BIG_BYTES / 16 <= 1024, error, "the HUD's big font is past BG3's tile numbers"

ct_label_sum:                       ; A = a sum over the label's three rows
    .a16
    .i16
    lda #(ES_V_TEXT_MAP + 32)
    sta a:$2116
    lda a:$2139                     ; the prefetch's double read
    lda #0
    ldx #96
:   clc
    adc a:$2139
    xba
    dex
    bne :-
    rts

; =============================================================================
; the plants (the proof build only): the part and the kind come from the two
; bytes above the record, so one ROM proves every part
; =============================================================================
.ifdef CT_PLANT
CTP_PART = CTX + $FE                ; u8
CTP_KIND = CTX + $FF                ; u8: 0 none
PLK_HANG  = 1                       ; the code never comes back, NMI alive
PLK_DEAD  = 2                       ; the CPU stops: nothing runs any more
PLK_OVER  = 3                       ; the copy runs on 64 KB, then comes back
PLK_RESET = 4                       ; a jump to RESET
PLK_BRK   = 5                       ; a stray BRK
PLK_ENDLESS = 6                     ; a copy that never ends
; TICK: ok — the proof build's fault lands two seconds into the demo; nothing moves by it
CT_PLANT_FRAME = 120                ; part 1 D

ct_plant_copy:                      ; A8 I16: before the copy
    .a8
    .i16
    lda z:CT_PLK
    beq ct_plant_ret
    cmp #PLK_OVER
    beq ct_plant_ret
    cmp #PLK_ENDLESS
    beq ct_plant_ret
ct_plant_do:
    .a8
    cmp #PLK_HANG
    bne :+
@hang:
    bra @hang
:   cmp #PLK_DEAD
    bne :+
    stz a:$4200
    stp
:   cmp #PLK_RESET
    bne :+
    jmp RESET
:   brk
    .byte 0
ct_plant_ret:
    .a8
    rts

ct_plant_after:                     ; A8 I16: after it (DAS is 0: 64 KB more)
    .a8
    .i16
    lda z:CT_PLK
    cmp #PLK_OVER
    beq @over
    cmp #PLK_ENDLESS
    bne ct_plant_ret
    stz a:$4200
    ldx z:CT_STEP
@more:
    lda a:ct_chbit_tab, x
    sta a:$420B
    bra @more
@over:
    ldx z:CT_STEP
    lda a:ct_chbit_tab, x
    sta a:$420B
    rts
ct_chbit_tab: .byte 2, 2, 2, 2, 2, 2, $10, $20, $20

ct_plant_scene_nmi:                 ; A8 I16, in the demo's hook, after its copy
    .a8
    .i16
    php
    lda z:CT_PLK
    cmp #PLK_OVER
    beq :+
    cmp #PLK_ENDLESS
    bne @nmi_ret
:   ldx z:CT_COPIES
    cpx #CT_PLANT_FRAME
    bne @nmi_ret
    jsr ct_plant_after
@nmi_ret:
    plp
    rts

ct_plant_scene_main:                ; A16 I16, in the demo's loop
    .a16
    .i16
    lda z:CT_COPIES
    cmp #CT_PLANT_FRAME
    bne @main_ret
    sep #$20
    .a8
    jsr ct_plant_copy
    rep #$20
@main_ret:
    .a16
    rts
.endif

; =============================================================================
; the words (bank 0): big lines <= 14 characters, small ones <= 28
; =============================================================================
ct_colour_tab:
    .word CT_RGB 14, 14, 14         ; 1 A gray
    .word CT_RGB 13, 6, 1           ; 1 B brown
    .word CT_RGB 29, 11, 20         ; 1 C pink
    .word CT_RGB 9, 19, 31          ; 1 D sky blue
    .word CT_RGB 1, 17, 3           ; 2 green
    .word CT_RGB 2, 4, 24           ; 3 blue
    .word CT_RGB 30, 13, 0          ; 4 orange
    .word CT_RGB 14, 2, 21          ; 5 purple
    .word CT_RGB 29, 26, 2          ; 6 yellow
ct_name_tab:
    .word s_gray, s_brown, s_pink, s_sky, s_green, s_blue, s_orange, s_purple, s_yellow
ct_test_tab:
    .word s_t1, s_t1, s_t1, s_t1, s_t2, s_t3, s_t4, s_t5, s_t6
ct_short_tab:
    .word s_s1, s_s1, s_s1, s_s1, s_s2, s_s3, s_s4, s_s5, s_s6
ct_part_tab:
    .word s_pa, s_pb, s_pc, s_pd, 0, 0, 0, 0, 0
ct_what_tab:
    .word s_w0, s_w1, s_w2, s_w3, s_w4, s_w5, s_w6, s_w7, s_w8
s_t1: .byte "TEST 1 OF 6", 0
s_t2: .byte "TEST 2 OF 6", 0
s_t3: .byte "TEST 3 OF 6", 0
s_t4: .byte "TEST 4 OF 6", 0
s_t5: .byte "TEST 5 OF 6", 0
s_t6: .byte "TEST 6 OF 6", 0
s_s1: .byte "TEST 1", 0
s_s2: .byte "TEST 2", 0
s_s3: .byte "TEST 3", 0
s_s4: .byte "TEST 4", 0
s_s5: .byte "TEST 5", 0
s_s6: .byte "TEST 6", 0
s_pa: .byte "PART A", 0
s_pb: .byte "PART B", 0
s_pc: .byte "PART C", 0
s_pd: .byte "PART D", 0
s_gray:   .byte "GRAY", 0
s_brown:  .byte "BROWN", 0
s_pink:   .byte "PINK", 0
s_sky:    .byte "SKY BLUE", 0
s_green:  .byte "GREEN", 0
s_blue:   .byte "BLUE", 0
s_orange: .byte "ORANGE", 0
s_purple: .byte "PURPLE", 0
s_yellow: .byte "YELLOW", 0
s_watch:   .byte "WATCH FOR", 0
s_shapes:  .byte "FLYING SHAPES", 0
s_flying:  .byte "SHAPES SHOULD BE FLYING", 0
s_stopped: .byte "STOPPED AT", 0
s_wrong:   .byte "WENT WRONG:", 0
s_all:     .byte "ALL 6 TESTS", 0
s_worked:  .byte "WORKED", 0
s_off:     .byte "LEAVE IT ON 10 MORE SECONDS", 0
s_w0: .byte "THE WORKING DEMO'S COPY", 0
s_w1: .byte "PICTURE ADDRESS 3000", 0
s_w2: .byte "SPRITE DRAWING MODE", 0
s_w3: .byte "THE FIXED DEMO", 0
s_w4: .byte "THE OLD REGISTER ORDER", 0
s_w5: .byte "FROM ROM, CHANNEL 1", 0
s_w6: .byte "FROM ROM, CHANNEL 4", 0
s_w7: .byte "FROM ROM, CHANNEL 5", 0
s_w8: .byte "THE OLD COPY, CHANNEL 5", 0
