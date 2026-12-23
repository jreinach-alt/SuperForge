; =============================================================================
; colossus — main.asm: boot, the vectors, the frame loop
; =============================================================================
; An SA-1 cart (docs/sa1.md). The SA-1 draws; the S-CPU delivers the picture,
; runs the show and moves the small things (docs/colossus.md).
.p816
.smart

.define SF_HDR_TITLE "COLOSSUS"
SF_HDR_TITLE_SET = 1
.include "engine_state_globals.inc" ; GENERATED — system + game-lifetime map
.assert SF_CART_SA1 = 1, error, "colossus must resolve to an SA-1 cart"
.include "colossus.inc"
SF_IRQ_VECTOR = colossus_irq
.include "header.inc"
.include "init.inc"                 ; RESET: native, A16/I16, forced blank, SEI
.include "sf_asm.inc"

.segment "CODE"

NMI_STUB:
    rti
NMI:
    jmp sm_nmi_core
; WIDTH-RISK: interrupt entry; colo_irq pushes and forces its own widths
colossus_irq:
    jmp show::colo_irq

.include "scene_mgr.asm"
.include "input.asm"
.include "fade.asm"
.include "irq.asm"
.include "sa1.asm"
.include "colo_kern.asm"

; --- ROM blobs, in the allocator's packing order ----------------------------
.segment "BANK1"
colo_bchr_bin:
    .incbin "colo_bchr.bin"
.assert ^colo_bchr_bin = ES_R_COLO_BCHR_BANK, error, "colo_bchr_bin bank drifted from the allocator's claim"
.assert .loword(colo_bchr_bin) = ES_R_COLO_BCHR_ADDR, error, "colo_bchr_bin address drifted from the allocator's claim"
colo_pals_bin:
    .incbin "colo_pals.bin"
.assert ^colo_pals_bin = ES_R_COLO_PALS_BANK, error, "colo_pals_bin bank drifted from the allocator's claim"
.assert .loword(colo_pals_bin) = ES_R_COLO_PALS_ADDR, error, "colo_pals_bin address drifted from the allocator's claim"
.segment "BANK2"
colo_ochr_bin:
    .incbin "colo_ochr.bin"
.assert ^colo_ochr_bin = ES_R_COLO_OCHR_BANK, error, "colo_ochr_bin bank drifted from the allocator's claim"
.assert .loword(colo_ochr_bin) = ES_R_COLO_OCHR_ADDR, error, "colo_ochr_bin address drifted from the allocator's claim"
colo_cold_bin:
    .incbin "colo_cold.bin"
.assert ^colo_cold_bin = ES_R_COLO_COLD_BANK, error, "colo_cold_bin bank drifted from the allocator's claim"
.assert .loword(colo_cold_bin) = ES_R_COLO_COLD_ADDR, error, "colo_cold_bin address drifted from the allocator's claim"
colo_sin_bin:
    .incbin "colo_sin.bin"
.assert ^colo_sin_bin = ES_R_COLO_SIN_BANK, error, "colo_sin_bin bank drifted from the allocator's claim"
.assert .loword(colo_sin_bin) = ES_R_COLO_SIN_ADDR, error, "colo_sin_bin address drifted from the allocator's claim"
colo_bmap_bin:
    .incbin "colo_bmap.bin"
.assert ^colo_bmap_bin = ES_R_COLO_BMAP_BANK, error, "colo_bmap_bin bank drifted from the allocator's claim"
.assert .loword(colo_bmap_bin) = ES_R_COLO_BMAP_ADDR, error, "colo_bmap_bin address drifted from the allocator's claim"
colo_zoom_bin:
    .incbin "colo_zoom.bin"
.assert ^colo_zoom_bin = ES_R_COLO_ZOOM_BANK, error, "colo_zoom_bin bank drifted from the allocator's claim"
.assert .loword(colo_zoom_bin) = ES_R_COLO_ZOOM_ADDR, error, "colo_zoom_bin address drifted from the allocator's claim"
colo_hw_bin:
    .incbin "colo_hw.bin"
.assert ^colo_hw_bin = ES_R_COLO_HW_BANK, error, "colo_hw_bin bank drifted from the allocator's claim"
.assert .loword(colo_hw_bin) = ES_R_COLO_HW_ADDR, error, "colo_hw_bin address drifted from the allocator's claim"
colo_light_bin:
    .incbin "colo_light.bin"
