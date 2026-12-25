; =============================================================================
; game.inc - Ironworks' vocabulary
; =============================================================================
JOY_A      = 1 << 7                 ; ES_INP_* bits (JOY1's)
JOY_X      = 1 << 6
JOY_L      = 1 << 5
JOY_R      = 1 << 4
JOY_B      = 1 << 15
JOY_Y      = 1 << 14
JOY_SELECT = 1 << 13
JOY_START  = 1 << 12
JOY_UP     = 1 << 11
JOY_DOWN   = 1 << 10
JOY_LEFT   = 1 << 9
JOY_RIGHT  = 1 << 8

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
HR_DIFF  = 20                       ; words on screen that are not the chip's; $FFFF: not asked
HR_WORDS = 11

PIC_W = 224
PIC_H = 144

SCENE_PLAY   = 0
SCENE_STATUS = 1

UNIT = 32                           ; a world unit in a coordinate

; ---- the body and the doors: fpw_body.asm, fpw_world.asm ----------------------------
FPW_TALL      = 64 * UNIT
FPW_CLIMB     = 20 * UNIT
FPW_FALL      = 1 * UNIT            ; a step, each step
FPW_FALL_MAX  = 15 * UNIT
FPW_PASS      = 72                  ; units a door has risen when one fits through
FPW_DOOR_STEP = 9                   ; (tools/gen_iwf.py has a matrix for each height: DOOR_STEP)
.assert ZT_BYTES = 64, error, "a zone's row"
FPW_DOOR_STAY = 45
FPW_RAY_STEP  = 32 * UNIT           ; nothing that hides a machine is thinner than 40
fpw_classes   = TB_CLASSES

; ---- the player ----------------------------------------------------------------------
EYE_UP     = 58 * UNIT
WALK       = 240                    ; 7.5 units a step, 225 a second
RUN        = 368
JUMP       = 300

FAR_AWAY   = 14400                  ; 900 units, in half coordinates

; ---- a zone's row, US_ZT: tools/gen_iwf.py zone_data -----------------------------------
ZT_VIS     = 0
ZT_VISAT   = 2
ZT_DOORS   = 4
ZT_ROOMS   = 6
ZT_WAYS    = 8
ZT_PORTALS = 10
ZT_ACTORS  = 12
ZT_ITEMS   = 14
ZT_PALS    = 16
ZT_FX      = 18
ZT_NDOORS  = 20
ZT_NACTORS = 22
ZT_NITEMS  = 24
ZT_X       = 26
ZT_Z       = 28
ZT_YAW     = 30
ZT_SWX     = 32
ZT_SWZ     = 34
ZT_SETUP   = 36
ZT_RAY     = 40
ZT_WALK    = 44
ZT_ON      = 48
ZT_LOGO    = 52
ZT_FOG     = 56
ZT_DOOR_AT = 60
ZT_ITEM_AT = 62
ZT_BYTES   = 64

; a door's row: list (4), x, z, floor, flags, height
DR_LIST  = 0
DR_X     = 4
DR_Z     = 6
DR_FLOOR = 8
DR_FLAGS = 10
DR_HIGH  = 12
DR_ROOMS = 14                       ; the two it lies between, bits
DOOR_AUTO     = 1 << 0
DOOR_KEY      = 1 << 1
DOOR_SWITCHED = 1 << 2
DOOR_HIDDEN   = 1 << 3
DOOR_STAYS    = 1 << 4
DOOR_ONE_WAY  = 1 << 5
DOOR_REACH    = 84 * UNIT / 2       ; how near is near, in half coordinates

OPT_SKILL = 0
OPT_TURN  = 2
OPT_BOB   = 4
OPT_RUN   = 6
OPT_MARK  = 8

MODE_TITLE = 0
MODE_PLAY  = 2
MODE_PAUSE = 4
MODE_DEAD  = 6
MODE_LEAVE = 8                      ; the picture goes dark, then US_LEAD says what comes
MODE_END   = 10

; A = |A|
.macro ABS16
    bpl :+
    eor #$FFFF
    inc a
:
.endmacro

; A = A / 2, signed
.macro ASR16
    cmp #(1 << 15)
    ror a
.endmacro

; out = a place minus another, in half coordinates (a zone is wider than a signed word)
.macro HALF_DIFF to, from, out
    lda from
    lsr a
    sta z:US_T
    lda to
    lsr a
    sec
    sbc z:US_T
    sta out
.endmacro

; ---- modes -------------------------------------------------------------------------
LEAD_TITLE = 0
LEAD_AGAIN = 2                      ; the same zone from its beginning
LEAD_NEXT  = 4
LEAD_END   = 6

; ---- the player's things -------------------------------------------------------------
HP_FULL     = 100
HP_MOST     = 150
TACKS_MOST  = 200
CHARGES_MOST = 40
TACKS_START = 80
TACKS_OWN   = 10                    ; what it makes itself, two a second
GUN_T       = 0
GUN_B       = 2
T_PERIOD    = 4                     ; steps from shot to shot
B_PERIOD    = 26
SWAP_STEPS  = 10
T_DAMAGE    = 10
RED_STEPS   = 13                    ; pictures the frame is red
SHOT_FAR    = 16000                 ; 1,000 units, in half coordinates

; ---- machines -------------------------------------------------------------------------
STOKER  = 0
RIVETER = 2
WARDEN  = 4

A_NONE   = 0
A_WAIT   = 2                        ; not there before the key is taken
A_SLEEP  = 4
A_WALK   = 6
A_WIND   = 8
A_ATTACK = 10
A_PAIN   = 12
A_DIE    = 14
A_DEAD   = 16

ACTORS_MAX = 24
SHOTS_MAX  = 8
FX_MAX     = 4

FXK_SPARK = 0
FXK_OIL   = 16
FXK_BURST = 32

MAT_FLASH = IW_MAT_FX + 0
MAT_SHOT  = IW_MAT_FX + 1
MAT_FLARE = IW_MAT_FX + 2           ; ...and three behind it

; ---- things: tools/iwf_level.py ---------------------------------------------------------
I_HEALTH  = 0
I_BIG     = 2
I_TACKS   = 4
I_CHARGES = 6
I_KEY     = 8
I_BREAKER = 10

.macro SND name
    lda #SFX::name
    jsr sound
.endmacro
.macro SAY id
    lda #id
    jsr say
.endmacro
