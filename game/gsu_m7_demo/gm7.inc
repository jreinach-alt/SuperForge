; =============================================================================
; gm7.inc — gsu_m7_demo's geometry, object layout and input vocabulary
; =============================================================================
; The floor geometry here and tools/gsu/opoly_ref.py (TOP, LINES, S_FAR,
; S_NEAR, PIVOT, WORLD) are ONE contract: the GSU's inverse-projection tables
; are generated from opoly_ref's copy, the pose blob from the Makefile's
; gen_pose_tables arguments, and tests/test_gsu_m7_demo.py checks the floor
; the PPU draws against opoly_ref's model of it.

HUD_LINES = 32                      ; lines 0..31: the Mode 1 BG3 HUD band
SB_LINES    = HUD_LINES
SB_MODE_TOP = $09                   ; Mode 1, BG3 priority
SB_MODE_BOT = $07                   ; Mode 7
SB_TM_TOP   = $04                   ; BG3 only: no sprite over the HUD
SB_TM_BOT   = $11                   ; BG1 (the floor) + OBJ (the solids)

GM7_POSE_LINES = 192
.assert GM7_POSE_LINES = 224 - HUD_LINES, error, "pose blob rows disagree with the seam"
PIVOT_LINE = 208                    ; the camera's own floor point (opoly_ref PIVOT)
HEAD_MASK  = 63
WORLD_MASK16 = $3FFF                ; 1024 px x 16 sub-px, wrapping

CAM0_X = 512                        ; the start: the middle of the plane,
CAM0_Y = 560                        ;   looking toward -y (pose 0)
; TICK: ok — the demo's flight speed per frame: PAL flies ~17% slower by wall
; time, nothing keys off it.
GM7_SPEED_SHIFT = 3                 ; step = sin64 >> 3 sixteenths = 2 px/frame
GM7_NOBJ_START = 8
; TICK: ok — a cosmetic spin of the demo's solids (per frame), nothing keys off it.
GM7_SPIN1 = 2                       ; yaw steps per frame
; TICK: ok — as GM7_SPIN1.
GM7_SPIN2 = 1                       ; tilt steps per frame

GM7_OBJ_STRIDE = 10                 ; world x, world y, hover h, yaw0, tilt0

JOY_R      = 1 << 4
JOY_L      = 1 << 5
JOY_X      = 1 << 6
JOY_Y      = 1 << 14
JOY_A      = 1 << 7
JOY_RIGHT  = 1 << 8
JOY_LEFT   = 1 << 9
JOY_DOWN   = 1 << 10
JOY_UP     = 1 << 11
JOY_START  = 1 << 12
JOY_SELECT = 1 << 13
JOY_B      = 1 << 15

; The HUD band is 4 text rows (lines 0..31). Row 0 is left blank: line 0 is
; never displayed and most CRTs hide the top lines. The cart header carries
; the title, so the three visible rows carry the readouts.
GM7_ROW_C   = 1                     ; "CRC rrrr vvvv MATCH    GO eeee": the
                                    ; self-check (shown atlas in Game Pak RAM
                                    ; vs OBJ VRAM) and the GSU error code
GM7_ROW_A   = 2                     ; "FACES nnnn TRIS nnnn  FPS nnnn"
GM7_ROW_B   = 3                     ; "GSU nnnn0 KHZ  OBJ nnnn  PIPE nnnn"
GM7_CRC_RAM_C  = 5
GM7_CRC_VRAM_C = 10
GM7_VERDICT_C  = 15
GM7_GO_C       = 24
GM7_ERR_C      = 27
GM7_FACES_C = 7
GM7_TRIS_C  = 17
GM7_FPS_C   = 27
GM7_CLOCK_C = 5
GM7_OBJ_C   = 19
GM7_PIPE_C  = 28
GM7_KHZ_FAST = $2148
GM7_KHZ_SLOW = $1074

SCENE_FLY = 0
