; =============================================================================
; play scene — one rotozoom, two CPUs, the measured difference on screen
; =============================================================================
; The image pipeline, one image at a time:
;
;   DRAW     into the BACK bitmap. SA-1 mode: one sa1_call(sa1d_job) and the
;            S-CPU only polls. CPU mode: SA1D_CPU_SLICE rows per tick on the
;            S-CPU itself, through the same kernel (D = its DP block).
;   PRESENT  when the draw is done AND the previous present has finished:
;            the bitmaps swap, and the NMI hook converts the new front one
;            half per VBlank (character conversion type 1 -> GP-DMA -> CHR).
;   MEASURE  every 4 images, frames per image x10 from the NMI's own frame
;            counter, filed under whichever CPU drew them.
;
; A switches the CPU at the next image boundary (the window restarts).
.scope play
.include "engine_state_play.inc"    ; GENERATED — this scene's map
.include "sa1d_bg.asm"

TS_ANG_BASE = SA1D_ANG_RATE * TS_ONE
TXT_ATTR = (7 << 10) | (1 << 13)    ; BG3 palette 7, priority (over BG1)

HUD_ROW_TITLE = 1
HUD_ROW_SA1   = 23
HUD_ROW_CPU   = 24
HUD_ROW_SPD   = 25
HUD_ROW_NOW   = 26
HUD_VAL_C     = 25                  ; the four digits' column
HUD_LBL_C     = 2
; The console-run lines (docs/notes/sa1.md §9): one pass must be decisive.
;   row 2/3  the sa1 feature's diagnostic record, hex: FLAG = the timeout /
;            refusal bits, BOOT = READY polls, WAIT = the init job's polls,
;            CCPK = the most first-tile polls a conversion needed, CCTO =
;            conversions abandoned on timeout
;   row 4/5  the conversion self-check: MATCH / MISMATCH, and in decimal the
;            checks run, the checks that failed, the last check's bad tiles
HUD_ROW_DGH   = 2
HUD_ROW_DG    = 3
HUD_ROW_CKH   = 4
HUD_ROW_CK    = 5
HUD_DG_C0     = 7                   ; five 4-digit fields, 5 columns apart
HUD_CK_C0     = 17                  ; three, likewise
HUD_SLOTS     = 9                   ; hud_tick's round robin

CHK_FIRST = 8                       ; the automatic check: the 8th image,
CHK_EVERY = 256                     ;   then every 256th (X: on demand)

JOB_IDLE = 0
JOB_DRAW = 1
JOB_DONE = 2                        ; drawn; waiting for the present to free

; --- enter: forced blank + NMI masked (scene_mgr contract) ------------------
enter:
    .a16
    .i16
    jsr sa1d_bg_arm             ; BG1 palette, CHR cleared, the static map
    sep #$20
    .a8
    lda #ES_C_TEXT_PAL
    sta a:$2121                 ; CGADD = the HUD's BG3 palette
    stz a:$2122                 ; colour 0 (transparent)
    stz a:$2122
    stz a:$2122                 ; colour 1: black (the glyph shadow)
    stz a:$2122
    lda #$B5                    ; colour 2: mid grey
    sta a:$2122
    lda #$56
    sta a:$2122
    lda #$FF                    ; colour 3: white
    sta a:$2122
    lda #$7F
    sta a:$2122
    lda #ES_V_SA1D_MAP_SC_BASE
    sta a:$2107                 ; BG1SC: 32x32
    lda #ES_V_TEXT_MAP_SC_BASE
    sta a:$2109                 ; BG3SC
    lda #ES_V_TEXT_CHR_NBA
    sta a:$210C                 ; BG34NBA: BG3 chr
    stz a:$2111                 ; BG3HOFS (write-twice)
    stz a:$2111
    stz a:$2112                 ; BG3VOFS
    stz a:$2112
    lda #$09
    sta a:$2105                 ; BGMODE 1 (BG1 4bpp), BG3 priority high
    lda #$05
    sta a:$212C                 ; TM: BG1 + BG3
    rep #$20
    .a16
    ldx #ES_V_TEXT_CHR
    ldy #.loword(font_bin)
    lda #^font_bin
    jsr text_upload_font
    lda #TXT_ATTR
    ldx #ES_V_TEXT_MAP
    ldy #ES_V_TEXT_MAP_WORDS
    jsr text_clear_map
    ; ---- the static HUD ---------------------------------------------------
    lda #TXT_ATTR
    sta z:ES_TXT_TMP
    sep #$20
    .a8
    lda #^s_title
    sta z:ES_TXT_PTR + 2        ; every string shares the RODATA bank
    rep #$20
    .a16
    lda #.loword(s_title)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_TITLE * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_sa1)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_SA1 * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_cpu)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_CPU * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_spd)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_SPD * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_now)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_NOW * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_dg_hdr)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_DGH * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_dg)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_DG * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_ck_hdr)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_CKH * 32 + HUD_LBL_C)
    jsr puts
    lda #.loword(s_ck_none)
    ldx #(ES_V_TEXT_MAP + HUD_ROW_CK * 32 + HUD_LBL_C)
    jsr puts
    ; ---- state: every word state.toml declares, written before read -------
    stz z:US_CHK_REQ
    stz z:US_CHK_T
    stz z:US_CHK_VM
    stz z:US_CHK_BAD
    stz z:US_CHK_P01
    stz z:US_CHK_P23
    stz z:US_CHK_TILES
    stz z:US_CHK_RUNS
    stz z:US_CHK_FAILS
    stz z:US_SKIPS
    lda a:SA1_DG_FLAGS          ; the SA-1 draws first — unless it never
    and #(SA1_DF_BOOT | SA1_DF_WAIT) ; signed in or its boot job never
    beq :+                      ;   ended (sa1_boot / sa1_wait timed out):
    lda #SA1D_ENG_CPU           ;   then the S-CPU, so the screen still
    bra :++                     ;   runs and the HUD still reports