.assert ^colo_light_bin = ES_R_COLO_LIGHT_BANK, error, "colo_light_bin bank drifted from the allocator's claim"
.assert .loword(colo_light_bin) = ES_R_COLO_LIGHT_ADDR, error, "colo_light_bin address drifted from the allocator's claim"
.segment "BANK8"
colo_wlo0_bin:
    .incbin "colo_wlo0.bin"
.assert ^colo_wlo0_bin = ES_R_COLO_WLO0_BANK, error, "colo_wlo0_bin bank drifted from the allocator's claim"
.assert .loword(colo_wlo0_bin) = ES_R_COLO_WLO0_ADDR, error, "colo_wlo0_bin address drifted from the allocator's claim"
.segment "BANK9"
colo_wlo1_bin:
    .incbin "colo_wlo1.bin"
.assert ^colo_wlo1_bin = ES_R_COLO_WLO1_BANK, error, "colo_wlo1_bin bank drifted from the allocator's claim"
.assert .loword(colo_wlo1_bin) = ES_R_COLO_WLO1_ADDR, error, "colo_wlo1_bin address drifted from the allocator's claim"
.segment "BANK10"
colo_whi0_bin:
    .incbin "colo_whi0.bin"
.assert ^colo_whi0_bin = ES_R_COLO_WHI0_BANK, error, "colo_whi0_bin bank drifted from the allocator's claim"
.assert .loword(colo_whi0_bin) = ES_R_COLO_WHI0_ADDR, error, "colo_whi0_bin address drifted from the allocator's claim"
.segment "BANK11"
colo_whi1_bin:
    .incbin "colo_whi1.bin"
.assert ^colo_whi1_bin = ES_R_COLO_WHI1_BANK, error, "colo_whi1_bin bank drifted from the allocator's claim"
.assert .loword(colo_whi1_bin) = ES_R_COLO_WHI1_ADDR, error, "colo_whi1_bin address drifted from the allocator's claim"
.segment "BANK12"
colo_slo0_bin:
    .incbin "colo_slo0.bin"
.assert ^colo_slo0_bin = ES_R_COLO_SLO0_BANK, error, "colo_slo0_bin bank drifted from the allocator's claim"
.assert .loword(colo_slo0_bin) = ES_R_COLO_SLO0_ADDR, error, "colo_slo0_bin address drifted from the allocator's claim"
.segment "BANK14"
colo_shi0_bin:
    .incbin "colo_shi0.bin"
.assert ^colo_shi0_bin = ES_R_COLO_SHI0_BANK, error, "colo_shi0_bin bank drifted from the allocator's claim"
.assert .loword(colo_shi0_bin) = ES_R_COLO_SHI0_ADDR, error, "colo_shi0_bin address drifted from the allocator's claim"
.segment "CODE"
.assert (ES_R_COLO_WLO0_BANK & 1) = 0 && ES_R_COLO_WLO1_BANK = ES_R_COLO_WLO0_BANK + 1 && ES_R_COLO_WHI0_BANK = ES_R_COLO_WLO0_BANK + 2, error, "the wheel's sheets must be two whole 64 KiB banks, low then high"
.assert (ES_R_COLO_SLO0_BANK & 1) = 0 && ES_R_COLO_SHI0_BANK = ES_R_COLO_SLO0_BANK + 2, error, "the small sheets likewise"

.include "scenes/show.asm"

; --- sm_nmi_hook: the VBlank window -----------------------------------------
sm_nmi_hook:
    .a8
    .i16
    jsr show::colo_nmi
    rts

sm_enter_tab:   .word show::enter
sm_tick_tab:    .word show::tick
sm_exit_tab:    .word show::exit

; --- MAIN -------------------------------------------------------------------
MAIN:
    .a16
    .i16
    jsr sm_init
    jsr input_init
    jsr fade_init
    jsr sa1_boot
    lda #colo_job_boot
    jsr sa1_call
    jsr sa1_wait
    ldx #(SCENE_SHOW * 2)
    jsr (sm_enter_tab, x)
    ; ---- irq.asm's arm sequence: timer, enable, unmask -----------------------
    lda #show::COLO_V_BOT
    jsr irq_arm_v
    sep #$20
    .a8
    lda #((1 << 7) | (1 << 5) | 1) ; NMI + V-IRQ + auto-joypad
    sta a:$4200
    jsr fade_start_in
    rep #$20
    .a16
    cli
@loop:
    .a16
    jsr input_read
    jsr sm_tick
    jsr fade_tick
    jsr show::colo_sync
    bra @loop
