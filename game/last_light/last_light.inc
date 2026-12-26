; =============================================================================
; last_light.inc - last_light's vocabulary (docs/notes/106)
; =============================================================================
JOY_START  = 1 << 12             ; the ES_INP_* bit layout (JOY1's)
JOY_SELECT = 1 << 13

LL_TRACK   = 1                   ; the soundtrack: last_light-1.pcm
; TICK: ok -- how long the dark last picture stays: 20% longer at 50 Hz, cosmetic.
LL_HOLD    = 60                  ; frames before the film starts again
LL_SETTLE  = 3                   ; film ticks before the first start (the
                                 ;   boot's auto-joypad read has settled)
LL_LIVE    = $FF                 ; US_LIVE once started and armed

LL_WHY_NO_CHIP = 1               ; why there is no film (US_WHY)
LL_WHY_NO_FILM = 2

; US_RPT: the player's checks (words), added up at every film exit. All but
; LL_R_FLIPS are faults, and read zero on a clean run.
LL_R_FAILS  = 0                  ; short transfers (DAS not 0)
LL_R_SEQBAD = 2                  ; pictures out of order (the sequence word)
LL_R_LATEFL = 4                  ; pictures put up off the console's clock
LL_R_RESYNC = 6                  ; re-seeks
LL_R_LATE   = 8                  ; window overruns past a deadline
LL_R_FLIPS  = 10                 ; pictures shown
LL_R_WORDS  = 6
LL_R_FAULTS = 5                  ; ...the first five are the faults

LL_TXT_NUM   = 32                ; US_TXT past its 32 B of line: ln_dec's number
LL_TXT_SEEN  = 34                ;   ...and whether a digit is out yet

LL_COL       = 3                 ; the text (BG3 rows/cols)
LL_ROW_TITLE = 5
LL_ROW_A     = 8                 ; the sentence, or the verdict
LL_ROW_B     = 10

SCENE_FILM  = 0
SCENE_NOTES = 1
