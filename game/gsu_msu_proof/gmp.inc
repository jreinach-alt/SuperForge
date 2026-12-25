; =============================================================================
; gmp.inc — gsu_msu_proof's vocabulary. The data file's layout here and in
; tools/gen_gsu_msu_proof.py are ONE contract; tests/test_gsu_msu_proof.py
; compares the loaded WRAM with the file itself.
; =============================================================================
GMP_TRACK      = 1                  ; <rom>-1.pcm: the tones, looping
GMP_TRACK_FILM = 2                  ; <rom>-2.pcm: the film's soundtrack, once
; TICK: ok — a cosmetic volume ramp at a scene change, nothing keys off it
GMP_FADE_STEP  = 12                 ; volume units per frame

; the .msu file starts with msu1_fmv2's own 64-byte header; this ROM's fields
; sit in the part of it that player leaves alone
GMP_HDR        = 40                 ; "SFGM", u16 version 2, u16 0, u32 offset
GMP_VERSION    = 2
GMP_CHUNK      = 1024               ; bytes read per game frame
GMP_ROWS       = GMP_CHUNK / 16
GMP_QCHUNKS    = 16                 ; chunks per quarter (16 KB, one seek)
GMP_VWORDS     = 256                ; words checked per game frame
; TICK: ok — a work budget split over game frames; nothing keys off its length
GMP_VSTEPS     = 128                ; frames of checking
; TICK: ok — a few frames in which a test reads the block; nothing keys off it
GMP_HOLD       = 4                  ; frames the loaded block stands unchecked
; TICK: ok — a settling time before the counters are judged; nothing keys off it
GMP_WARMUP     = 90
GMP_LOADS      = 3                  ; loads before the scene is done...
; TICK: ok — how long the solids fly at least; nothing keys off it
GMP_SHOW       = 600                ; ...and the frames it lasts at least

; the block: word 0 = GMP_SEED, word n+1 = word n x 5 + GMP_STEP (mod 65536).
; 32,768 different words, so a dropped, doubled or misplaced byte shows.
GMP_SEED       = $5346
GMP_STEP       = $3619

GMP_ST_WARMUP  = 0
GMP_ST_SEEK    = 1
GMP_ST_WAIT    = 2                  ; the chip is moving to the quarter
GMP_ST_READ    = 3
GMP_ST_HOLD    = 4
GMP_ST_VERIFY  = 5
GMP_ST_IDLE    = 6                  ; nothing (more) to load

; the result, in the order of gmp_lines
GMP_P_TESTING  = 0
GMP_P_OK       = 1
GMP_P_NOCHIP   = 2
GMP_P_NOTRACK  = 3
GMP_P_FILE     = 4
GMP_P_SEEK     = 5
GMP_P_DATA     = 6
GMP_P_LOST     = 7
GMP_P_LATE     = 8
GMP_P_MUSIC    = 9
GMP_P_GSU      = 10
GMP_P_POWER    = 11
GMP_P_SLOW     = 12
GMP_P_FTRACK   = 13
GMP_P_FSTALL   = 14
GMP_P_FDATA    = 15
GMP_P_FLATE    = 16
GMP_P_FMUSIC   = 17

; US_GMP_REP, words: kept past the scenes that measured them
GMP_R_FPS      = 0
GMP_R_ERR      = 2                  ; GOBJ_ERR
GMP_R_FLIPS    = 4                  ; pictures the film put up
GMP_R_FAILS    = 6                  ; transfers that came back short
GMP_R_SEQBAD   = 8                  ; records with the wrong sequence word
GMP_R_LATE     = 10                 ; windows past a deadline + late flips
GMP_R_RESYNC   = 12                 ; re-seeks
GMP_R_REV      = 14                 ; the console's CPU (low byte) and PPU2
GMP_R_WORDS    = 8

; the solids' HUD (BG3, rows 1-3; row 0 is lost to a television's edge)
GMP_ROW_RES    = 1
GMP_ROW_A      = 2                  ; "FPS 0000 LOST 0000 LATE 0000"
GMP_ROW_B      = 3                  ; "LOADS 0000 BAD 0000 MUSIC xxx"
GMP_COL        = 1
GMP_FPS_C      = 5
GMP_LOST_C     = 15
GMP_LATE_C     = 25
GMP_LOADS_C    = 7
GMP_BAD_C      = 16
GMP_LINE_CH    = 28                 ; a result line: 7 groups of 4 cells
GMP_SLOTS      = 12                 ; 7 result groups + 5 counters

; the film scene
; TICK: ok — VBlanks, the unit the video itself runs in
GMF_SETTLE     = 3                  ; ticks before the stream starts
GMF_HOLD       = 30                 ; ticks the last picture is held
GMF_LIMIT      = 900                ; ticks after which the film has stalled
GMF_EAR0       = 60                 ; the soundtrack is listened for between
GMF_EAR1       = 200                ;   these ticks (the film is 5 s long)

SCENE_RESULT   = 2                  ; game.toml's order (SCENE_FLY = 0)
SCENE_FILM     = 1