:   lda #SA1D_ENG_SA1
:   sta z:US_ENG
    stz z:US_REQ
    stz z:US_JOB
    stz z:US_ROWS_LEFT
    stz z:US_FRONT
    stz z:US_PHASE
    stz z:US_ANGF
    stz z:US_N4
    stz z:US_FPI_SA1
    stz z:US_FPI_CPU
    stz z:US_IMAGES
    stz z:US_HUD
    stz z:US_TS_ACC
    stz z:US_TS_STEP
    lda a:ES_SM_FRAME
    sta z:US_T4
    sta z:US_LASTF
    jmp start_image

; --- puts: A = a string's low word (bank already in ES_TXT_PTR+2), X = cell -
puts:
    .a16
    .i16
    sta z:ES_TXT_PTR
    jmp text_puts

exit:
    .a16
    .i16
    rts

; --- tick -------------------------------------------------------------------
tick:
    .a16
    .i16
    ; ---- the angle: one timebase step per frame ELAPSED since the last
    ; tick (an S-CPU-mode tick spans many frames; the turn rate per real
    ; second must not depend on who draws)
    lda a:ES_SM_FRAME
    sec
    sbc z:US_LASTF
    beq ang_done
    cmp #64
    bcc :+
    lda #64                     ; bound the catch-up loop
:   tax
ang_loop:
    .a16
    phx
    TS_STEP z:US_TS_ACC, TS_ANG_BASE
    clc
    adc z:US_ANGF
    sta z:US_ANGF
    plx
    dex
    bne ang_loop
ang_done:
    .a16
    lda a:ES_SM_FRAME
    sta z:US_LASTF
    lda z:ES_INP_PRESS
    and #JOY_A
    beq :+
    lda #1
    sta z:US_REQ
:   lda z:ES_INP_PRESS
    and #JOY_X
    beq :+
    lda #1
    sta z:US_CHK_REQ
:   lda z:US_CHK_REQ            ; a self-check due, and the screen's CHR set
    beq :+                      ;   stable? (no present in flight, and at
    lda z:US_PHASE              ;   least one image presented)
    bne :+
    lda z:US_IMAGES
    beq :+
    jsr check
:   lda z:US_JOB
    cmp #JOB_DRAW
    bne @check_done
    lda z:US_ENG
    beq @cpu_slice
    jsr sa1_poll                ; SA-1 mode: has the job published done?
    bne @hud
    bra @drawn
@cpu_slice:
    .a16
    lda z:US_PHASE              ; the S-CPU draws only once the present has
    bne @hud                    ;   finished: its overrunning tick would hold
    jsr cpu_slice               ;   off the NMI hook between the two halves
    lda z:US_ROWS_LEFT
    bne @hud
@drawn:
    .a16
    lda #JOB_DONE
    sta z:US_JOB
@check_done:
    .a16
    lda z:US_JOB
    cmp #JOB_DONE
    bne @hud
    lda z:US_PHASE              ; the previous present still converting?
    bne @hud
    jsr image_done
@hud:
    .a16
    jmp hud_tick

