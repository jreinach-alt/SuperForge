; =============================================================================
; gd.inc — gsu_demo's geometry and input vocabulary (pure equates)
; =============================================================================

; --- $4218 bit positions (shifts: a bare 4096 reads as a VRAM address) ----
JOY_R      = 1 << 4
JOY_X      = 1 << 6
JOY_L      = 1 << 5
JOY_DOWN   = 1 << 10
JOY_UP     = 1 << 11
JOY_START  = 1 << 12
JOY_SELECT = 1 << 13

; --- the HUD: BG3, below the canvas (lines 72..199) -------------------------
GD_ROW_C    = 25                    ; "CRC rrrr vvvv MATCH    GO eeee": the
                                    ; self-check (Game Pak RAM vs VRAM CRC)
                                    ; and gsu_run_sync's GO-timeout code
GD_CRC_RAM_C  = 5
GD_CRC_VRAM_C = 10
GD_VERDICT_C  = 15
GD_GO_C       = 24
GD_ERR_C      = 27
GD_ROW_A    = 26                    ; "FACES nnnn  TRIS nnnn  FPS nnnn"
GD_ROW_B    = 27                    ; "GSU CLOCK nnnn0 KHZ" / the power stop
GD_FACES_C  = 7
GD_TRIS_C   = 17
GD_FPS_C    = 26
GD_CLOCK_C  = 11

GD_NOBJ_START = 8                   ; one row of mixed solids at boot
; TICK: ok — a cosmetic spin of the demo's solids: ~20% slower by wall time at
; 50 Hz, nothing keys off it.
GD_SPIN1    = 1                     ; angle steps per frame (about Y, X)
GD_SPIN2    = 2

; the HUD's clock field: the first four decimal digits of the GSU clock in
; kHz, as packed BCD (the label supplies the trailing "0 KHZ")
GD_KHZ_FAST = $2148                 ; 21.48 MHz (CLSR = 1)
GD_KHZ_SLOW = $1074                 ; 10.74 MHz (CLSR = 0)

SCENE_PLAY = 0
