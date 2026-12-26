; =============================================================================
; nightwheel — main.asm: boot, the vectors, the frame loop
; =============================================================================
; An SA-1 cart (docs/notes/sa1.md). The SA-1 draws; the S-CPU delivers the picture,
; runs the show and moves the small things (docs/notes/nightwheel.md).
.p816
.smart

.define SF_HDR_TITLE "NIGHTWHEEL"
SF_HDR_TITLE_SET = 1
.include "engine_state_globals.inc" ; GENERATED — system + game-lifetime map
.assert SF_CART_SA1 = 1, error, "nightwheel must resolve to an SA-1 cart"
.include "nightwheel.inc"
SF_IRQ_VECTOR = nightwheel_irq
.ifdef NW_SAVE
SF_HDR_BATTERY = 1                  ; $34 -> $35: the cart saves the BW-RAM
.endif
.include "header.inc"
.include "init.inc"                 ; RESET: native, A16/I16, forced blank, SEI
.include "sf_asm.inc"

.include "tad-audio.inc"            ; vendor/tad — the TAD API
.import sf_sfx_reset, sf_sfx_queue_c, sf_audio_tick
.include "tad_audio_enums.inc"      ; GENERATED — Song:: / SFX:: ids

.segment "CODE"

NMI_STUB:
    rti
NMI:
    jmp sm_nmi_core
; WIDTH-RISK: interrupt entry; nw_irq pushes and forces its own widths
nightwheel_irq:
    jmp scene_irq

.include "scene_mgr.asm"
.include "input.asm"
.include "fade.asm"
.include "irq.asm"
.include "region.asm"
.include "sa1.asm"
.include "nw_kern.asm"

; --- ROM blobs, in the allocator's packing order ----------------------------
.segment "BANK1"
nw_keep_bin:
    .incbin "nw_keep.bin"
.assert ^nw_keep_bin = ES_R_NW_KEEP_BANK, error, "nw_keep bank drifted from the allocator's claim"
.assert .loword(nw_keep_bin) = ES_R_NW_KEEP_ADDR, error, "nw_keep address drifted from the allocator's claim"
nw_ochr_bin:
    .incbin "nw_ochr.bin"
.assert ^nw_ochr_bin = ES_R_NW_OCHR_BANK, error, "nw_ochr bank drifted from the allocator's claim"
.assert .loword(nw_ochr_bin) = ES_R_NW_OCHR_ADDR, error, "nw_ochr address drifted from the allocator's claim"
.segment "BANK2"
nw_hall_bin:
    .incbin "nw_hall.bin"
.assert ^nw_hall_bin = ES_R_NW_HALL_BANK, error, "nw_hall bank drifted from the allocator's claim"
.assert .loword(nw_hall_bin) = ES_R_NW_HALL_ADDR, error, "nw_hall address drifted from the allocator's claim"
nw_roof_bin:
    .incbin "nw_roof.bin"
.assert ^nw_roof_bin = ES_R_NW_ROOF_BANK, error, "nw_roof bank drifted from the allocator's claim"
.assert .loword(nw_roof_bin) = ES_R_NW_ROOF_ADDR, error, "nw_roof address drifted from the allocator's claim"
nw_sky_bin:
    .incbin "nw_sky.bin"
.assert ^nw_sky_bin = ES_R_NW_SKY_BANK, error, "nw_sky bank drifted from the allocator's claim"
.assert .loword(nw_sky_bin) = ES_R_NW_SKY_ADDR, error, "nw_sky address drifted from the allocator's claim"
nw_cells_bin:
    .incbin "nw_cells.bin"
.assert ^nw_cells_bin = ES_R_NW_CELLS_BANK, error, "nw_cells bank drifted from the allocator's claim"
.assert .loword(nw_cells_bin) = ES_R_NW_CELLS_ADDR, error, "nw_cells address drifted from the allocator's claim"
nw_hw_bin:
    .incbin "nw_hw.bin"
.assert ^nw_hw_bin = ES_R_NW_HW_BANK, error, "nw_hw bank drifted from the allocator's claim"
.assert .loword(nw_hw_bin) = ES_R_NW_HW_ADDR, error, "nw_hw address drifted from the allocator's claim"
nw_glyph_bin:
    .incbin "nw_glyph.bin"
