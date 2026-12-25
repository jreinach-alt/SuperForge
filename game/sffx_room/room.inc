; =============================================================================
; room.inc - sffx_room's vocabulary
; =============================================================================
JOY_L     = 1 << 5                  ; ES_INP_* bits (JOY1's)
JOY_R     = 1 << 4
JOY_START = 1 << 12
JOY_UP    = 1 << 11
JOY_DOWN  = 1 << 10
JOY_LEFT  = 1 << 9
JOY_RIGHT = 1 << 8

RR_PROB  = 0                        ; US_RPT: ES_SFV_PROB, 0 = nothing went wrong
RR_GEMS  = 2                        ; gems taken
RR_LOST  = 4                        ; pictures in which the chip left triangles out

SCENE_PLAY   = 0
SCENE_STATUS = 1