; --- cpu_slice: SA1D_CPU_SLICE rows on the S-CPU ----------------------------
; THE D RELOCATION IS ONLY SAFE AT $0000. The kernel runs with D = its block
; for the whole image (~12 frames), so NMIs land under it, and sm_nmi_core
; does NOT set D: it reads z:ES_SM_NMI, and the hook (sa1d_present_half,
; text_vblank_commit) its z: state, relative to the interrupted D. The claim
; is pinned at 0 (sa1d_rz/feature.toml); this assert fails the build if it
; ever moves, at both `tcd` sites below.
.assert ES_SA1D_KC = 0, error, "sa1d_kc must be DP $00: the NMI runs on the kernel's D"
cpu_slice:
    .a16
    .i16
    lda #SA1D_CPU_SLICE
    sta z:ES_SA1D_KC + K_ROWS
    lda z:US_ROWS_LEFT
    sec
    sbc #SA1D_CPU_SLICE
    sta z:US_ROWS_LEFT
    phd
    lda #ES_SA1D_KC             ; REG-LINT: ok — the kernel block: plain DP
    tcd                         ;   RAM, and only the kernel runs under it
    jsr rz_rows
    pld
    rts

; --- image_done: swap, present, measure, maybe switch, start the next ------
image_done:
    .a16
    .i16
    lda z:US_FRONT
    eor #1
    sta z:US_FRONT              ; the drawn (back) bitmap is the front now
    lda #1
    sta z:US_PHASE              ; the NMI hook presents it, half per VBlank
    inc z:US_IMAGES
    lda z:US_IMAGES             ; the automatic self-check: this image,
    and #(CHK_EVERY - 1)        ;   once its present has finished
    cmp #CHK_FIRST
    bne :+
    lda #1
    sta z:US_CHK_REQ
:   ; ---- measure: frames for 4 images, x10 / 4 = x5 / 2 -------------------
    lda z:US_N4
    inc a
    sta z:US_N4
    cmp #4
    bcc @switch
    stz z:US_N4
    lda a:ES_SM_FRAME
    tax
    sec
    sbc z:US_T4
    stx z:US_T4
    sta z:ES_TXT_PTR            ; borrowed scratch (no string in flight)
    asl a
    asl a
    clc
    adc z:ES_TXT_PTR            ; x5
    lsr a                       ; / 2
    ldx z:US_ENG
    beq :+
    sta z:US_FPI_SA1
    bra @switch
:   sta z:US_FPI_CPU
@switch:
    .a16
    lda z:US_REQ
    beq @next
    stz z:US_REQ
    lda z:US_ENG
    eor #1
    sta z:US_ENG
    stz z:US_N4                 ; a fresh window for the new CPU
    lda a:ES_SM_FRAME
    sta z:US_T4
@next:
    .a16
    ; fall through
; --- start_image: aim the kernel at the back bitmap, start the draw --------
start_image:
    .a16
    .i16
    lda z:US_ANGF
    lsr a
    lsr a
    lsr a
    lsr a
    and #255
    tay                         ; Y = the angle
    ldx #.loword(ES_B_SA1D_BMP1_LONG)
    lda z:US_FRONT
    beq :+
    ldx #.loword(ES_B_SA1D_BMP0_LONG)
:   lda z:US_ENG
    beq @cpu
    ; ---- SA-1: the whole image is one job ---------------------------------
    sty a:ES_I_SA1D_K + K_ANG
    sta a:ES_I_SA1D_K + K_ENG
    stx a:ES_I_SA1D_K + K_OUT
    lda #RZ_ROWS
    sta a:ES_I_SA1D_K + K_ROWS
    sep #$20
    .a8
    lda #ES_B_SA1D_BMP0_BANK
    sta a:ES_I_SA1D_K + K_OUT + 2
    rep #$20
    .a16
    lda #JOB_DRAW
    sta z:US_JOB
    lda #sa1d_job
    jsr sa1_call
    bcc :+                      ; C set: REFUSED — a job is still in flight
    inc z:US_SKIPS              ;   (never reached by construction; if it is,
:   rts                         ;   skip the image and count it. US_JOB stays
                                ;   JOB_DRAW: the in-flight job is taken as
                                ;   the image, so nothing sticks)
@cpu:
    .a16
    sty z:ES_SA1D_KC + K_ANG
    stz z:ES_SA1D_KC + K_ENG
    stx z:ES_SA1D_KC + K_OUT
    sep #$20
    .a8
    lda #ES_B_SA1D_BMP0_BANK
    sta z:ES_SA1D_KC + K_OUT + 2
    rep #$20
    .a16
    lda #RZ_ROWS
    sta z:US_ROWS_LEFT
    lda #JOB_DRAW
    sta z:US_JOB
    phd
    lda #ES_SA1D_KC             ; REG-LINT: ok — the kernel block: plain DP
    tcd                         ;   RAM, and only the kernel runs under it
    jsr rz_setup
    pld
    rts