.assert ^nw_glyph_bin = ES_R_NW_GLYPH_BANK, error, "nw_glyph bank drifted from the allocator's claim"
.assert .loword(nw_glyph_bin) = ES_R_NW_GLYPH_ADDR, error, "nw_glyph address drifted from the allocator's claim"
nw_hid_bin:
    .incbin "nw_hid.bin"
.assert ^nw_hid_bin = ES_R_NW_HID_BANK, error, "nw_hid bank drifted from the allocator's claim"
.assert .loword(nw_hid_bin) = ES_R_NW_HID_ADDR, error, "nw_hid address drifted from the allocator's claim"
.segment "BANK3"
nw_zoom_bin:
    .incbin "nw_zoom.bin"
.assert ^nw_zoom_bin = ES_R_NW_ZOOM_BANK, error, "nw_zoom bank drifted from the allocator's claim"
.assert .loword(nw_zoom_bin) = ES_R_NW_ZOOM_ADDR, error, "nw_zoom address drifted from the allocator's claim"
nw_cold_bin:
    .incbin "nw_cold.bin"
.assert ^nw_cold_bin = ES_R_NW_COLD_BANK, error, "nw_cold bank drifted from the allocator's claim"
.assert .loword(nw_cold_bin) = ES_R_NW_COLD_ADDR, error, "nw_cold address drifted from the allocator's claim"
nw_light_bin:
    .incbin "nw_light.bin"
.assert ^nw_light_bin = ES_R_NW_LIGHT_BANK, error, "nw_light bank drifted from the allocator's claim"
.assert .loword(nw_light_bin) = ES_R_NW_LIGHT_ADDR, error, "nw_light address drifted from the allocator's claim"
nw_sin_bin:
    .incbin "nw_sin.bin"
.assert ^nw_sin_bin = ES_R_NW_SIN_BANK, error, "nw_sin bank drifted from the allocator's claim"
.assert .loword(nw_sin_bin) = ES_R_NW_SIN_ADDR, error, "nw_sin address drifted from the allocator's claim"
nw_chain_bin:
    .incbin "nw_chain.bin"
.assert ^nw_chain_bin = ES_R_NW_CHAIN_BANK, error, "nw_chain bank drifted from the allocator's claim"
.assert .loword(nw_chain_bin) = ES_R_NW_CHAIN_ADDR, error, "nw_chain address drifted from the allocator's claim"
.segment "BANK4"
nw_mlo0_bin:
    .incbin "nw_mlo0.bin"
.assert ^nw_mlo0_bin = ES_R_NW_MLO0_BANK, error, "nw_mlo0 bank drifted from the allocator's claim"
.assert .loword(nw_mlo0_bin) = ES_R_NW_MLO0_ADDR, error, "nw_mlo0 address drifted from the allocator's claim"
.segment "BANK5"
nw_mlo1_bin:
    .incbin "nw_mlo1.bin"
.assert ^nw_mlo1_bin = ES_R_NW_MLO1_BANK, error, "nw_mlo1 bank drifted from the allocator's claim"
.assert .loword(nw_mlo1_bin) = ES_R_NW_MLO1_ADDR, error, "nw_mlo1 address drifted from the allocator's claim"
.segment "BANK6"
nw_mhi0_bin:
    .incbin "nw_mhi0.bin"
.assert ^nw_mhi0_bin = ES_R_NW_MHI0_BANK, error, "nw_mhi0 bank drifted from the allocator's claim"
.assert .loword(nw_mhi0_bin) = ES_R_NW_MHI0_ADDR, error, "nw_mhi0 address drifted from the allocator's claim"
.segment "BANK7"
nw_mhi1_bin:
    .incbin "nw_mhi1.bin"
.assert ^nw_mhi1_bin = ES_R_NW_MHI1_BANK, error, "nw_mhi1 bank drifted from the allocator's claim"
.assert .loword(nw_mhi1_bin) = ES_R_NW_MHI1_ADDR, error, "nw_mhi1 address drifted from the allocator's claim"
.segment "BANK8"
nw_wlo0_bin:
    .incbin "nw_wlo0.bin"
