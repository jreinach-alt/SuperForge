; =============================================================================
; sa1_boost_demo — main.asm: boot, the NMI hook, the frame loop
; =============================================================================
; ONE SOURCE, TWO CARTS (docs/notes/sa1_boost.md). The allocator's map says which:
;   SF_BOOST = 1  an SA-1 cart; the update runs on the SA-1 from boost_frame,
;                 its state in I-RAM + BW-RAM; linked against sa1_512k.cfg
;   SF_BOOST = 0  a plain LoROM cart; the update runs on the S-CPU, its state
;                 in DP + WRAM; linked against lorom_512k.cfg. The frame loop
;                 runs from the FastROM mirror ($80+), so the plain build
;                 fetches at 3.58 MHz, not 2.68. It is the same game code
;                 and the generic multiply, with no hand specialisation
; Nothing below the includes differs between the two except through boost.asm.
.p816
.smart

.define SF_HDR_TITLE "SA1 BOOST SPARKS"
SF_HDR_TITLE_SET = 1
.include "engine_state_globals.inc" ; GENERATED — system + game-lifetime map
.include "sbd.inc"
.include "header.inc"
.include "init.inc"                 ; RESET: native, A16/I16, forced blank
.include "sf_asm.inc"

.segment "CODE"

NMI_STUB:
    rti
NMI:
    jmp sm_nmi_core

.include "scene_mgr.asm"
.include "input.asm"
.include "fade.asm"
.include "bg_text.asm"
.include "region.asm"
.if SF_BOOST
.include "sa1.asm"
.include "sa1_boost.asm"
.endif
.include "boost.asm"

text_dp_init:
    .a16
    .i16
    stz z:ES_TXT_PTR
    stz z:ES_TXT_TMP
    sep #$20
    .a8
    stz z:ES_TXT_PTR+2          ; bank byte alone (the claim is 3 B)
    rep #$20
    .a16
    stz z:ES_TXT_Q + 0
    stz z:ES_TXT_Q + 2
    stz z:ES_TXT_Q + 4
    stz z:ES_TXT_Q + 6
    stz z:ES_TXT_Q + 8
    stz z:ES_TXT_Q + 10
    rts

; --- global ROM blobs (order must match the allocator's ROM packing) ---------
.segment "BANK1"
font_bin:
    .incbin "font_2bpp.bin"
.assert ^font_bin = ES_R_FONT_BIN_BANK, error, "font_bin bank drifted from allocator claim"
.assert .loword(font_bin) = ES_R_FONT_BIN_ADDR, error, "font_bin addr drifted from allocator claim"
.segment "CODE"

.include "scenes/play.asm"

; The two halves the boost feature calls (THE UPDATE CONTRACT / S-CPU present).
boost_game_update  = play::update
boost_game_present = play::present
boost_game_init    = play::init         ; the one-time init (boost_run)

; --- sm_nmi_hook: the commit (A8/I16, DB=0, from sm_nmi_core) ---------------
sm_nmi_hook:
    .a8
    .i16
    jsr boost_nmi_commit        ; the published OAM image
    jsr text_vblank_commit      ; one HUD run
    rts

sm_enter_tab:   .word play::enter
sm_tick_tab:    .word play::tick
sm_exit_tab:    .word play::exit

; --- MAIN -------------------------------------------------------------------
MAIN:
    .a16
    .i16
.if (.not SF_BOOST) .and (.not .defined(SF_CART_SA1))
    ; plain cart: continue in the FastROM mirror (MEMSEL = 1, init.inc).
    ; Bank $80 maps the same ROM as bank $00 at 6 master clocks per fetch.
    ; Gated on the BOARD too: on an SA-1 cart bank $80 is the Super MMC's
    ; fourth 1 MiB block, not a mirror (and the allocator refuses that cart
    ; with boost off anyway)
    jml main_fast | SBD_FASTROM_BANK
main_fast:
    .a16
    .i16
.endif
    jsr sm_init
    jsr input_init
    jsr fade_init
    jsr text_dp_init
    jsr region_init
    jsr boost_init              ; boosted: the SA-1 booted first. C set = it
                                ;   never signed in: boost has stopped itself
                                ;   (BST_STOP), and the HUD shows why
    ldx #(SCENE_PLAY * 2)
    jsr (sm_enter_tab, x)       ; the picture, under forced blank
    lda #boost_game_init
    jsr boost_run               ; the game's state, on the update CPU. C set
                                ;   = refused / timed out (or boost stopped):
                                ;   no update will run, nothing is published
    sep #$20
    .a8
    lda #$81
    sta a:$4200                 ; NMITIMEN: NMI + auto-joypad
    jsr fade_start_in
    rep #$20
    .a16
@loop:
    .a16
    jsr input_read
    jsr sm_tick                 ; play::tick = boost_frame
    jsr fade_tick
    jsr boost_frame_sync        ; sleep in WRAM until the NMI has committed
    bra @loop
