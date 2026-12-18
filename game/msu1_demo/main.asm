; =============================================================================
; msu1_demo — the MSU-1 chip end to end (docs/104). ROM skeleton.
; =============================================================================
; NOTHING HERE IS HAND-PLACED: every RAM/VRAM/CGRAM address and channel comes
; from the allocator's emitted includes; hardware I/O ports are the only
; literals (no_literals-gated). The MSU-1's $2000-$2007 are literal in every
; map, but only the `msu1` feature, the program's occupant, owns them: this
; file touches the chip only through msu1's routines (docs/104 §3).
;
; THE FILES BESIDE THE ROM (tools/gen_msu1.py, `make msu1-content`):
;   msu1_demo.msu    the data file: the video stream (docs/104 §5)
;   msu1_demo-1.pcm  the music: 44.1 kHz 16-bit signed LE stereo, with a
;                    loop point
; The ROM itself carries no MSU-1 header flag: an FXPak Pro and Mesen2 both
; enable the chip because the .msu file sits beside the .sfc (docs/104 §7).
.p816
.smart

.define SF_HDR_TITLE "MSU-1 DEMO"
SF_HDR_TITLE_SET = 1
.include "engine_state_globals.inc" ; GENERATED — system + game-lifetime map
.include "msd.inc"                  ; the rail's vocabulary
.include "header.inc"
.include "init.inc"                 ; RESET: native, A16/I16, forced blank
.include "tad-audio.inc"            ; vendor/tad — the TAD API imports + enums
.import sf_sfx_reset, sf_sfx_queue_c, sf_audio_tick
.include "tad_audio_enums.inc"      ; GENERATED — Song:: / SFX:: ids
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
.include "scenes/play.asm"

; --- sm_nmi_hook: per-frame VBlank work -----------------------------------------
; In: A8/I16, DB=0 (from sm_nmi_core). May clobber A/X/Y.
; Two writers, in order: the video stream (it programs its own
; VMADD/VMAIN/CGADD), then the status line's failure report (text_puts
; programs its own VMAIN/VMADD), which writes only in a VBlank the stream
; moved no bytes in.
sm_nmi_hook:
    .a8
    .i16
    jsr play::mfv_nmi
    jsr play::status_nmi
    rts

sm_enter_tab:   .word play::enter
sm_tick_tab:    .word play::tick
sm_exit_tab:    .word play::exit

; --- MAIN: boot -----------------------------------------------------------------
MAIN:
    .a16
    .i16
    jsr sm_init
    jsr input_init
    jsr fade_init
    jsr text_dp_init
    jsr msu1_init               ; detect the chip ("S-MSU1"), park it
    ; ---- audio boot (TAD contract): interrupts disabled here by construction
    sep #$20
    .a8
    jsl Tad_Init
    jsr sf_sfx_reset
    lda #TadAudioMode::STEREO
    sta Tad_audioMode
    rep #$20
    .a16
    ; ---- the music: the MSU-1 track, or the SPC song it was recorded from ---
    lda #MSD_SRC_NO_CHIP
    sta z:US_AUDIO_SRC
    lda z:ES_MSU_ON
    beq @spc
    lda #MSD_TRACK
    ldx #MSU1_CTL_LOOP
    jsr msu1_play               ; select, wait AUDIO BUSY, check MISSING, play
    bcc @msu
    lda #MSD_SRC_NO_TRACK
    sta z:US_AUDIO_SRC
    bra @spc
@msu:
    .a16
    stz z:US_AUDIO_SRC          ; MSD_SRC_MSU
    bra @audio_done
@spc:
    .a16
    sep #$20
    .a8
    lda #Song::drive_song       ; the fallback: the song the track records
    jsr Tad_LoadSong
    rep #$20
    .a16
@audio_done:
    .a16
    ; ---- enter the boot scene under forced blank -----------------------------
    ldx #(SCENE_PLAY * 2)
    jsr (sm_enter_tab, x)
    sep #$20
    .a8
    lda #$81
    sta a:$4200                 ; NMITIMEN: NMI + auto-joypad
    jsr fade_start_in
    rep #$20
    .a16
msd_loop:
    .a16
    jsr input_read
    jsr sm_tick
    jsr fade_tick
    sep #$20
    .a8
    jsr sf_audio_tick           ; TAD's pump: MAIN THREAD ONLY
    rep #$20
    .a16
    jsr sm_frame_sync
    bra msd_loop
