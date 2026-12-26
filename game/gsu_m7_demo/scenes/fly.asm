; =============================================================================
; fly — the one scene: fly over the plane, solids hover above it
; =============================================================================
; The tick moves the camera, spins the solids, writes gsu_opoly's stage and
; publishes it (gop_commit). It never touches the floor registers: the NMI
; points the floor at the camera the SHOWN picture was drawn for
; (view_shown), so a solid and the stone it hovers over always move together
; even when the GSU takes more than one frame per picture.
.scope fly

TXT_ATTR = (7 << 10) | (1 << 13)

enter:
    .a16
    .i16
    lda #(CAM0_X * 16)
    sta z:US_CAM_X
    lda #(CAM0_Y * 16)
    sta z:US_CAM_Y
    stz z:US_HEAD
    stz z:US_TURN
    stz z:US_SPIN
    stz z:US_PAUSED
    stz z:US_MSET
    stz z:US_HUD_SLOT
    stz z:US_CHECK
    lda #$FFFF
    sta z:US_POSE               ; no pose in force yet: the first view sets one
    lda #GM7_NOBJ_START
    sta z:US_NOBJ
    ; ---- gsu_obj / gsu_opoly control words ---------------------------------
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
    sta z:GOBJ_CLSR             ; boot at 21.48 MHz
    sta z:GOBJ_PIPE             ; boot pipelined (the STOP IRQ starts jobs)
    rep #$20
    .a16
    lda z:ES_MTAP_ON            ; THE POWER RULE: an adaptor answered at
    sta z:GOP_HALT              ;   boot -> the GSU is never started
    ; ---- the floor ----------------------------------------------------------
    jsr floor_arm               ; plane + palette + M7SEL (one 32 KB DMA)
    sep #$20
    .a8
    lda #SB_MODE_BOT
    sta a:$2105                 ; BGMODE seed (HDMA overrides per line)
    lda #SB_TM_BOT
    sta a:$212C                 ; TM seed
    rep #$20
    .a16
    jsr band_arm
    jsr persp_arm
    jsr gobj_oam_init
    ; ---- the GSU: the first picture, synchronously -------------------------
    jsr gobj_arm
    jsr build_stage
    jsr gopoly_arm              ; palette always; the GSU only if not halted
    jsr hud_paint               ; after: it says why the GSU is off, if it is
    lda z:GOP_HALT
    bne :+
    ; ---- the boot self-check: still forced blank, NMI masked ---------------
    ldx #0                      ; buffer 0: the picture gopoly_arm showed
    jsr gobj_crc_ram
    jsr gobj_crc_vram
    jsr chk_print
:   .a16
    sep #$20
    .a8
    ldx #0
    jsr view_shown              ; buffer 0's camera (the live one when halted)
    jsr view_live
    lda #((1 << ES_H_M7AB_CH) | (1 << ES_H_M7CD_CH) | (1 << ES_H_BGM_CH) | (1 << ES_H_TMI_CH))
    sta z:ES_SM_NMI+2           ; HDMAEN shadow: matrix pair + both bands
    rep #$20
    .a16
    rts

exit:
    .a16
    .i16
    rts

; --- view_shown: the floor at the camera picture X was drawn for -----------
; CONTRACT fly::view_shown
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   in:       gop_view's SHOWN view (gop_shown wrote it at the copy) —
;             called after gobj_nmi_collect set C, and at enter
;   out:      ES_M7ORG (M7X/M7Y/HOFS/VOFS shadows); the pose pointers only
;             when the pose differs from US_POSE (the one in force). C = 1:
;             the pose changed (persp_set_pose ran); C = 0: it did not, or
;             the GSU is halted
;   clobbers: A, X, Y, N, Z, C
;   tail:     rts
view_shown:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "view_shown"
    lda z:GOP_HALT
    and #GOP_OFF                ; the GSU off for good (not a hold)
    bne @out
    rep #$20
    .a16
    lda f:ES_GOP_VIEW_LONG + GOP_VIEW_SHOWN + 4
    cmp z:US_POSE
    beq @origin                 ; the pose in force already: skip its tables
    sta z:US_POSE
    jsr persp_set_pose
    lda f:ES_GOP_VIEW_LONG + GOP_VIEW_SHOWN + 0
    tax                         ; no scratch word: the NMI can land inside
    lda f:ES_GOP_VIEW_LONG + GOP_VIEW_SHOWN + 2
    tay                         ;   the STOP handler, whose words these are
    jsr origin_set
    sep #$20
    .a8
    sec                         ; the pose changed
    rts