; --- check: the conversion self-check, and its HUD line ---------------------
; Forced blank for about a quarter of a second: sa1d_cc_check reads the CHR
; back through the VRAM port. Safe from inside a tick because the NMI is not
; armed until sm_frame_sync — sm_nmi_core skips its INIDISP commit and hook
; (only the frame counter runs), so neither the blank nor the VRAM port is
; touched under us. The result is written straight to the BG3 map while the
; blank still stands, then INIDISP comes back from scene_mgr's shadow.
;
; CONTRACT check (the forced-blank start)
;   The first VRAM read must not land while the PPU still owns VRAM, so it
;   is made true by construction, not by where the tick happens to start:
;   after the $2100 write the routine spins to the next HBlank ($4212 bit 6)
;   — fullsnes:815-818 is unsure a mid-frame forced blank applies at once,
;   and an HBlank edge after the write proves it has taken effect (and, from
;   inside VBlank where it is measured to start, costs under a line). A
;   tick reorder can therefore not turn this into a spurious 1-tile
;   MISMATCH that would read as conversion lag.
check:
    .a16
    .i16
    stz z:US_CHK_REQ
    sep #$20
    .a8
    lda #$80
    sta a:$2100                 ; REG-LINT: ok $2100 — forced blank for the readback; the NMI is unarmed for the whole tick, and the shadow is restored below
:   bit a:$4212                 ; HVBJOY bit 6: wait for the next HBlank so
    bvc :-                      ;   the blank has certainly taken effect
    rep #$20
    .a16
    jsr sa1d_cc_check           ; A = differing tiles
    inc z:US_CHK_RUNS
    cmp #0
    beq :+
    inc z:US_CHK_FAILS
:   lda #TXT_ATTR
    sta z:ES_TXT_TMP
    ldy #.loword(s_ck_match)
    lda z:US_CHK_TILES
    beq :+
    ldy #.loword(s_ck_miss)
:   tya
    ldx #(ES_V_TEXT_MAP + HUD_ROW_CK * 32 + HUD_LBL_C)
    jsr puts
    lda z:US_CHK_RUNS
    ldx #(ES_V_TEXT_MAP + HUD_ROW_CK * 32 + HUD_CK_C0)
    jsr put_dec4
    lda z:US_CHK_FAILS
    ldx #(ES_V_TEXT_MAP + HUD_ROW_CK * 32 + HUD_CK_C0 + 5)
    jsr put_dec4
    lda z:US_CHK_TILES
    ldx #(ES_V_TEXT_MAP + HUD_ROW_CK * 32 + HUD_CK_C0 + 10)
    jsr put_dec4
    sep #$20
    .a8
    lda z:ES_SM_NMI + 1
    sta a:$2100                 ; REG-LINT: ok $2100 — the blank lifted to scene_mgr's own INIDISP shadow (the value its NMI commits)
    rep #$20
    .a16
    stz z:US_N4                 ; the blank is not drawing time: restart
    lda a:ES_SM_FRAME           ;   the frames-per-image window
    sta z:US_T4
    rts

; put_dec4: A = a value < 10000, X = the cell, in decimal (forced blank).
put_dec4:
    .a16
    .i16
    phx
    jsr bcd16
    plx
    jmp text_put_hex4

; --- hud_tick: one run per frame, round robin --------------------------------
; TICK: ok — paced by bg_text's one-run-per-VBlank queue, which IS per frame
; bg_text's queue takes ONE run of up to 4 cells per VBlank; four lines share
; it in turn, so each value is at most 4 frames stale.
hud_tick:
    .a16
    .i16
    lda z:US_HUD
    inc a
    cmp #HUD_SLOTS
    bcc :+
    lda #0
:   sta z:US_HUD
    lda #TXT_ATTR
    sta z:ES_TXT_TMP
    lda z:US_HUD
    cmp #4
    bcc @mine
    ; ---- 4-8: the diagnostic record, one hex field each ---------------------
    sbc #4                      ; C set: the field index 0-4
    asl a
    tax
    lda a:ES_SA1_DIAG, x        ; +0 flags, +2 boot, +4 wait, +6 peak, +8 TO
    pha
    txa                         ; the cell: 5 columns per field, from
    sta z:ES_TXT_PTR            ;   X = index * 2: X * 2 + X / 2
    lsr z:ES_TXT_PTR            ;   (ES_TXT_PTR: borrowed scratch)
    asl a
    clc
    adc z:ES_TXT_PTR
    clc
    adc #(ES_V_TEXT_MAP + HUD_ROW_DG * 32 + HUD_DG_C0)
    tax
    pla
    jmp text_queue_hex4
