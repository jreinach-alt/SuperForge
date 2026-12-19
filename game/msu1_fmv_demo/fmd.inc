; =============================================================================
; fmd.inc — msu1_fmv_demo's vocabulary (docs/105)
; =============================================================================
JOY_A     = 1 << 7               ; the ES_INP_* bit layout (JOY1's)
JOY_B     = 1 << 15
JOY_START = 1 << 12

FMD_TRACK      = 1               ; the soundtrack: <rom>-1.pcm
; TICK: ok -- how long a demo card stays up: ~20% longer at 50 Hz, cosmetic.
FMD_HOLD       = 120             ; frames the end card holds before the status
FMD_SETTLE     = 3               ; film ticks before the first start (the
                                 ;   boot's auto-joypad read has settled)
FMD_LIVE       = $FF             ; US_LIVE once started and armed
; TICK: ok -- how long the status screen stays up: 12 s at 50 Hz, cosmetic.
FMD_STATUS_HOLD = 600            ; frames the status screen stays (10 s)

FMD_WHY_NO_CHIP   = 1            ; the status scene's boot reasons
FMD_WHY_NO_STREAM = 2

; US_RPT: the last film's report (words), copied from ES_FV2_DIAG at exit
FMD_R_FLAGS  = 0                 ; ES_FV2_FLAGS (b2 = the slow stream played)
FMD_R_FAILS  = 2                 ; short transfers (DAS not 0)
FMD_R_FCODE  = 4                 ; ...the last one's window: 1 W1, 2 W2, 3 W3,
                                 ;   4 palette
FMD_R_FDAS   = 6                 ; ...its DAS left
FMD_R_SEQBAD = 8                 ; sequence-word mismatches
FMD_R_LATEFL = 10                ; flips off the console's clock
FMD_R_RESYNC = 12                ; re-seeks
FMD_R_LATE   = 14                ; window overruns past a deadline
FMD_R_FLIPS  = 16                ; pictures put up (the flip count)
FMD_R_FFRAME = 18                ; the last short transfer's frame
FMD_R_WORDS  = 10

; the status text (BG3 rows/cols)
FMD_ROW_TITLE = 4
FMD_ROW_REV   = 7
FMD_ROW_MODE  = 9
FMD_ROW_FAIL  = 11
FMD_ROW_SEQ   = 12
FMD_ROW_WHY   = 13               ; the boot reason (no film), or the clock
FMD_ROW_LATE  = 14
FMD_ROW_HINT  = 17
FMD_COL       = 3

SCENE_FILM   = 0
SCENE_STATUS = 1