@origin:
    .a16
    lda f:ES_GOP_VIEW_LONG + GOP_VIEW_SHOWN + 0
    tax
    lda f:ES_GOP_VIEW_LONG + GOP_VIEW_SHOWN + 2
    tay
    jsr origin_set
    sep #$20
@out:
    .a8
    clc
    rts

; --- view_live: halted (power rule), the floor follows the live camera -----
; CONTRACT fly::view_live
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      when GOP_HALT: ES_M7ORG and the pose from the scene's camera
;   clobbers: A, X, Y, N, Z, C
;   tail:     rts
view_live:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "view_live"
    lda z:GOP_HALT
    and #GOP_OFF                ; the GSU off for good (not a hold)
    beq @out
    rep #$20
    .a16
    lda z:US_HEAD
    sta z:US_POSE
    jsr persp_set_pose
    lda z:US_CAM_X
    lsr a
    lsr a
    lsr a
    lsr a
    tax
    lda z:US_CAM_Y
    lsr a
    lsr a
    lsr a
    lsr a
    tay
    jsr origin_set
    sep #$20
@out:
    .a8
    rts

; --- origin_set: X = cam x, Y = cam y (world px) -> the origin shadows -----
; CONTRACT fly::origin_set
;   entry:    A16 I16
;   exit:     A16 I16
;   out:      M7X = x, M7Y = y, HOFS = x - 128, VOFS = y - PIVOT_LINE (the
;             camera point projects to screen (128, PIVOT_LINE))
;   clobbers: A, N, Z, C
;   tail:     rts
origin_set:
    .a16
    .i16
    stx z:ES_M7ORG+0
    sty z:ES_M7ORG+2
    txa
    sec
    sbc #128
    sta z:ES_M7ORG+4
    tya
    sec
    sbc #PIVOT_LINE
    sta z:ES_M7ORG+6
    rts

band_arm:
    .a16
    .i16
    sep #$20
    .a8
    ldx #(ES_H_BGM_CH * 16)
    lda #ES_H_BGM_DMAP
    sta f:ES_SM_HDMA_LONG+0, x  ; DMAP: direct, 1 byte
    lda #ES_H_BGM_BBAD
    sta f:ES_SM_HDMA_LONG+1, x  ; BBAD: $2105
    lda #^sb_bgmode_tab
    sta f:ES_SM_HDMA_LONG+4, x  ; A1B
    rep #$20
    .a16
    lda #.loword(sb_bgmode_tab)
    sta f:ES_SM_HDMA_LONG+2, x  ; A1T
    sep #$20
    .a8
    ldx #(ES_H_TMI_CH * 16)
    lda #ES_H_TMI_DMAP
    sta f:ES_SM_HDMA_LONG+0, x  ; DMAP: indirect, 1 byte
    lda #ES_H_TMI_BBAD
    sta f:ES_SM_HDMA_LONG+1, x  ; BBAD: $212C
    lda #^sb_tm_tab
    sta f:ES_SM_HDMA_LONG+4, x  ; A1B: index-table bank
    sta f:ES_SM_HDMA_LONG+7, x  ; DASB: data bank (same bank)
    rep #$20
    .a16
    lda #.loword(sb_tm_tab)
    sta f:ES_SM_HDMA_LONG+2, x
    rts

