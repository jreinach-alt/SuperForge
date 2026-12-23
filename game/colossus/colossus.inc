; =============================================================================
; colossus.inc — the rail's vocabulary (pure equates; tools/gen_colossus_assets.py
; holds the same numbers and tests/test_colossus.py compares the picture)
; =============================================================================
JOY_UP    = 1 << 11
JOY_DOWN  = 1 << 10
JOY_LEFT  = 1 << 9
JOY_RIGHT = 1 << 8
JOY_A     = 1 << 7
JOY_SELECT = 1 << 13
JOY_ANY   = JOY_UP | JOY_DOWN | JOY_LEFT | JOY_RIGHT | JOY_A

; ---- the wheel on the picture --------------------------------------------------
COLO_UP         = 12            ; tile rows of wheel above the hub...
COLO_DN         = 8             ; ...and below it: the deck hides the rest
COLO_HUB_COL    = 14            ; the hub is at the left edge of map column 14
COLO_MAP_ROW    = 1             ; the first wheel row's map row
COLO_SET        = 352           ; tiles in a wheel set
COLO_BLANK_TILE = 768
; ---- the pinion: always life size -----------------------------------------------
COLO_PIN_SX     = 293           ; 8/7 texel a pixel (8.8): the console's pixels
COLO_PIN_SY     = 256           ;   are 8:7 wide, and round must look round
COLO_PIN_CEN    = (64 << 8) + 192 ; texture centres: v, u
COLO_SMALL_CEN  = (64 << 8) + 64
COLO_WHEEL_CEN  = (128 << 8) + 128
COLO_TURN_MASK  = (1 << 10) - 1
COLO_PIN_BANK   = $C0 + ES_R_COLO_SLO0_BANK / 2
COLO_PAIR_BANK  = $C0 + ES_R_COLO_P00_BANK / 2 ; its eight neighbour sheets follow each other
COLO_WTEX_BANK  = $C0 + ES_R_COLO_WLO0_BANK / 2
COLO_PIN_PHASE  = 52            ; its teeth in the wheel's gaps (measured: least overlap)
COLO_PIN_X      = 203 - 32
COLO_PIN_Y      = 54 - 32
; ---- sprites (OAM entries, front first) -----------------------------------------
COLO_O_SPARK = 0
COLO_O_MAN   = 32
COLO_O_BIKE  = 33
COLO_O_PIN   = 34
COLO_O_STEAM = 38
COLO_OAM_LOW = 128 * 4          ; the OAM image: entries, then the size bits
COLO_OAM_HI  = COLO_OAM_LOW
COLO_OAM_ALL = COLO_OAM_LOW + 32
; tile and attribute words: front priority, the palette, the first name
COLO_LOOK_STEAM = (3 << 12) | (1 << 9) | 128
COLO_LOOK_MAN   = (3 << 12) | (2 << 9) | 192
COLO_LOOK_BIKE  = (3 << 12) | (2 << 9) | (1 << 8)
COLO_LOOK_PIN   = (3 << 12) | (4 << 9)
COLO_LOOK_SPARK = (3 << 12) | (1 << 8) | 4
COLO_O_TEXT  = 48
COLO_TEXT_MAX = 80
COLO_LOOK_TEXT = (3 << 12) | (3 << 9) | (1 << 8)
COLO_SPARKS  = 32
COLO_PUFFS   = 8
COLO_Y0      = 12               ; picture line p is OAM y = p + 12
COLO_FEET    = 135              ; the keeper's and the bicycle's top line
COLO_MESH_X  = 185              ; where the wheel and the pinion bite
COLO_MESH_Y  = 66

SCENE_SHOW = 0
