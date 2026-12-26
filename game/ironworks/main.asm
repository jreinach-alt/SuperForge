; =============================================================================
; ironworks - a first-person shooter in two zones on the SuperForge FX chip. ROM skeleton
; =============================================================================
; docs/notes/sffx.md. NMI = scene_mgr's core (the VBlank window runs in its hook);
; IRQ = sffx_view's band windows, through play_irq, which counts entries so a
; test can see that none fires outside the game.
.p816
.smart
.macpack longbranch                 ; jeq, jne, jcs, jcc, jmi, jpl: a branch that reaches

.define SF_HDR_TITLE "SFFX IRONWORKS FPS"
SF_HDR_TITLE_SET = 1
.include "engine_state_globals.inc" ; GENERATED - system + game-lifetime map
.include "iwf.inc"                  ; GENERATED - where the chip data and the tables lie; SFV_COCKPIT
.include "tad-audio.inc"            ; the sound driver's interface
.import sf_sfx_reset, sf_sfx_queue, sf_sfx_queue_c, sf_audio_tick
.include "tad_audio_enums.inc"      ; Song:: and SFX::, from assets/audio_iwf/export
.include "game.inc"
SF_IRQ_VECTOR = play_irq
SFV_EARLY_GO = 1                    ; the step's own time is not taken from the chip
SFV_COUNT_LOST = US_LOST_LONG       ; a crowded view loses a triangle, not the game
.include "header.inc"
.include "init.inc"
.include "sf_asm.inc"

.segment "CODE"

.ifdef IWF_LOAD_SIM
; A TEST TWIN (make ironworks_twins), never played: the sound driver is called on another line of the
; screen in every frame, and interrupts that find D away from 0 are counted. With IWF_OLD_D the
; band interrupt forgets D again, and tests/test_ironworks.py wants to see that go wrong.
; WIDTH-RISK: A16 in and out; X, Y untouched. at = where the saved D lies on the stack
.macro CAUGHT_IN_LOADER at
    lda at, s
    beq :+
    lda f:US_CAUGHT_LONG
    inc a
    sta f:US_CAUGHT_LONG
:
.endmacro
.endif

NMI_STUB:
    rti
NMI:
    jmp sm_nmi_core

