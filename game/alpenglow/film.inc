; =============================================================================
; film.inc - alpenglow's bindings and numbers
; =============================================================================
FS_HAZE_BANK = ES_R_AG_HAZE_BANK    ; fly_scene: where FS_HAZE points
FS_HAZE_OFF = ES_R_AG_HAZE_ADDR + AG_STEPS * FS_HAZE_ROWS * 2
FS_HAZE_BLACK = FS_HAZE_OFF + 2
FS_HAZE_LIT = FS_HAZE_OFF + 4      ; no haze, but light is added (build.py)
JOY_START  = 1 << 12
SCENE_FILM = 0
; a picture's row in film_cam, 32 bytes (tools/alpenglow/build.py, `rows`)
CR_X       = 0                      ; world px mod 1,024, both: the ring in VRAM is no larger
CR_Y       = 2
CR_HEAD    = 4                      ; 1,024 a turn, left of north
CR_ALT     = 6                      ; the eye's height x 64, 256 = 117 px
CR_INV     = 8                      ; and what is left of a world px from there
CR_NOSE    = 10                     ; s8 lines the horizon is down; then the step of palettes, haze, light
CR_PAN     = 12                     ; the panorama's column
CR_U       = 14                     ; the plane, quarter camera px: to the right, up, ahead
CR_H       = 16
CR_D       = 18
CR_YAW     = 20                     ; yaw | pitch
CR_ROLL    = 22                     ; roll | how much lighter than the light says
CR_SU      = 24                     ; its shadow; $8000: hidden
CR_SD      = 26
CR_SUN     = 28                     ; u8 the light's heading, u8 the sun's or the moon's canvas line
CR_SUNX    = 30                     ; s16 its column, $8000: neither is in view
; and 16 bytes more, in film_more
CR_LEAN    = 0                      ; the picture's lean: three words for the GSU (scene_ref.py, `leaning`)
CR_TILT    = 6                      ; the panorama's first column and step (fly_scene)
CR_PATH    = 10                     ; the sun on the water: how strong, its x, where water is (scene_ref.py, `path`)
PATH_COLS  = 14 * 17 + ((15 * 17) << 8)     ; its colours: the lamps', each twice
; the recorded valley (tools/alpenglow/tape.py): 8 bytes a picture
TR_AT      = 0                      ; its packed bytes: address, bank, how many
TR_BANK    = 2
TR_BYTES   = 4
TR_TILES   = 6                      ; new tiles
TL_WHEN    = 0                      ; and 8 a piece of the floor that comes back: beside which picture,
TL_FROM    = 2                      ;   from where in ag_floor2, how many bytes, to which VRAM word
TL_BYTES   = 4
TL_TO      = 6
V_BARS     = 28
V_LINE     = FS_BOTV - V_BARS       ; the first line below its pictures: a longer blank
V_MAP      = 15 << 10               ; VRAM words behind ES_V_M7: 2 x 16 rows; under them the ready tiles
V_READY    = V_SOLID * 16
V_ODD      = 54 * 32                ; scene.gsu, FS_VODD
V_FIRST    = 240                    ; tiles beside the plane's part of the canvas; the others lie behind the plane's own
TAPE_CHARS = FW_CHARS << 4          ; BG1's tiles from 0 on, BG2's stay
TAPE_MAP   = (ES_V_M7 + V_MAP) >> 8
; the stage's events
CE_GONE    = 1 << 6                 ; + slot
CE_LIST    = 1 << 7                 ; + list
CE_LIGHT   = CE_LIST | CE_GONE      ; + 1 and 12 words: which cells are light; + 0: none
CE_SONG    = CE_LIGHT + 2           ; and its channels
CE_SOUND   = CE_LIGHT + 3           ; and which
CE_PIECE   = CE_LIGHT + 4           ; address, how many, bytes: a piece for the chip's pool
CE_OWN     = CE_LIGHT + 5           ; how many, cells (row x 16 + column): what stands in the light, behind CE_LIGHT + 1
CE_NEXT    = $FF
PIECES     = 4                      ; that many can wait: a picture brings one, late ones their own
TS_LIT     = (1 << 8) | 3           ; light is added to the floor, to ranges and sky
TONE_OWN   = $F0 << 8               ; (scene.gsu, FR_FAR) every face its own ramp
SHADE_FIRST = 2000                  ; the shadow is painted before everything
; TICK: ok - 1/256 frame a frame of 60 Hz; a 50 Hz console's frames are longer
FILM_NTSC  = 256
FILM_PAL   = 308
CATCH      = 32                     ; more, while the picture is behind the song
.assert CATCH * 2 * 4 = 256, error, "film: a picture does not make good a quarter of a frame"
AG_TURN    = 1 << 10                ; panorama columns, px, in a full turn
TOP_BAR    = 16                     ; the canvas starts on this line
; TICK: ok - how long the title waits for somebody, in frames, then the film begins by itself
.ifdef AG_USB
TITLE_FOR  = 90                     ; nobody is there
.else
TITLE_FOR  = 1800
.endif
FILM_REACH = 700 * 4                ; quarter px
