; =============================================================================
; fmd.inc — msu1_fmv_demo's vocabulary (docs/105)
; =============================================================================
JOY_A     = 1 << 7               ; the ES_INP_* bit layout (JOY1's)

FMD_TRACK      = 1               ; the soundtrack: <rom>-1.pcm
FMD_HOLD       = 120             ; frames the end card holds before a replay

FMD_WHY_NO_CHIP   = 1            ; the fallback scene's reasons
FMD_WHY_NO_STREAM = 2

; the fallback's text (BG3 rows/cols)
FMD_ROW_TITLE = 10
FMD_ROW_WHY   = 13
FMD_ROW_HINT  = 15
FMD_COL       = 3

SCENE_FILM     = 0
SCENE_FALLBACK = 1