; A step of the game with its list may take longer than a display frame, and the pictures'
; VBlank window (sfv_nmi, in scene_mgr's hook) must not wait for it: scene_mgr skips its hook in a
; frame the main loop has not finished. Everything the hook does here is safe at any time, so
; every band interrupt says that the frame is ready.
; WIDTH-RISK: interrupt entry, width unknown. P is saved round the A16 increment and the A8
; store, A in both halves; sfv_irq pushes the rest itself.
; D IS THE MAIN THREAD'S, and the sound driver's loader runs with D = $2100: it is saved and set
; before the first z:, or that store lands on the sound processor's ports and a song never loads.
play_irq:
    php
    rep #$20
    .a16
    pha
    phd
.ifdef IWF_LOAD_SIM                 ; (the test twin: did it land inside the loader?)
    CAUGHT_IN_LOADER 1
.endif
.ifndef IWF_OLD_D
    lda #0
    tcd
.endif
    inc z:US_IRQS
    sep #$20
    .a8
    lda #1
    sta z:ES_SM_NMI
    rep #$20
    .a16
    pld
    pla
    plp
    jmp scene_irq

.include "scene_mgr.asm"
.include "input.asm"
.include "fade.asm"
.include "bg_text.asm"
.include "irq.asm"
.include "tap_check.asm"
.include "sffx.asm"

text_dp_init:
    .a16
    .i16
    stz z:ES_TXT_PTR
    stz z:ES_TXT_TMP
    sep #$20
    .a8
    stz z:ES_TXT_PTR+2              ; the claim is 3 B
    rep #$20
    .a16
    stz z:ES_TXT_Q + 0
    stz z:ES_TXT_Q + 2
    stz z:ES_TXT_Q + 4
    stz z:ES_TXT_Q + 6
    stz z:ES_TXT_Q + 8
    stz z:ES_TXT_Q + 10
    rts

.segment "BANK3"                    ; (1 and 2 are the sound's)
font_bin:
    .incbin "font_2bpp.bin"
.assert ^font_bin = ES_R_FONT_BIN_BANK, error, "font_bin bank drifted from allocator claim"
.assert .loword(font_bin) = ES_R_FONT_BIN_ADDR, error, "font_bin addr drifted from allocator claim"

; the chip's data: meshes, textures, colours, lists (tools/gen_warden.py)
; what the chip draws, the grids, and behind them the tables only the 65816 reads
.segment "CHIP"
chip_data:
    .incbin "iwf.bin"
iwf_tab:
    .incbin "iwf_tab.bin"
.assert chip_data = SF_SFFX_DATA_LONG, lderror, "chip data is not where its pointers say"
.segment "CODE"

.include "scenes/play.asm"
scene_irq = play::sfv_irq           ; (older assemblers know no scope before its text)
.include "scenes/status.asm"

; In: A8/I16, DB=0 (from sm_nmi_core). May clobber A/X/Y.
sm_nmi_hook:
    .a8
    .i16
.ifdef IWF_LOAD_SIM
    rep #$20
    .a16
    CAUGHT_IN_LOADER 3              ; (over the return address)
    sep #$20
    .a8
.endif
    lda z:ES_SM_CTL                 ; the scene running
    bne :+
    jsr play::sfv_nmi
:   .a8
    rts

sm_enter_tab:   .word play::enter, status::enter
sm_tick_tab:    .word play::tick, status::tick
sm_exit_tab:    .word play::exit, status::exit

MAIN:
    .a16
    .i16
    jsr sm_init
    jsr input_init
    jsr fade_init
    jsr text_dp_init
    jsr tap_check_init              ; the power rule's question
    ; ---- sound: the driver goes over while interrupts are off; a song's data follows
    ; from the main loop
    sep #$20
    .a8
    jsl Tad_Init
    jsr sf_sfx_reset
    lda #TadAudioMode::STEREO
    sta a:Tad_audioMode
    ldx #(100 << 3)                        ; the first load is 32 KB: under a second this way
    jsr Tad_SetTransferSize
    rep #$20
    .a16
    jsr sffx_init                   ; before anything touches cart RAM
    stz z:US_IRQS
    stz z:US_LOOPED
    lda #1                          ; the options at power-on: normal, medium, bob, hold to run, a mark
    sta f:US_OPT_LONG + 0
    sta f:US_OPT_LONG + 2
    sta f:US_OPT_LONG + 4
    sta f:US_OPT_LONG + 8
    sta f:US_RND_LONG
    lda #0
    sta f:US_WILDER_LONG
    sta f:US_SIM_LONG
    sta f:US_CAUGHT_LONG
    lda #0
    sta f:US_OPT_LONG + 6
    ldx #(HR_WORDS * 2 - 2)
:   lda #0
    sta f:US_RPT_LONG, x
    dex
    dex
    bpl :-
    ldx #(SCENE_PLAY * 2)
    lda z:ES_SFX_WHY
    beq :+
    sep #$20
    .a8
    lda #SCENE_STATUS
    sta z:ES_SM_CTL                 ; cur: sm_tick runs the status screen
    rep #$20
    .a16
    ldx #(SCENE_STATUS * 2)
:   .a16
    jsr (sm_enter_tab, x)
    sep #$20
    .a8
    lda #$81
    sta a:$4200                     ; NMI + auto-joypad
    rep #$20
    .a16
    cli
    sep #$20
    .a8
    jsr fade_start_in
    rep #$20
    .a16
    bra main_loop

; The Warden's music has two phases: three of its channels stay silent in the first; the second
; lets them in and is faster (docs/notes/iwf_sound.md). A command a frame.
; WIDTH-RISK: A8 I16 in and out; the driver's routines are another file's, entered and left in A8
; TICK: ok -- it waits for the band, and counts nothing
band_tick:
    .a8
    .i16
    lda f:US_WILDER_LONG
    beq @x
    cmp #2
    beq @all
    bcs @faster
    jsr Tad_IsSongPlaying           ; once it has begun, not before
    bcc @x
    ldx #%00011111
    lda #0
    bra @channels
@all:
    .a8
    ldx #%11111111
    lda #3
@channels:
    .a8
    sta f:US_WILDER_LONG
    lda #TadCommand::SET_MUSIC_CHANNELS
    jmp Tad_QueueCommandOverride
@faster:
    .a8
    lda #0
    sta f:US_WILDER_LONG
    ldx #92                         ; 150 beats a minute to 163
    lda #TadCommand::SET_SONG_TIMER
    jmp Tad_QueueCommandOverride
@x: .a8
    rts

main_loop:
    .a16
.ifdef IWF_LOAD_SIM                 ; wait for a line: 7 on from the last frame's
    lda z:ES_SM_CTL
    and #$00FF
    ora z:ES_SFX_WHY
    bne @call                       ; (only in the play scene can the line be read)
    lda f:US_SIM_LONG
    clc
    adc #7
    cmp #262
    bcc :+
    sbc #262
:   sta f:US_SIM_LONG
:   lda f:ES_SM_FRAME_LONG          ; (a line inside the pictures' chain never comes: then behind it)
    cmp z:US_LOOPED
    bne @call
    jsr play::sfv_vcount
    cmp f:US_SIM_LONG
    bne :-
@call:
    .a16
.endif
    sep #$20
    .a8
    jsr sf_audio_tick               ; once a frame, from here only
    jsr band_tick
    rep #$20
    .a16
    jsr input_read
    jsr sm_tick
    jsr fade_tick
    ; ---- until the next display frame, or on at once if it has begun already
    sep #$20
    .a8
    lda #1
    sta z:ES_SM_NMI
    rep #$20
    .a16
:   lda f:ES_SM_FRAME_LONG
    cmp z:US_LOOPED
    bne :+
    wai
    bra :-
:   sta z:US_LOOPED
    bra main_loop