; --- the stage: camera + every object, for gop_commit -----------------------
; CONTRACT fly::build_stage
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      gop_stage: the object count, the camera in world px, the
;             pose, and all GOP_MAXOBJ object records (the GSU reads the
;             first nobj)
;   clobbers: A, X, Y, N, Z, C
;   tail:     rts
build_stage:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "build_stage"
    lda z:US_NOBJ
    sta f:ES_GOP_STAGE_LONG + GOP_S_NOBJ
    lda z:US_CAM_X
    lsr a
    lsr a
    lsr a
    lsr a
    sta f:ES_GOP_STAGE_LONG + GOP_S_CAMX
    lda z:US_CAM_Y
    lsr a
    lsr a
    lsr a
    lsr a
    sta f:ES_GOP_STAGE_LONG + GOP_S_CAMY
    lda z:US_HEAD
    sta f:ES_GOP_STAGE_LONG + GOP_S_HEAD
    lda #0
    sta f:ES_GOP_STAGE_LONG + GOP_S_BUF
    sta f:ES_GOP_STAGE_LONG + GOP_S_TRIS
    ; the per-frame angle terms: yaw follows the spin AND the camera's turn
    ; (a solid's facing is world-fixed plus its spin)
    lda z:US_MSET
    asl a
    asl a
    asl a
    asl a
    sta z:US_T0                 ; the set's offset (16 B per set)
    lda z:US_SPIN
    asl a                       ; x GM7_SPIN1
    sta z:US_T1
    lda z:US_HEAD
    asl a
    asl a                       ; pose x 4 = the 256-step angle
    clc
    adc z:US_T1
    sta z:US_T1                 ; yaw term
    lda z:US_SPIN
    sta z:US_T2                 ; tilt term (x GM7_SPIN2)
    stz z:US_T3                 ; k x 2
    ldx #0                      ; X = the stage record
    ldy #0                      ; Y = the object table entry
@k:
    .a16
    phx
    lda z:US_T3
    clc
    adc z:US_T0
    tax
    lda a:gop_set_fleet, x
    plx
    sta f:ES_GOP_STAGE_LONG + GOP_S_OBJ + GOP_O_MESH, x
    phx
    ldx z:US_T3
    lda a:gm7_base, x
    plx
    sta f:ES_GOP_STAGE_LONG + GOP_S_OBJ + GOP_O_BASE, x
    lda a:gm7_objs + 6, y
    clc
    adc z:US_T1
    and #255
    sta f:ES_GOP_STAGE_LONG + GOP_S_OBJ + GOP_O_A1, x
    lda a:gm7_objs + 8, y
    clc
    adc z:US_T2
    and #255
    sta f:ES_GOP_STAGE_LONG + GOP_S_OBJ + GOP_O_A2, x
    lda a:gm7_objs + 0, y
    sta f:ES_GOP_STAGE_LONG + GOP_S_OBJ + GOP_O_WX, x
    lda a:gm7_objs + 2, y
    sta f:ES_GOP_STAGE_LONG + GOP_S_OBJ + GOP_O_WY, x
    lda a:gm7_objs + 4, y
    sta f:ES_GOP_STAGE_LONG + GOP_S_OBJ + GOP_O_H, x
    txa
    clc
    adc #GOP_REC
    tax
    tya
    clc
    adc #GM7_OBJ_STRIDE
    tay
    inc z:US_T3
    inc z:US_T3
    lda z:US_T3
    cmp #(GOP_MAXOBJ * 2)
    bcc @k
    rts
.assert gop_set_ico = gop_set_fleet + 16 && gop_set_geo = gop_set_fleet + 32, error, "the mesh-set tables must be consecutive"
.assert GM7_SPIN1 = 2 && GM7_SPIN2 = 1, error, "build_stage hard-codes the spin rates"

tick:
    .a16
    .i16
    ; ---- the GSU first: the stage the LAST tick built -----------------------
    ; Started here, the job runs from right after the NMI instead of after
    ; this tick's input work: a job of nearly a frame (geo x4 at 21.48 MHz)
    ; then ends, with its OAM image built, before the next NMI, and the rate
    ; holds 60 instead of locking to 30 (docs/notes/gsu.md §8.4). The cost is one
    ; frame between the pad and the picture; the floor follows the picture
    ; shown, so the two never disagree.
    jsr gop_commit
    ; ---- edges --------------------------------------------------------------
    lda z:ES_INP_PRESS
    and #JOY_A
    beq @no_a
    lda z:US_NOBJ
    cmp #GOP_MAXOBJ
    bcs @no_a
    inc a
    sta z:US_NOBJ
@no_a:
    lda z:ES_INP_PRESS
    and #JOY_B
    beq @no_b
    lda z:US_NOBJ
    cmp #2
    bcc @no_b
    dec a
    sta z:US_NOBJ
@no_b:
    lda z:ES_INP_PRESS
    and #(JOY_L | JOY_R)
    beq @no_clk
    sep #$20
    .a8
    lda z:GOBJ_CLSR
    eor #1
    sta z:GOBJ_CLSR             ; the next gobj_start applies it
    rep #$20
    .a16
@no_clk:
    lda z:ES_INP_PRESS
    and #JOY_X
    beq @no_pipe
    sep #$20
    .a8
    lda z:GOBJ_PIPE
    eor #1
    sta z:GOBJ_PIPE
    rep #$20
    .a16
@no_pipe:
    lda z:ES_INP_PRESS
    and #JOY_SELECT
    beq @no_set
    lda z:US_MSET
    inc a
    cmp #GOP_SETS
    bcc :+
    lda #0
:   sta z:US_MSET
@no_set:
    lda z:ES_INP_PRESS
    and #JOY_START
    beq @no_pause
    lda z:US_PAUSED
    eor #1
    sta z:US_PAUSED
@no_pause:
    ; ---- a GSU error (sync bound or the NMI watchdog): stop for good --------
    lda z:GOBJ_ERR
    beq :+
    lda z:GOP_HALT
    ora #1
    sta z:GOP_HALT              ; the floor follows the live camera now
:   .a16
    ; ---- Y: the self-check. Hold the GSU; run once the last job is shown ----
    lda z:US_CHECK
    bne @chk_wait
    lda z:ES_INP_PRESS
    and #JOY_Y
    beq @no_chk
    lda z:GOP_HALT
    and #GOP_OFF                ; the GSU off for good (not a hold)
    bne @no_chk                 ; the GSU is off: nothing to compare
    lda #1
    sta z:US_CHECK
    lda z:GOP_HALT
    ora #GOP_HOLD
    sta z:GOP_HALT              ; gop_kick starts no new job
@chk_wait:
    .a16
    lda z:GOBJ_BUSY             ; BUSY and READY (one word): a job in
    bne @no_chk                 ;   flight, or a picture not yet copied
    jsr chk_run
    stz z:US_CHECK
    lda z:GOP_HALT
    and #<~GOP_HOLD
    sta z:GOP_HALT
@no_chk:
    .a16
    ; ---- held: turn (one pose every other frame) and fly --------------------
    inc z:US_TURN
    lda z:US_TURN
    and #1
    bne @no_turn
    lda z:ES_INP_CUR
    and #JOY_LEFT
    beq :+
    lda z:US_HEAD
    inc a
    and #HEAD_MASK
    sta z:US_HEAD
:   lda z:ES_INP_CUR
    and #JOY_RIGHT
    beq @no_turn
    lda z:US_HEAD
    dec a
    and #HEAD_MASK
    sta z:US_HEAD
@no_turn:
    lda z:ES_INP_CUR
    and #(JOY_UP | JOY_DOWN)
    beq @no_fly
    jsr fly_step
@no_fly:
    lda z:US_PAUSED
    bne :+
    inc z:US_SPIN
:   jsr build_stage             ; the next tick's job
.ifdef ::FLY_OWN_HUD                ; a rail that paints its own HUD
    rts                         ;   (game/gsu_msu_proof)
.else
    jmp hud_step
.endif

; TICK: ok — the main loop calls fly_step once per frame by design: the flight
; controls are per-frame (PAL flies slower by wall time), nothing keys off it.
; --- fly_step: forward (Up) = -(sin, cos) of the pose; Down = back ---------
fly_step:
    .a16
    .i16
    lda z:US_HEAD
    asl a
    tax
    lda a:gop_sin64, x          ; s x 256
    jsr speed
    sta z:US_T0
    lda a:gop_sin64 + 32, x     ; c x 256 (+16 entries)
    jsr speed
    sta z:US_T1
    lda z:ES_INP_CUR
    and #JOY_UP
    beq @back
    lda z:US_CAM_X
    sec
    sbc z:US_T0
    and #WORLD_MASK16
    sta z:US_CAM_X
    lda z:US_CAM_Y
    sec
    sbc z:US_T1
    and #WORLD_MASK16
    sta z:US_CAM_Y
    rts
@back:
    lda z:US_CAM_X
    clc
    adc z:US_T0
    and #WORLD_MASK16
    sta z:US_CAM_X
    lda z:US_CAM_Y
    clc
    adc z:US_T1
    and #WORLD_MASK16
    sta z:US_CAM_Y
    rts

; A = a signed 8.8 unit -> A = it >> GM7_SPEED_SHIFT, arithmetic
speed:
    .a16
    .i16
    .repeat ::GM7_SPEED_SHIFT
    cmp #$8000
    ror a
    .endrepeat
    rts

; ---- the HUD ---------------------------------------------------------------
hud_paint:
    .a16
    .i16
    ldx #ES_V_TEXT_CHR
    ldy #.loword(font_bin)
    lda #^font_bin
    jsr text_upload_font
    lda #TXT_ATTR
    ldx #ES_V_TEXT_MAP
    ldy #ES_V_TEXT_MAP_WORDS
    jsr text_clear_map
    lda #TXT_ATTR
    sta z:ES_TXT_TMP
    ldy #.loword(s_crc)
    ldx #(ES_V_TEXT_MAP + GM7_ROW_C * 32 + 1)
    jsr puts
    ldy #.loword(s_go)
    ldx #(ES_V_TEXT_MAP + GM7_ROW_C * 32 + GM7_GO_C)
    jsr puts
    jsr chk_print_go
    lda z:GOP_HALT
    and #GOP_OFF                ; the GSU off for good (not a hold)
    beq @labels
    ldy #.loword(s_off)
    ldx #(ES_V_TEXT_MAP + GM7_ROW_C * 32 + GM7_CRC_RAM_C)
    jsr puts
    ldy #.loword(s_power)       ; why: the power rule, or a hung GSU
    lda z:GOBJ_ERR
    beq :+
    ldy #.loword(s_gotime)
:   .a16
    ldx #(ES_V_TEXT_MAP + GM7_ROW_B * 32 + 1)
    jsr puts
    bra @regs
@labels:
    ldy #.loword(s_faces)
    ldx #(ES_V_TEXT_MAP + GM7_ROW_A * 32 + 1)
    jsr puts
    ldy #.loword(s_tris)
    ldx #(ES_V_TEXT_MAP + GM7_ROW_A * 32 + 12)
    jsr puts
    ldy #.loword(s_fps)
    ldx #(ES_V_TEXT_MAP + GM7_ROW_A * 32 + 23)
    jsr puts
    ldy #.loword(s_gsu)
    ldx #(ES_V_TEXT_MAP + GM7_ROW_B * 32 + 1)
    jsr puts
    ldy #.loword(s_khz)
    ldx #(ES_V_TEXT_MAP + GM7_ROW_B * 32 + GM7_CLOCK_C + 4)
    jsr puts
    ldy #.loword(s_obj)
    ldx #(ES_V_TEXT_MAP + GM7_ROW_B * 32 + 15)
    jsr puts
    ldy #.loword(s_pipe)
    ldx #(ES_V_TEXT_MAP + GM7_ROW_B * 32 + 24)
    jsr puts
@regs:
    sep #$20
    .a8
    lda #ES_C_TEXT_PAL
    sta a:$2121
    stz a:$2122                 ; colour 0: transparent slot
    stz a:$2122
    lda #$84                    ; colour 1: dark navy
    sta a:$2122
    lda #$10
    sta a:$2122
    lda #$E0                    ; colour 2: amber
    sta a:$2122
    lda #$02
    sta a:$2122
    lda #$FF                    ; colour 3: white
    sta a:$2122
    lda #$7F
    sta a:$2122
    lda #ES_V_TEXT_MAP_SC_BASE
    sta a:$2109                 ; BG3SC
    lda #ES_V_TEXT_CHR_NBA
    sta a:$210C                 ; BG34NBA
    stz a:$2111                 ; BG3HOFS
    stz a:$2111
    stz a:$2112                 ; BG3VOFS
    stz a:$2112
    rep #$20
    .a16
    rts

; --- chk_print: the self-check line (forced blank: direct VRAM writes) -----
; In/out: A16/I16. Clobbers A, X, Y, ES_TXT_PTR, ES_TXT_TMP.
chk_print:
    .a16
    .i16
    lda #TXT_ATTR
    sta z:ES_TXT_TMP
    lda z:GOBJ_CRC_RAM
    ldx #(ES_V_TEXT_MAP + GM7_ROW_C * 32 + GM7_CRC_RAM_C)
    jsr text_put_hex4
    lda z:GOBJ_CRC_VRAM
    ldx #(ES_V_TEXT_MAP + GM7_ROW_C * 32 + GM7_CRC_VRAM_C)
    jsr text_put_hex4
    ldy #.loword(s_match)
    lda z:GOBJ_CRC_RAM
    cmp z:GOBJ_CRC_VRAM
    beq :+
    ldy #.loword(s_mismatch)
:   .a16
    ldx #(ES_V_TEXT_MAP + GM7_ROW_C * 32 + GM7_VERDICT_C)
    jsr puts
chk_print_go:
    .a16
    .i16
    lda #TXT_ATTR
    sta z:ES_TXT_TMP
    lda z:GOBJ_ERR
    ldx #(ES_V_TEXT_MAP + GM7_ROW_C * 32 + GM7_ERR_C)
    jmp text_put_hex4

; --- chk_run: the self-check on demand (tick: GSU idle, held, last shown) ---
; The shown buffer in Game Pak RAM is the one the last copy carried (nothing
; has drawn since: the GSU is held and idle, nothing waits in READY), so its
; CRC must equal the CRC of OBJ tiles 0..127. VRAM reads need forced blank,
; and the NMI hook moves VMADD: the VRAM pass runs with the NMI masked and
; the screen blanked (two to three frames of black).
; In/out: A16/I16.
chk_run:
    .a16
    .i16
    lda z:GOBJ_SHOWB
    and #$00FF
    tax
    jsr gobj_crc_ram            ; display on: the GSU is stopped, RAN = 0
    sep #$20
    .a8
    stz a:$4200                 ; NMITIMEN: NMI + auto-joypad off
    lda a:$4210                 ; acknowledge a pending NMI
    jsr sm_blank_force          ; INIDISP: forced blank
    rep #$20
    .a16
    jsr gobj_crc_vram
    jsr chk_print
    sep #$20
    .a8
    jsr sm_blank_release        ; INIDISP from the shadow
    lda a:$4210                 ; no stale NMI fires mid-frame on re-enable
    lda #$81
    sta a:$4200                 ; NMITIMEN as main.asm boots it
    rep #$20
    .a16
    rts

puts:
    .a16
    .i16
    sty z:ES_TXT_PTR
    sep #$20
    .a8
    lda #^s_crc
    sta z:ES_TXT_PTR+2
    rep #$20
    .a16
    jmp text_puts

; TICK: ok — one HUD field per frame by design: a UI cadence, nothing keys off it.
hud_step:
    .a16
    .i16
    lda z:GOP_HALT
    and #GOP_OFF                ; the GSU off for good (not a hold)
    beq :+
    lda z:GOBJ_ERR              ; stopped: keep the error code on the HUD
    beq @done
    lda #TXT_ATTR
    sta z:ES_TXT_TMP
    lda z:GOBJ_ERR
    ldx #(ES_V_TEXT_MAP + GM7_ROW_C * 32 + GM7_ERR_C)
    jmp text_queue_hex4
:   .a16
    lda #TXT_ATTR
    sta z:ES_TXT_TMP
    lda z:US_HUD_SLOT
    inc a
    cmp #6
    bcc :+
    lda #0
:   sta z:US_HUD_SLOT
    asl a
    tax
    jmp (hud_tab, x)
@done:
    rts

hud_tab: .word hud_faces, hud_tris, hud_fps, hud_clock, hud_nobj, hud_pipe

; the face / triangle tables: 9 words per set (0..8 objects), consecutive
hud_faces:
    .a16
    .i16
    jsr set_nobj_index
    lda a:gop_faces_fleet, x
    ldx #(ES_V_TEXT_MAP + GM7_ROW_A * 32 + GM7_FACES_C)
    jmp text_queue_hex4

hud_tris:
    .a16
    .i16
    jsr set_nobj_index
    lda a:gop_tris_fleet, x
    ldx #(ES_V_TEXT_MAP + GM7_ROW_A * 32 + GM7_TRIS_C)
    jmp text_queue_hex4
.assert gop_faces_ico = gop_faces_fleet + 18 && gop_faces_geo = gop_faces_fleet + 36, error, "the face tables must be consecutive"
.assert gop_tris_ico = gop_tris_fleet + 18 && gop_tris_geo = gop_tris_fleet + 36, error, "the triangle tables must be consecutive"

; X = mset x 18 + nobj x 2
set_nobj_index:
    .a16
    .i16
    lda z:US_MSET
    asl a
    sta z:US_T3
    asl a
    asl a
    asl a
    clc
    adc z:US_T3                 ; x 18
    adc z:US_NOBJ
    adc z:US_NOBJ
    tax
    rts

hud_fps:
    .a16
    .i16
    lda z:GOBJ_FPS
    and #63
    asl a
    tax
    lda a:gop_bcd, x
    ldx #(ES_V_TEXT_MAP + GM7_ROW_A * 32 + GM7_FPS_C)
    jmp text_queue_hex4

hud_clock:
    .a16
    .i16
    lda z:GOBJ_CLSR
    and #1
    beq :+
    lda #GM7_KHZ_FAST
    bra @q
:   .a16
    lda #GM7_KHZ_SLOW
@q:
    ldx #(ES_V_TEXT_MAP + GM7_ROW_B * 32 + GM7_CLOCK_C)
    jmp text_queue_hex4

hud_nobj:
    .a16
    .i16
    lda z:US_NOBJ
    ldx #(ES_V_TEXT_MAP + GM7_ROW_B * 32 + GM7_OBJ_C)
    jmp text_queue_hex4

hud_pipe:
    .a16
    .i16
    lda z:GOBJ_PIPE
    and #1
    ldx #(ES_V_TEXT_MAP + GM7_ROW_B * 32 + GM7_PIPE_C)
    jmp text_queue_hex4

; ---- the solids: world x, world y, hover px, yaw0, tilt0 -------------------
; Around the start (512, 560) and ahead of it (pose 0 looks toward -y).
gm7_objs:
    .word 512, 520, 10,   0,   0
    .word 480, 500, 16,  37, 101
    .word 548, 494, 12,  74, 202
    .word 500, 460, 20, 111,  47
    .word 536, 440, 14, 148, 148
    .word 458, 430, 18, 185, 249
    .word 576, 420, 22, 222,  94
    .word 516, 392, 24,   3, 195
.assert * - gm7_objs = GOP_MAXOBJ * GM7_OBJ_STRIDE, error, "one gm7_objs row per object"
gm7_base:                           ; the colour ramp per slot: 2 + 4 (k % 3)
    .word 2, 6, 10, 2, 6, 10, 2, 6

s_crc:   .byte "CRC", 0
s_go:    .byte "GO", 0
s_match: .byte "MATCH   ", 0
s_mismatch: .byte "MISMATCH", 0
s_off:   .byte "OFF", 0
s_gotime: .byte "GSU STOPPED: GO TIMEOUT", 0
s_faces: .byte "FACES", 0
s_tris:  .byte "TRIS", 0
s_fps:   .byte "FPS", 0
s_gsu:   .byte "GSU", 0
s_khz:   .byte "0 KHZ", 0
s_obj:   .byte "OBJ", 0
s_pipe:  .byte "PIPE", 0
s_power: .byte "MULTITAP: GSU OFF (POWER)", 0

.endscope
