; =============================================================================
; msu1_fmv_demo — 8bpp MSU-1 FMV in sync with its music (docs/105). ROM skeleton.
; =============================================================================
; NOTHING HERE IS HAND-PLACED: every RAM/VRAM/CGRAM address and channel comes
; from the allocator's emitted includes; hardware I/O ports are the only
; literals (no_literals-gated).
;
; THE FILES BESIDE THE ROM (tools/gen_msu1.py video8, `make msu1-fmv-content`):
;   msu1_fmv_demo.msu    the data file: a v2 video stream (NTSC + PAL)
;   msu1_fmv_demo-1.pcm  the soundtrack, played once, started with frame 0
;
; THE INTERRUPTS: NMI = scene_mgr's core (the VBlank window runs in its
; hook); IRQ = the film's scanline handler (the letterbox bands' windows),
; through fmd_irq, which counts every IRQ entry (US_IRQS) so a test can see
; that none fires outside the film. The film's own tick arms it (timer, then
; NMITIMEN) once the film starts; MAIN's cli at boot unmasks; the film's exit
; disarms it (irq_disarm) and scene_mgr's switch drops the enable bit.
;
; THE CONSOLE: MAIN reads the 5A22's revision ($4210 & $0F) and PPU2's
; ($213F & $0F) at boot; the status screen shows both (docs/105 §9: which
; DMA/HDMA erratum applies to this console).
.p816
.smart

.define SF_HDR_TITLE "MSU-1 FMV DEMO"
SF_HDR_TITLE_SET = 1
.include "engine_state_globals.inc" ; GENERATED — system + game-lifetime map
.include "fmd.inc"                  ; the rail's vocabulary
SF_IRQ_VECTOR = fmd_irq             ; the $FFEE opt-in (vendor/rom/header.inc)
.include "header.inc"
.include "init.inc"                 ; RESET: native, A16/I16, forced blank, SEI
.include "sf_asm.inc"               ; shared macros (vendor/rom)

.segment "CODE"

NMI_STUB:
    rti
NMI:
    jmp sm_nmi_core

; --- fmd_irq: count the entry, then the film's handler -------------------------
; WIDTH-RISK: interrupt entry, width unknown. P is saved and restored around
; the one A16 DP increment; A, X, Y are not touched (mfv2_irq pushes them).
; DP = $0000 template-wide (init.inc), as mfv2_irq also assumes.
fmd_irq:
    php
    rep #$20
    .a16
    inc z:US_IRQS
    plp
    jmp scene_irq

; --- engine feature runtimes ------------------------------------------------
.include "scene_mgr.asm"
.include "input.asm"
.include "fade.asm"
.include "bg_text.asm"
.include "msu1.asm"
.include "msu1_av.asm"
.include "apu_unmute.asm"
.include "irq.asm"


text_dp_init:
    .a16
    .i16
    stz z:ES_TXT_PTR
    stz z:ES_TXT_TMP
    sep #$20
    .a8
    stz z:ES_TXT_PTR+2          ; the claim is 3 B: a word store would stomp
    rep #$20                    ;   the neighbour
    .a16
    stz z:ES_TXT_Q + 0
    stz z:ES_TXT_Q + 2
    stz z:ES_TXT_Q + 4
    stz z:ES_TXT_Q + 6
    stz z:ES_TXT_Q + 8
    stz z:ES_TXT_Q + 10
    rts

; --- global ROM blobs (order = the allocator's packing, asserted) -------------
.segment "BANK1"
font_bin:
    .incbin "font_2bpp.bin"
.assert ^font_bin = ES_R_FONT_BIN_BANK, error, "font_bin bank drifted from allocator claim"
.assert .loword(font_bin) = ES_R_FONT_BIN_ADDR, error, "font_bin addr drifted from allocator claim"
.segment "CODE"

; --- scenes -------------------------------------------------------------------
.include "scenes/film.asm"
.include "scenes/status.asm"
scene_irq = film::mfv2_irq          ; for the IRQ vector above: ca65 2.18 knows no scope
                                    ; ahead of its text

; --- sm_nmi_hook: per-frame VBlank work -----------------------------------------
; In: A8/I16, DB=0 (from sm_nmi_core). May clobber A/X/Y.
; The film's VBlank window; the fallback has no VBlank work.
sm_nmi_hook:
    .a8
    .i16
    lda z:ES_SM_CTL             ; the scene running
    bne @none
    jsr film::mfv2_nmi
@none:
    .a8
    rts

sm_enter_tab:   .word film::enter, status::enter
sm_tick_tab:    .word film::tick, status::tick
sm_exit_tab:    .word film::exit, status::exit

; --- MAIN: boot -----------------------------------------------------------------
MAIN:
    .a16
    .i16
    jsr sm_init
    jsr input_init
    jsr fade_init
    jsr text_dp_init
    jsr msu1_init               ; detect the chip ("S-MSU1"), park it
    jsr apu_unmute              ; no sound driver here: open the amplifier for
                                ;   the cart (NMI and IRQ are still off)
    stz z:US_SLOW
    stz z:US_PLAYS
    stz z:US_IRQS
    ; ---- the console's revisions (docs/105 §9) -------------------------------
    sep #$20
    .a8
    lda a:$4210                 ; RDNMI: b0-3 = the 5A22's version
    and #$0F
    sta z:US_CPUREV
    stz z:US_CPUREV + 1
    lda a:$213F                 ; STAT78: b0-3 = PPU2's version
    and #$0F
    sta z:US_PPUREV
    stz z:US_PPUREV + 1
    rep #$20
    .a16
    ldx #(FMD_R_WORDS * 2 - 2)
:   lda #0
    sta f:US_RPT_LONG, x
    dex
    dex
    bpl :-
    ; ---- which scene: the film needs the chip AND a stream for this region --
    lda #FMD_WHY_NO_CHIP
    sta z:US_WHY
    lda z:ES_MSU_ON
    beq @fallback
    lda #FMD_WHY_NO_STREAM
    sta z:US_WHY
    jsr film::mfv2_probe        ; the header, for this console's region
    bcs @fallback
    stz z:US_WHY
    ; ---- the film: enter under forced blank; its own tick starts the stream
    ; and arms the band IRQ (scenes/film.asm) ---------------------------------
    ldx #(SCENE_FILM * 2)
    jsr (sm_enter_tab, x)
    bra @on
@fallback:
    .a16
    sep #$20
    .a8
    lda #SCENE_STATUS
    sta z:ES_SM_CTL             ; cur: sm_tick dispatches the status screen
    rep #$20
    .a16
    ldx #(SCENE_STATUS * 2)
    jsr (sm_enter_tab, x)
@on:
    .a16
    sep #$20
    .a8
    lda #$81
    sta a:$4200                 ; NMITIMEN: NMI + auto-joypad
    rep #$20
    .a16
    cli
@run:
    .a16
    sep #$20
    .a8
    jsr fade_start_in
    rep #$20
    .a16
fmd_loop:
    .a16
    jsr input_read
    jsr sm_tick
    jsr fade_tick
    jsr sm_frame_sync
    bra fmd_loop
