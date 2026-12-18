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
; armed by MAIN after the film scene's enter — the irq feature's sequence:
; timer, then NMITIMEN, then cli.
.p816
.smart

.define SF_HDR_TITLE "MSU-1 FMV DEMO"
SF_HDR_TITLE_SET = 1
.include "engine_state_globals.inc" ; GENERATED — system + game-lifetime map
.include "fmd.inc"                  ; the rail's vocabulary
SF_IRQ_VECTOR = film::mfv2_irq      ; the $FFEE opt-in (vendor/rom/header.inc)
.include "header.inc"
.include "init.inc"                 ; RESET: native, A16/I16, forced blank, SEI
.include "sf_asm.inc"               ; shared macros (vendor/rom)

.segment "CODE"

NMI_STUB:
    rti
NMI:
    jmp sm_nmi_core

; --- engine feature runtimes ------------------------------------------------
.include "scene_mgr.asm"
.include "input.asm"
.include "fade.asm"
.include "bg_text.asm"
.include "msu1.asm"
.include "msu1_av.asm"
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
.include "scenes/fallback.asm"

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

sm_enter_tab:   .word film::enter, fallback::enter
sm_tick_tab:    .word film::tick, fallback::tick
sm_exit_tab:    .word film::exit, fallback::exit

; --- MAIN: boot -----------------------------------------------------------------
MAIN:
    .a16
    .i16
    jsr sm_init
    jsr input_init
    jsr fade_init
    jsr text_dp_init
    jsr msu1_init               ; detect the chip ("S-MSU1"), park it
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
    ; ---- the film: enter under forced blank ----------------------------------
    ldx #(SCENE_FILM * 2)
    jsr (sm_enter_tab, x)
    jsr film::start             ; cue the soundtrack, start the stream
    ; ---- the ARM SEQUENCE (irq.asm's contract): timer -> enable -> unmask ---
    lda #film::FV2_V_BOTTOM
    jsr irq_arm_v
    sep #$20
    .a8
    lda #((1 << 7) | (1 << 5) | 1)  ; NMITIMEN: NMI + V-IRQ + auto-joypad
    sta a:$4200
    rep #$20
    .a16
    cli                         ; coldstart SEI ends HERE, armed
    bra @run
@fallback:
    .a16
    sep #$20
    .a8
    lda #SCENE_FALLBACK
    sta z:ES_SM_CTL             ; cur: sm_tick dispatches the fallback
    rep #$20
    .a16
    ldx #(SCENE_FALLBACK * 2)
    jsr (sm_enter_tab, x)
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