.assert ^nw_wlo0_bin = ES_R_NW_WLO0_BANK, error, "nw_wlo0 bank drifted from the allocator's claim"
.assert .loword(nw_wlo0_bin) = ES_R_NW_WLO0_ADDR, error, "nw_wlo0 address drifted from the allocator's claim"
.segment "BANK9"
nw_wlo1_bin:
    .incbin "nw_wlo1.bin"
.assert ^nw_wlo1_bin = ES_R_NW_WLO1_BANK, error, "nw_wlo1 bank drifted from the allocator's claim"
.assert .loword(nw_wlo1_bin) = ES_R_NW_WLO1_ADDR, error, "nw_wlo1 address drifted from the allocator's claim"
.segment "BANK10"
nw_whi0_bin:
    .incbin "nw_whi0.bin"
.assert ^nw_whi0_bin = ES_R_NW_WHI0_BANK, error, "nw_whi0 bank drifted from the allocator's claim"
.assert .loword(nw_whi0_bin) = ES_R_NW_WHI0_ADDR, error, "nw_whi0 address drifted from the allocator's claim"
.segment "BANK11"
nw_whi1_bin:
    .incbin "nw_whi1.bin"
.assert ^nw_whi1_bin = ES_R_NW_WHI1_BANK, error, "nw_whi1 bank drifted from the allocator's claim"
.assert .loword(nw_whi1_bin) = ES_R_NW_WHI1_ADDR, error, "nw_whi1 address drifted from the allocator's claim"
.segment "BANK12"
nw_slo0_bin:
    .incbin "nw_slo0.bin"
.assert ^nw_slo0_bin = ES_R_NW_SLO0_BANK, error, "nw_slo0 bank drifted from the allocator's claim"
.assert .loword(nw_slo0_bin) = ES_R_NW_SLO0_ADDR, error, "nw_slo0 address drifted from the allocator's claim"
.segment "BANK13"
nw_slo1_bin:
    .incbin "nw_slo1.bin"
.assert ^nw_slo1_bin = ES_R_NW_SLO1_BANK, error, "nw_slo1 bank drifted from the allocator's claim"
.assert .loword(nw_slo1_bin) = ES_R_NW_SLO1_ADDR, error, "nw_slo1 address drifted from the allocator's claim"
.segment "BANK14"
nw_shi0_bin:
    .incbin "nw_shi0.bin"
.assert ^nw_shi0_bin = ES_R_NW_SHI0_BANK, error, "nw_shi0 bank drifted from the allocator's claim"
.assert .loword(nw_shi0_bin) = ES_R_NW_SHI0_ADDR, error, "nw_shi0 address drifted from the allocator's claim"
.segment "BANK15"
nw_shi1_bin:
    .incbin "nw_shi1.bin"
.assert ^nw_shi1_bin = ES_R_NW_SHI1_BANK, error, "nw_shi1 bank drifted from the allocator's claim"
.assert .loword(nw_shi1_bin) = ES_R_NW_SHI1_ADDR, error, "nw_shi1 address drifted from the allocator's claim"
.segment "BANK16"
nw_p00_bin:
    .incbin "nw_p00.bin"
.assert ^nw_p00_bin = ES_R_NW_P00_BANK, error, "nw_p00 bank drifted from the allocator's claim"
.assert .loword(nw_p00_bin) = ES_R_NW_P00_ADDR, error, "nw_p00 address drifted from the allocator's claim"
.segment "BANK17"
nw_p01_bin:
    .incbin "nw_p01.bin"
.assert ^nw_p01_bin = ES_R_NW_P01_BANK, error, "nw_p01 bank drifted from the allocator's claim"
.assert .loword(nw_p01_bin) = ES_R_NW_P01_ADDR, error, "nw_p01 address drifted from the allocator's claim"
.segment "BANK18"
nw_p10_bin:
    .incbin "nw_p10.bin"
.assert ^nw_p10_bin = ES_R_NW_P10_BANK, error, "nw_p10 bank drifted from the allocator's claim"
.assert .loword(nw_p10_bin) = ES_R_NW_P10_ADDR, error, "nw_p10 address drifted from the allocator's claim"
.segment "BANK19"
nw_p11_bin:
    .incbin "nw_p11.bin"
