; =============================================================================
; nightwheel.inc — the rail's vocabulary (pure equates; tools/gen_nightwheel_assets.py
; holds the same numbers and tests/test_nightwheel.py compares the picture)
; =============================================================================
JOY_UP    = 1 << 11
JOY_DOWN  = 1 << 10
JOY_LEFT  = 1 << 9
JOY_RIGHT = 1 << 8
JOY_A     = 1 << 7
JOY_SELECT = 1 << 13
JOY_ANY   = JOY_UP | JOY_DOWN | JOY_LEFT | JOY_RIGHT | JOY_A

; ---- the wheel on the picture --------------------------------------------------
NW_UP         = 12            ; tile rows of wheel above the hub...
NW_DN         = 8             ; ...and below it: the deck hides the rest
NW_HUB_COL    = 14            ; the hub is at the left edge of map column 14
NW_MAP_ROW    = 1             ; the first wheel row's map row
NW_SET        = 352           ; tiles in a wheel set
NW_BLANK_TILE = 351             ; set 0's last: no picture reaches it, so it stays clear
; ---- the tower: 664 lines, the roof at the top, the hall at the bottom ----------
NW_CAM_HALL    = 464
NW_CAM_ROOF    = 0
NW_SWAP_LO     = 216            ; between these only wall shows: the live part and
NW_SWAP_HI     = 256            ;   the palettes change here
NW_MATH_HALL   = %10000001      ; subtract the light's table from BG1, the wheel
NW_MATH_ROOF   = %10100000      ; ... from the backdrop, the sky
; ---- the moon ---------------------------------------------------------------------
NW_MOON_X      = 128            ; its middle on the picture, and its last height
NW_MOON_Y      = 84
NW_MOON_ROW    = 88             ; its middle's line in BG1's map: row 11
NW_MOON_BANK   = $C0 + ES_R_NW_MLO0_BANK / 2
NW_MOON_CEN2   = (192 << 8) + 64 ; the half-size sheet's centre, beside the pinion's
NW_HW_MOON     = 1980           ; the moon's tables behind the wheel's
NW_LIGHT_MOON  = 1280
NW_ZOOM_MOON   = 2048
NW_PATH_MOON   = 4096
NW_SKY         = 2560
; ---- the pinion: always life size -----------------------------------------------
NW_PIN_SX     = 293           ; 8/7 texel a pixel (8.8): the console's pixels
NW_PIN_SY     = 256           ;   are 8:7 wide, and round must look round
NW_PIN_CEN    = (64 << 8) + 192 ; texture centres: v, u
NW_SMALL_CEN  = (64 << 8) + 64
NW_WHEEL_CEN  = (128 << 8) + 128
NW_TURN_MASK  = (1 << 10) - 1
NW_PIN_BANK   = $C0 + ES_R_NW_SLO0_BANK / 2
NW_PAIR_BANK  = $C0 + ES_R_NW_P00_BANK / 2 ; its eight neighbour sheets follow each other
NW_WTEX_BANK  = $C0 + ES_R_NW_WLO0_BANK / 2
NW_PIN_PHASE  = 52            ; its teeth in the wheel's gaps (measured: least overlap)
NW_PIN_X      = 203 - 32
NW_PIN_Y      = 54 - 32
; ---- sprites (OAM entries, front first) -----------------------------------------
NW_O_SPARK = 0
NW_O_MAN   = 32
NW_O_BIKE  = 33
NW_O_PIN   = 34
NW_O_STEAM = 38
NW_OAM_LOW = 128 * 4          ; the OAM image: entries, then the size bits
NW_OAM_HI  = NW_OAM_LOW
NW_OAM_ALL = NW_OAM_LOW + 32
; tile and attribute words: front priority, the palette, the first name
NW_LOOK_STEAM = (3 << 12) | (1 << 9) | 128
NW_LOOK_MAN   = (3 << 12) | (2 << 9) | 192
NW_LOOK_BIKE  = (3 << 12) | (2 << 9) | (1 << 8)
NW_LOOK_PIN   = (3 << 12) | (4 << 9)
NW_LOOK_SPARK = (3 << 12) | (1 << 8) | 4
NW_O_POST   = 46                 ; the crank with nobody at it
NW_O_CAGE   = 47                 ; the lift with nobody in it
NW_O_TEXT  = 48
NW_TEXT_MAX = 80
NW_STARS     = 22
NW_LOOK_STAR = (1 << 12) | (1 << 9) | (1 << 8) ; behind the moon and the roof
NW_LOOK_TEXT = (3 << 12) | (3 << 9) | (1 << 8)
NW_SPARKS  = 32
NW_PUFFS   = 8
NW_Y0      = 12               ; picture line p is OAM y = p + 12
NW_FEET    = 135              ; the keeper's and the bicycle's top line
NW_MESH_X  = 185              ; where the wheel and the pinion bite
NW_MESH_Y  = 66

SCENE_SHOW = 0
