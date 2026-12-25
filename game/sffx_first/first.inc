; =============================================================================
; first.inc - sffx_first's vocabulary (sffx_hall's hall.inc comes before it)
; =============================================================================
FR_STAGES   = 8
FR_DONE     = FR_STAGES + 1
FR_VERSION  = 1                     ; the chip interface this was written for
FR_FRAMES   = 8                     ; TICK: ok -- a bound on waiting, as sffx_view's

; TICK: ok -- a bound on waiting too: a second without a new picture on the screen
; (the longest that is right: a stop's reading back moves on every second frame)
FR_STILL    = 60

; the screen: lines 0-27, cells 0-31
FR_HEAD     = 2
FR_FIRST    = 5                     ; stage 1's line; the others every second one
FR_DETAIL   = 21                    ; what was wrong, three lines
FR_PHOTO    = 25
FR_PHOTO_OK = 21                    ; after PLAYED OK
FR_PROMPT   = 23
FR_NOTE     = 3                     ; two lines, right under the headline
FR_FLIGHT   = 25
FR_COL      = 2
FR_VALUE    = 18                    ; the column of OK and the numbers
FR_ATTR     = (7 << 10) | (1 << 13) ; BG3 palette 7, priority
.define FR_AT(row, col) (((row) * 32 + (col)) * 2)

; the pattern of stage 2: word i of the 128 KB is START + i x STEP. STEP is odd, so
; all 65,536 words differ, and any address line that is stuck or tied to another
; puts a word where a different one belongs. The second pass is the complement:
; every bit of every byte has then been read as 0 and as 1.
FR_P_START  = (90 << 8) + 60
FR_P_STEP   = (158 << 8) + 53
FR_Q_START  = $FFFF - FR_P_START
FR_Q_STEP   = $10000 - FR_P_STEP

; first_exp, by offset (tools/gen_sffx_first.py)
FX_SUM      = 8                     ; the ROM's sum, then its complement
FX_PICTURE  = 32                    ; stage 5
FX_AFTER    = 36                    ; stage 7
FX_CHECKS   = 40                    ; stage 6's six
FX_TABLES   = 64
