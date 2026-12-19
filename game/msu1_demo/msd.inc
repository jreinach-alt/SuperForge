; =============================================================================
; msd.inc — msu1_demo's vocabulary (docs/104)
; =============================================================================
JOY_A     = 1 << 7               ; the ES_INP_* bit layout (JOY1's)
JOY_X     = 1 << 6

MSD_TRACK      = 1               ; the music: <rom>-1.pcm
; TICK: ok -- a cosmetic volume fade: ~20% longer at 50 Hz, nothing keys off it.
MSD_FADE_STEP  = 4               ; volume units per frame: 255 -> 0 in 64 frames
MSD_VOL_HALF   = 128

MSD_SRC_MSU      = 0             ; the track streams from the MSU-1
MSD_SRC_NO_CHIP  = 1             ; no MSU-1: the SPC plays the song
MSD_SRC_NO_TRACK = 2             ; MSU-1, but the track is missing: SPC song

; the status text (BG3 rows/cols)
MSD_ROW_TITLE = 1
MSD_ROW_AUDIO = 24
MSD_ROW_VIDEO = 25
MSD_ROW_KEYS  = 27
MSD_COL       = 2

SCENE_PLAY = 0
