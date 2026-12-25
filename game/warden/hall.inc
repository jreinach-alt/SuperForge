; =============================================================================
; hall.inc - sffx_hall's vocabulary
; =============================================================================
JOY_A     = 1 << 7                  ; ES_INP_* bits (JOY1's)
JOY_X     = 1 << 6
JOY_L     = 1 << 5
JOY_R     = 1 << 4
JOY_B     = 1 << 15
JOY_Y     = 1 << 14
JOY_START = 1 << 12
JOY_UP    = 1 << 11
JOY_DOWN  = 1 << 10
JOY_LEFT  = 1 << 9
JOY_RIGHT = 1 << 8

; US_RPT, the result of a flight
HR_PROB  = 0                        ; ES_SFV_PROB
HR_SHOWN = 2                        ; pictures shown
HR_SLOW  = 4                        ; ...of them up too long
HR_LATE  = 6                        ; upload windows skipped or late
HR_FAILS = 8                        ; transfers that came back short
HR_WORST = 10                       ; the dearest picture, clocks / 1,024
HR_ERROR = 12                       ; the chip's error code
HR_REFUSED = 14                     ; the test twin's refused stores
HR_NMI   = 16                       ; the line the chain went on behind the NMI, at worst
HR_END   = 18                       ; the line its last write was over, at worst
HR_PART2 = 20                       ; the line part 2 of the upload was over, at worst
HR_GATE  = 22                       ; times the letterbox did not come
HR_DIFF  = 24                       ; words on screen that are not the chip's; $FFFF: not asked
HR_WORDS = 13

HALL_W = 224
HALL_H = 144

SCENE_FLY    = 0
SCENE_STATUS = 1

; A = A limited to lo..hi, all signed 16 bits
.macro HALL_CLAMP lo, hi
    eor #(1 << 15)
    cmp #.loword(lo) ^ (1 << 15)
    bcs :+
    lda #.loword(lo) ^ (1 << 15)
:   cmp #.loword(hi) ^ (1 << 15)
    bcc :+
    lda #.loword(hi) ^ (1 << 15)
:   eor #(1 << 15)
.endmacro
