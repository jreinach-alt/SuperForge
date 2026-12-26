; =============================================================================
; sbd.inc — sa1_boost_demo's vocabulary (pure equates)
; =============================================================================
; The physics (tools/sbd_reference.py mirrors every line of it):
;   positions and velocities in 1/128 px; per substep, per axis:
;     d  = attractor - (p >> 7)                  (pixels, signed)
;     v  = mul_q8(v + mul_q8(d << 4, SBD_K), SBD_DAMP)
;     p += v, reflected (p clamped, v negated) at 0 and SBD_XMAX / SBD_YMAX
;   mul_q8(a, k) = floor(a * k / 256) — engine/features/boost's bst_mul_q8
SBD_MAX      = 128              ; the OAM's sprite count
SBD_N0       = 8                ; sparks at boot (the sweep's start)
SBD_SUBSTEPS = 4                ; physics substeps per update
SBD_K        = 8                ; attraction, /256 of (d << 4)
SBD_DAMP     = 240              ; velocity kept per substep, /256
SBD_XMAX     = 247 * 128        ; 247 px: an 8-px sprite stays on screen
SBD_YMAX     = 215 * 128
SBD_SETTLE   = 4                ; updates ignored after the count changes
SBD_HOLD     = 128              ; full-rate updates that prove a count holds:
                                ; one whole period of the attractor (play.asm)
SBD_COARSE   = 8                ; the sweep's first stride
SBD_CONFIRM  = 3 * SBD_HOLD    ; updates the fine phase holds each count for
SBD_PARK     = 240 << 8         ; an OAM entry's first word: X = 0, Y = $F0

JOY_UP    = 1 << 11
JOY_DOWN  = 1 << 10
JOY_L     = 1 << 5
JOY_R     = 1 << 4

SCENE_PLAY = 0

; The FastROM mirror: bank $80 + n maps the ROM of bank n at 6 master clocks
; per fetch once MEMSEL = 1. Only the plain build jumps there (the SA-1 board
; keeps the S-CPU on slow ROM, docs/notes/sa1.md §4).
SBD_FASTROM_BANK = $800000
