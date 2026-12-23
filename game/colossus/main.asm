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
colo_glyph_bin:
    .incbin "colo_glyph.bin"
.assert ^colo_glyph_bin = ES_R_COLO_GLYPH_BANK, error, "colo_glyph_bin bank drifted from the allocator's claim"
.assert .loword(colo_glyph_bin) = ES_R_COLO_GLYPH_ADDR, error, "colo_glyph_bin address drifted from the allocator's claim"
colo_hid_bin:
    .incbin "colo_hid.bin"
.assert ^colo_hid_bin = ES_R_COLO_HID_BANK, error, "colo_hid_bin bank drifted from the allocator's claim"
.assert .loword(colo_hid_bin) = ES_R_COLO_HID_ADDR, error, "colo_hid_bin address drifted from the allocator's claim"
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
.segment "BANK16"
colo_p00_bin:
    .incbin "colo_p00.bin"
.assert ^colo_p00_bin = ES_R_COLO_P00_BANK, error, "colo_p00 bank drifted from the allocator's claim"
.assert .loword(colo_p00_bin) = ES_R_COLO_P00_ADDR, error, "colo_p00 address drifted from the allocator's claim"
.segment "BANK17"
colo_p01_bin:
    .incbin "colo_p01.bin"
.assert ^colo_p01_bin = ES_R_COLO_P01_BANK, error, "colo_p01 bank drifted from the allocator's claim"
.assert .loword(colo_p01_bin) = ES_R_COLO_P01_ADDR, error, "colo_p01 address drifted from the allocator's claim"
.segment "BANK18"
colo_p10_bin:
    .incbin "colo_p10.bin"
.assert ^colo_p10_bin = ES_R_COLO_P10_BANK, error, "colo_p10 bank drifted from the allocator's claim"
.assert .loword(colo_p10_bin) = ES_R_COLO_P10_ADDR, error, "colo_p10 address drifted from the allocator's claim"
.segment "BANK19"
colo_p11_bin:
    .incbin "colo_p11.bin"
.assert ^colo_p11_bin = ES_R_COLO_P11_BANK, error, "colo_p11 bank drifted from the allocator's claim"
.assert .loword(colo_p11_bin) = ES_R_COLO_P11_ADDR, error, "colo_p11 address drifted from the allocator's claim"
.segment "BANK20"
colo_p20_bin:
    .incbin "colo_p20.bin"
.assert ^colo_p20_bin = ES_R_COLO_P20_BANK, error, "colo_p20 bank drifted from the allocator's claim"
.assert .loword(colo_p20_bin) = ES_R_COLO_P20_ADDR, error, "colo_p20 address drifted from the allocator's claim"
.segment "BANK21"
colo_p21_bin:
    .incbin "colo_p21.bin"
.assert ^colo_p21_bin = ES_R_COLO_P21_BANK, error, "colo_p21 bank drifted from the allocator's claim"
.assert .loword(colo_p21_bin) = ES_R_COLO_P21_ADDR, error, "colo_p21 address drifted from the allocator's claim"
.segment "BANK22"
colo_p30_bin:
    .incbin "colo_p30.bin"
.assert ^colo_p30_bin = ES_R_COLO_P30_BANK, error, "colo_p30 bank drifted from the allocator's claim"
.assert .loword(colo_p30_bin) = ES_R_COLO_P30_ADDR, error, "colo_p30 address drifted from the allocator's claim"
.segment "BANK23"
colo_p31_bin:
    .incbin "colo_p31.bin"
.assert ^colo_p31_bin = ES_R_COLO_P31_BANK, error, "colo_p31 bank drifted from the allocator's claim"
.assert .loword(colo_p31_bin) = ES_R_COLO_P31_ADDR, error, "colo_p31 address drifted from the allocator's claim"
.segment "BANK24"
colo_p40_bin:
    .incbin "colo_p40.bin"
.assert ^colo_p40_bin = ES_R_COLO_P40_BANK, error, "colo_p40 bank drifted from the allocator's claim"
.assert .loword(colo_p40_bin) = ES_R_COLO_P40_ADDR, error, "colo_p40 address drifted from the allocator's claim"
.segment "BANK25"
colo_p41_bin:
    .incbin "colo_p41.bin"
.assert ^colo_p41_bin = ES_R_COLO_P41_BANK, error, "colo_p41 bank drifted from the allocator's claim"
.assert .loword(colo_p41_bin) = ES_R_COLO_P41_ADDR, error, "colo_p41 address drifted from the allocator's claim"
.segment "BANK26"
colo_p50_bin:
    .incbin "colo_p50.bin"
.assert ^colo_p50_bin = ES_R_COLO_P50_BANK, error, "colo_p50 bank drifted from the allocator's claim"
.assert .loword(colo_p50_bin) = ES_R_COLO_P50_ADDR, error, "colo_p50 address drifted from the allocator's claim"
.segment "BANK27"
colo_p51_bin:
    .incbin "colo_p51.bin"
.assert ^colo_p51_bin = ES_R_COLO_P51_BANK, error, "colo_p51 bank drifted from the allocator's claim"
.assert .loword(colo_p51_bin) = ES_R_COLO_P51_ADDR, error, "colo_p51 address drifted from the allocator's claim"
.segment "BANK28"
colo_p60_bin:
    .incbin "colo_p60.bin"
.assert ^colo_p60_bin = ES_R_COLO_P60_BANK, error, "colo_p60 bank drifted from the allocator's claim"
.assert .loword(colo_p60_bin) = ES_R_COLO_P60_ADDR, error, "colo_p60 address drifted from the allocator's claim"
.segment "BANK29"
colo_p61_bin:
    .incbin "colo_p61.bin"
.assert ^colo_p61_bin = ES_R_COLO_P61_BANK, error, "colo_p61 bank drifted from the allocator's claim"
.assert .loword(colo_p61_bin) = ES_R_COLO_P61_ADDR, error, "colo_p61 address drifted from the allocator's claim"
.segment "BANK30"
colo_p70_bin:
    .incbin "colo_p70.bin"
.assert ^colo_p70_bin = ES_R_COLO_P70_BANK, error, "colo_p70 bank drifted from the allocator's claim"
.assert .loword(colo_p70_bin) = ES_R_COLO_P70_ADDR, error, "colo_p70 address drifted from the allocator's claim"
.segment "BANK31"
colo_p71_bin:
    .incbin "colo_p71.bin"
.assert ^colo_p71_bin = ES_R_COLO_P71_BANK, error, "colo_p71 bank drifted from the allocator's claim"
.assert .loword(colo_p71_bin) = ES_R_COLO_P71_ADDR, error, "colo_p71 address drifted from the allocator's claim"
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