.assert ^nw_p11_bin = ES_R_NW_P11_BANK, error, "nw_p11 bank drifted from the allocator's claim"
.assert .loword(nw_p11_bin) = ES_R_NW_P11_ADDR, error, "nw_p11 address drifted from the allocator's claim"
.segment "BANK20"
nw_p20_bin:
    .incbin "nw_p20.bin"
.assert ^nw_p20_bin = ES_R_NW_P20_BANK, error, "nw_p20 bank drifted from the allocator's claim"
.assert .loword(nw_p20_bin) = ES_R_NW_P20_ADDR, error, "nw_p20 address drifted from the allocator's claim"
.segment "BANK21"
nw_p21_bin:
    .incbin "nw_p21.bin"
.assert ^nw_p21_bin = ES_R_NW_P21_BANK, error, "nw_p21 bank drifted from the allocator's claim"
.assert .loword(nw_p21_bin) = ES_R_NW_P21_ADDR, error, "nw_p21 address drifted from the allocator's claim"
.segment "BANK22"
nw_p30_bin:
    .incbin "nw_p30.bin"
.assert ^nw_p30_bin = ES_R_NW_P30_BANK, error, "nw_p30 bank drifted from the allocator's claim"
.assert .loword(nw_p30_bin) = ES_R_NW_P30_ADDR, error, "nw_p30 address drifted from the allocator's claim"
.segment "BANK23"
nw_p31_bin:
    .incbin "nw_p31.bin"
.assert ^nw_p31_bin = ES_R_NW_P31_BANK, error, "nw_p31 bank drifted from the allocator's claim"
.assert .loword(nw_p31_bin) = ES_R_NW_P31_ADDR, error, "nw_p31 address drifted from the allocator's claim"
.segment "BANK24"
nw_p40_bin:
    .incbin "nw_p40.bin"
.assert ^nw_p40_bin = ES_R_NW_P40_BANK, error, "nw_p40 bank drifted from the allocator's claim"
.assert .loword(nw_p40_bin) = ES_R_NW_P40_ADDR, error, "nw_p40 address drifted from the allocator's claim"
.segment "BANK25"
nw_p41_bin:
    .incbin "nw_p41.bin"
.assert ^nw_p41_bin = ES_R_NW_P41_BANK, error, "nw_p41 bank drifted from the allocator's claim"
.assert .loword(nw_p41_bin) = ES_R_NW_P41_ADDR, error, "nw_p41 address drifted from the allocator's claim"
.segment "BANK26"
nw_p50_bin:
    .incbin "nw_p50.bin"
.assert ^nw_p50_bin = ES_R_NW_P50_BANK, error, "nw_p50 bank drifted from the allocator's claim"
.assert .loword(nw_p50_bin) = ES_R_NW_P50_ADDR, error, "nw_p50 address drifted from the allocator's claim"
.segment "BANK27"
nw_p51_bin:
    .incbin "nw_p51.bin"
.assert ^nw_p51_bin = ES_R_NW_P51_BANK, error, "nw_p51 bank drifted from the allocator's claim"
.assert .loword(nw_p51_bin) = ES_R_NW_P51_ADDR, error, "nw_p51 address drifted from the allocator's claim"
.segment "BANK28"
nw_p60_bin:
    .incbin "nw_p60.bin"
.assert ^nw_p60_bin = ES_R_NW_P60_BANK, error, "nw_p60 bank drifted from the allocator's claim"
.assert .loword(nw_p60_bin) = ES_R_NW_P60_ADDR, error, "nw_p60 address drifted from the allocator's claim"
.segment "BANK29"
nw_p61_bin:
    .incbin "nw_p61.bin"
.assert ^nw_p61_bin = ES_R_NW_P61_BANK, error, "nw_p61 bank drifted from the allocator's claim"
.assert .loword(nw_p61_bin) = ES_R_NW_P61_ADDR, error, "nw_p61 address drifted from the allocator's claim"
.segment "BANK30"
nw_p70_bin:
    .incbin "nw_p70.bin"
