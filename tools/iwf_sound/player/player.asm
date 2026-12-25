; A bare ROM that plays the bank for tools/iwf_sound/record.py: no picture, one
; mailbox at $7E:0200. The game does not use this file.
.p816
.smart
LOROM = 1
.define TAD_CODE_SEGMENT "CODE"
.define TAD_PROCESS_SEGMENT "CODE"
.include "tad-audio.s"

BOX_SFX  = $0200            ; effect to queue, $FF none
BOX_PAN  = $0201
BOX_SONG = $0202            ; song to load, $FF none
BOX_CMD  = $0203            ; TadCommand, $FF none
BOX_P0   = $0204
BOX_P1   = $0205
COUNT   = $0206            ; 16 bits
READY    = $0208            ; 1: a song is playing

.segment "CODE"
RESET:
    sei
    clc
    xce
    rep #$38
    .a16
    .i16
    ldx #$1eff
    txs
    lda #0
    tcd
    sep #$20
    .a8
    pha
    plb
    stz $4200
    stz $420b
    stz $420c
    lda #$80
    sta $2100
    ldx #7
    lda #$ff
:   sta BOX_SFX, x
    dex
    bpl :-
    stz COUNT
    stz COUNT+1
    stz READY
    ldx #0                          ; the console's own start, before the driver's upload
:   dex
    bne :-
    jsl Tad_Init
    lda #TadAudioMode::STEREO
    sta Tad_audioMode
    ldx #512
    jsr Tad_SetTransferSize
    lda #1
    jsr Tad_LoadSong
@frame:
:   lda $4212
    bmi :-
:   lda $4212
    bpl :-
    rep #$20
    .a16
    inc COUNT
    sep #$20
    .a8
    lda BOX_SONG
    cmp #$ff
    beq :+
    jsr Tad_LoadSong
    lda #$ff
    sta BOX_SONG
:   lda BOX_CMD
    cmp #$ff
    beq :+
    lda BOX_P0
    rep #$20
    .a16
    and #$ff
    tax
    lda BOX_P1
    and #$ff
    tay
    sep #$20
    .a8
    lda BOX_CMD
    jsr Tad_QueueCommandOverride
    lda #$ff
    sta BOX_CMD
:   lda BOX_SFX
    cmp #$ff
    beq :+
    rep #$20
    .a16
    lda BOX_PAN
    and #$ff
    tax
    sep #$20
    .a8
    lda BOX_SFX
    jsr Tad_QueuePannedSoundEffect
    lda #$ff
    sta BOX_SFX
:   jsl Tad_Process
    stz READY
    jsr Tad_IsSongPlaying
    bcc @frame
    inc READY
    bra @frame
NMI:
    rti

.segment "HEADER"
    .byte "IWF SOUND PLAYER     "
    .byte $20, $00, $08, $00, $01, $33, $00
    .word $ffff, $0000
.segment "VECTORS"
    .word NMI, NMI, NMI, NMI, NMI, NMI, NMI, NMI
    .word NMI, NMI, NMI, NMI, NMI, NMI, RESET, NMI
