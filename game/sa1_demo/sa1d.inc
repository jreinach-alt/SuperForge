; =============================================================================
; sa1d.inc — the sa1_demo rail's vocabulary (pure equates)
; =============================================================================
JOY_A     = 1 << 7
JOY_X     = 1 << 6                ; the self-check, on demand

SA1D_ENG_CPU = 0
SA1D_ENG_SA1 = 1

; The angle's rate: 12/16 of a step per NTSC frame (a turn in ~5.7 s),
; carried by the timebase so PAL turns at the same speed per real second.
SA1D_ANG_RATE = 12              ; TICK: ok — the BASE rate TS_STEP scales
                                ;   (play.asm TS_ANG_BASE), not a frame count

; S-CPU mode draws the WHOLE image inside one tick, the way a plain cart
; running this update would: the tick overruns, the frame loop misses
; VBlanks, and frames-per-image is the S-CPU's real throughput. (A slice
; sized to fit one frame would only measure the slice size.)
SA1D_CPU_SLICE = 128

; The bitmap's place on BG1: a 16x16-tile block at tile (8, 6).
SA1D_TX = 8
SA1D_TY = 6
SA1D_BLANK_TILE = 256

; Character conversion parameters: 4bpp (1), 16 tiles per bitmap row (2^4).
SA1D_CDMA = (4 << 2) | 1
SA1D_HALF_BYTES = 4096          ; 64 rows = 128 tiles = one present VBlank

SCENE_PLAY = 0