.assert ^nw_p70_bin = ES_R_NW_P70_BANK, error, "nw_p70 bank drifted from the allocator's claim"
.assert .loword(nw_p70_bin) = ES_R_NW_P70_ADDR, error, "nw_p70 address drifted from the allocator's claim"
.segment "BANK31"
nw_p71_bin:
    .incbin "nw_p71.bin"
.assert ^nw_p71_bin = ES_R_NW_P71_BANK, error, "nw_p71 bank drifted from the allocator's claim"
.assert .loword(nw_p71_bin) = ES_R_NW_P71_ADDR, error, "nw_p71 address drifted from the allocator's claim"
.segment "BANK32"
nw_rows0_bin:
    .incbin "nw_rows0.bin"
.assert ^nw_rows0_bin = ES_R_NW_ROWS0_BANK, error, "nw_rows0 bank drifted from the allocator's claim"
.assert .loword(nw_rows0_bin) = ES_R_NW_ROWS0_ADDR, error, "nw_rows0 address drifted from the allocator's claim"
.segment "BANK33"
nw_rows1_bin:
    .incbin "nw_rows1.bin"
.assert ^nw_rows1_bin = ES_R_NW_ROWS1_BANK, error, "nw_rows1 bank drifted from the allocator's claim"
.assert .loword(nw_rows1_bin) = ES_R_NW_ROWS1_ADDR, error, "nw_rows1 address drifted from the allocator's claim"
.segment "BANK34"
nw_rows2_bin:
    .incbin "nw_rows2.bin"
.assert ^nw_rows2_bin = ES_R_NW_ROWS2_BANK, error, "nw_rows2 bank drifted from the allocator's claim"
.assert .loword(nw_rows2_bin) = ES_R_NW_ROWS2_ADDR, error, "nw_rows2 address drifted from the allocator's claim"
.segment "CODE"
.assert (ES_R_NW_WLO0_BANK & 1) = 0 && ES_R_NW_WLO1_BANK = ES_R_NW_WLO0_BANK + 1 && ES_R_NW_WHI0_BANK = ES_R_NW_WLO0_BANK + 2, error, "the wheel's sheets must be two whole 64 KiB banks, low then high"
.assert (ES_R_NW_SLO0_BANK & 1) = 0 && ES_R_NW_SHI0_BANK = ES_R_NW_SLO0_BANK + 2, error, "the small sheets likewise"

.assert ES_R_NW_MHI0_BANK = ES_R_NW_MLO0_BANK + 2 && (ES_R_NW_MLO0_BANK & 1) = 0, error, "the moon's sheets likewise"
.assert ES_R_NW_ROWS1_BANK = ES_R_NW_ROWS0_BANK + 1 && ES_R_NW_ROWS2_BANK = ES_R_NW_ROWS0_BANK + 2, error, "the tower's rows run on from bank to bank"

.include "scenes/show.asm"
scene_irq = show::nw_irq            ; for the IRQ vector above: ca65 2.18 knows no scope
                                    ; ahead of its text

; --- sm_nmi_hook: the VBlank window -----------------------------------------
sm_nmi_hook:
    .a8
    .i16
    jsr show::nw_nmi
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
    jsr region_init
.ifdef NW_DIAG
    jsr sa1_boot
    lda #nw_job_boot
    jsr sa1_call
    jsr sa1_wait
    jmp show::diag              ; the console check takes the machine over
.endif
    ; ---- the audio chip, while interrupts are off (tad-audio.inc) ------------
    sep #$20
    .a8
    jsl Tad_Init
    jsr sf_sfx_reset
    lda #TadAudioMode::STEREO
    sta Tad_audioMode
    lda #Song::nightwheel_song
    jsr Tad_LoadSong
    rep #$20
    .a16
    jsr sa1_boot
    lda #nw_job_boot
    jsr sa1_call
    jsr sa1_wait
.ifdef NW_SNAP
    jsr show::sn_boot
.endif
    ldx #(SCENE_SHOW * 2)
    jsr (sm_enter_tab, x)
    ; ---- irq.asm's arm sequence: timer, enable, unmask -----------------------
    lda #show::NW_V_BOT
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
    sep #$20
    .a8
    jsr sf_audio_tick           ; one sound a frame, then the driver
    rep #$20
    .a16
    jsr show::nw_sync
    bra @loop
