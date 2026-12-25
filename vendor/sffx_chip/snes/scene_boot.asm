; SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
; Runs one display list and notes the outcome: the console side of the scene tests.
;   $00:FF00  list pointer (32 bits)
;   $00:FF04  what to copy to $71:C000 first: bytes - 1 (0 = nothing), bank, all from offset 0
;   $00:FF07  test of the idle-write rule: so many bytes stored to $70:0010 after GO, then 16 by DMA
;   $00:FF08  test of ABORT: turns of a short loop after GO, then ABORT and GO again; 0 = none
;   $00:FF0A  test of ABORT_WAIT: 1, 2 = after GO an ABORT, then one byte to $70:0010 that begins 62 or
;             64 master clocks after it; 3, 4 = the same after the first read of the job's error; 5, 6 =
;             after a RESET; 7 = 4 display frames after the job, STATUS not read. 8 to 13 = as 1, 2, 5, 6, 3, 4
;             with a GO instead of the byte; 14 = ABORT and GO in one write. 0 = none
; WRAM $0300: 1 = done, 2 = no chip, 3 = the wait ran out; $0301 STATUS, $0302 ERROR,
; $0304-$0313 the PERF registers, $0314-$0319 what $2002-$2007 read.
.p816
.smart
.include "sfx.inc"

RESULT = $0300

SFX_HEADER "SFX SCENE TEST       ", stub, stub, reset, stub

.segment "PARAMS"
list:   .dword 0
bytes:  .word 0
bank:   .byte 0
poke:   .byte 0
stop:   .word 0
early:  .byte 0

; HBlank has just begun: 400 master clocks at least without a refresh pause. A8
.macro AT_HBLANK
    .local in, out
in: bit $4212
    bvs in
out:
    bit $4212
    bvc out
.endmacro

.segment "CODE"
stub:
    rti

reset:
    sei
    clc
    xce
    rep #$38
    .a16
    .i16
    ldx #$1FFF
    txs
    lda #0
    tcd
    sep #$20
    .a8
    pha
    plb
    lda #$8F
    sta $2100
    stz $4200
    stz RESULT
    stz $0200
    SFX_DETECT
    beq :+
    lda #2
    sta RESULT
    jmp idle
:
    rep #$20
    .a16
    lda bytes
    beq go
    phb
    ldx #0
    ldy #$C000
    sep #$20
    .a8
    lda bank                        ; the source bank goes into the MVN, which runs in WRAM
    sta $0212
    lda #$54
    sta $0210
    lda #$71
    sta $0211
    lda #$6B                        ; RTL
    sta $0213
    rep #$20
    .a16
    lda bytes
    jsl $000210
    plb
go:
    lda list
    sta SFX_LIST
    lda list+2
    sta SFX_LIST+2
    sep #$20
    .a8
    lda #SFX_GO
    sta SFX_CTRL
    lda early
    beq :+
    jmp too_early
:   ldx stop
    beq :++
:   dex
    bne :-
    lda #SFX_ABORT
    sta SFX_CTRL
    SFX_AFTER_ABORT
    lda #SFX_GO
    sta SFX_CTRL
:
started:
    lda poke
    beq :++
    rep #$20
    .a16
    and #$00FF
    tax
    sep #$20
    .a8
:   txa
    sta f:$70000F,x
    dex
    bne :-
    stz $2181                       ; WRAM $7E:0000 on, through the B bus
    stz $2182
    stz $2183
    lda #$80
    sta $4310
    sta $4311
    ldx #$0100
    stx $4312
    lda #$70
    sta $4314
    ldx #16
    stx $4315
    lda #$02
    sta $420B
:
    ldy #600                        ; display frames at most
wait:
    lda SFX_STATUS
    and #SFX_BUSY
    beq done
    lda $4212                       ; count the starts of VBlank
    and #$80
    cmp $0200
    beq wait
    sta $0200
    cmp #0
    beq wait
    dey
    bne wait
    lda #SFX_ABORT
    sta SFX_CTRL
    lda #3
    bra note
done:
    lda poke
    beq :+
    sta f:$700200                   ; idle again: this one is allowed
:   lda #1
note:
    pha
    lda SFX_STATUS
    sta RESULT+1
    lda SFX_ERROR
    sta RESULT+2
    ldx #15
:   lda SFX_PERF,x
    sta RESULT+4,x
    dex
    bpl :-
    ldx #5                          ; the MSU-1's name, when a data file is beside the image
:   lda $2002,x
    sta RESULT+20,x
    dex
    bpl :-
    pla
    sta RESULT
idle:
    bra idle

; From the end of the access that starts the wait: 24 for the LDA's fetches, 6 (a register) or 8
; (WRAM) for its read, 32 for the STA's fetches; then the write begins. Before a GO: 38 or 40, and 24
; for the STY's fetches (its high byte, 0, goes to STATUS and clears nothing).
.macro WAIT_FRAMES                  ; error 6 comes after 1.5
    .local more, in, out
    ldx #4
more:
in: bit $4212
    bmi in
out:
    bit $4212
    bpl out
    dex
    bne more
.endmacro
.macro BYTE_62
    lda a:$4212
    sta f:$700010
    jmp early_noted
.endmacro
.macro BYTE_64
    lda a:$0200
    sta f:$700010
    jmp early_noted
.endmacro
.macro GO_62
    .local on
    bra on
on: lda #0
    sty SFX_CTRL
    jmp early_gone
.endmacro
.macro GO_64
    lda z:$00
    lda #0
    sty SFX_CTRL
    jmp early_gone
.endmacro
.macro CUT with
    lda #with
    AT_HBLANK
    sta SFX_CTRL
.endmacro
.macro READ_ERROR
    WAIT_FRAMES
    AT_HBLANK
    lda SFX_STATUS
.endmacro

too_early:
    .a8
    .i16
    ldy #SFX_GO
    rep #$20
    .a16
    lda early
    and #$00FF
    asl
    tax
    sep #$20
    .a8
    jmp (early_modes,x)
early_modes:
    .word 0, abort_byte62, abort_byte64, error_byte62, error_byte64, reset_byte62, reset_byte64, unread
    .word abort_go62, abort_go64, reset_go62, reset_go64, error_go62, error_go64, same_write
abort_byte62:
    CUT SFX_ABORT
    BYTE_62
abort_byte64:
    CUT SFX_ABORT
    BYTE_64
reset_byte62:
    CUT SFX_RESET
    BYTE_62
reset_byte64:
    CUT SFX_RESET
    BYTE_64
error_byte62:
    READ_ERROR
    BYTE_62
error_byte64:
    READ_ERROR
    BYTE_64
unread:
    WAIT_FRAMES
    sta f:$700010
    jmp early_noted
abort_go62:
    CUT SFX_ABORT
    GO_62
abort_go64:
    CUT SFX_ABORT
    GO_64
reset_go62:
    CUT SFX_RESET
    GO_62
reset_go64:
    CUT SFX_RESET
    GO_64
error_go62:
    READ_ERROR
    GO_62
error_go64:
    READ_ERROR
    GO_64
same_write:
    CUT SFX_ABORT|SFX_GO
early_gone:                         ; that job runs to its end as always
    ldx #0
    jmp started
early_noted:
    ldx #$1000                      ; the wait has long ended when the result is there
:   dex
    bne :-
    lda #1
    jmp note