@mine:
    .a16
    lda z:US_HUD
    beq @sa1
    cmp #1
    beq @cpu
    cmp #2
    beq @spd
    ; ---- 3: the CPU now drawing ("SA-1" / "SNES") --------------------------
    ldx #.loword(s_eng_sa1)
    lda z:US_ENG
    bne :+
    ldx #.loword(s_eng_cpu)
:   lda a:0, x
    sta z:ES_TXT_PTR
    lda a:2, x
    tax
    lda z:ES_TXT_PTR            ; A = chars 0-1, X = chars 2-3
    jsr queue4
    rts
@sa1:
    .a16
    lda z:US_FPI_SA1
    ldx #(ES_V_TEXT_MAP + HUD_ROW_SA1 * 32 + HUD_VAL_C)
    bra @dec
@cpu:
    .a16
    lda z:US_FPI_CPU
    ldx #(ES_V_TEXT_MAP + HUD_ROW_CPU * 32 + HUD_VAL_C)
    bra @dec
@spd:
    .a16
    lda z:US_FPI_CPU
    ldx z:US_FPI_SA1
    jsr sa1d_speedup
    ldx #(ES_V_TEXT_MAP + HUD_ROW_SPD * 32 + HUD_VAL_C)
@dec:
    .a16
    phx
    jsr bcd16
    plx
    jmp text_queue_hex4

; --- queue4: four ASCII chars (A = 0-1, X = 2-3) to the NOW line ------------
; One 4-cell run staged straight into bg_text's VBlank queue — the same four
; fields text_queue_hex4 fills (text_queue_cell stages a single cell, and a
; second call would replace the first).
queue4:
    .a16
    .i16
    phx
    pha
    and #$00FF
    jsr glyph
    sta z:TXT_Q_WORDS + 0
    pla
    xba
    and #$00FF
    jsr glyph
    sta z:TXT_Q_WORDS + 2
    pla
    pha
    and #$00FF
    jsr glyph
    sta z:TXT_Q_WORDS + 4
    pla
    xba
    and #$00FF
    jsr glyph
    sta z:TXT_Q_WORDS + 6
    lda #(ES_V_TEXT_MAP + HUD_ROW_NOW * 32 + HUD_VAL_C)
    sta z:TXT_Q_VMADD
    sep #$20
    .a8
    lda #4
    sta z:TXT_Q_COUNT
    lda #1
    sta z:TXT_Q_DIRTY           ; last: the NMI reads a complete run
    rep #$20
    .a16
    rts
glyph:
    .a16
    sec
    sbc #' '
    ora #TXT_ATTR
    rts

; --- bcd16: A = the binary value (< 10000) as packed BCD -------------------
; Double-dabble with decimal-mode adds: shift the value out from the top, one
; bit at a time, into a BCD accumulator that doubles itself (adc in D mode).
bcd16:
    .a16
    .i16
    sta z:ES_TXT_PTR
    lda #0
    ldx #16
    sed
@bit:
    .a16
    asl z:ES_TXT_PTR            ; C = the next bit, top first
    pha
    adc 1, s                    ; A = 2A + C, in decimal
    ply                         ; drop the copy (C survives a pull)
    dex
    bne @bit
    cld
    rts

.segment "RODATA"
s_title:   .byte "SA-1 ROTOZOOM  CHAR CONV 1", 0
s_sa1:     .byte "SA-1 FRAMES/IMAGE X10", 0
s_cpu:     .byte "SNES FRAMES/IMAGE X10", 0
s_spd:     .byte "IMAGES/S GAIN X10", 0   ; the PIPELINE ratio (docs/notes/sa1.md §7)
s_now:     .byte "DRAWING (A SWITCHES)", 0
s_dg_hdr:  .byte "SA-1 FLAG BOOT WAIT CCPK CCTO", 0
s_dg:      .byte "DIAG", 0
s_ck_hdr:  .byte "CC SELF-CHECK  RUNS FAIL TILE", 0
s_ck_none: .byte "NOT RUN (X)", 0
s_ck_match: .byte "MATCH      ", 0     ; padded: each overwrites the last
s_ck_miss: .byte "MISMATCH   ", 0
s_eng_sa1: .byte "SA-1"
s_eng_cpu: .byte "SNES"
.segment "CODE"
.endscope
