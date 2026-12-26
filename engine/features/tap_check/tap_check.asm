; =============================================================================
; tap_check.asm — a multiplayer adaptor in port 2? One boot-time detection
; =============================================================================
; The SuperFX power rule's question (docs/notes/gsu.md §1), for a game that has no
; use for players 3 and 4. The sequence is mtap_init's (docs/102 §2, fullsnes):
; strobe high, 8 clocks of $4017 bit 1 -> byte A; strobe low, 8 more -> byte B;
; an adaptor is there iff A = $FF and B <> $FF.

; --- tap_check_init: ES_MTAP_ON = 1 when an adaptor answers -------------------
; CONTRACT tap_check_init
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      ES_MTAP_ON = 1 when an adaptor answered in port 2, else 0;
;             WRIO = $FF (all lines released); every pad latched again and the
;             strobe low, as the automatic read needs it
;   clobbers: A, X, N, Z, C
;   assumes:  ONCE, from MAIN's boot block, interrupts disabled and the
;             automatic joypad read OFF (init.inc's state): it clocks port 2 by
;             hand, which would corrupt an automatic read in flight
;   tail:     rts
tap_check_init:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "tap_check_init"
    stz z:ES_MTAP_ON                ; both detection bytes start at 0
    sep #$20
    .a8
    lda #$FF
    sta a:$4201                     ; WRIO: all lines released
    lda #$01
    sta a:$4016                     ; strobe ON
    ldx #8
@det_a:
    .a8
    lda a:$4017
    lsr a
    lsr a                           ; C = bit 1 (port 2 pin 5)
    rol z:ES_MTAP_ON                ; byte A
    dex
    bne @det_a
    stz a:$4016                     ; strobe OFF
    ldx #8
@det_b:
    .a8
    lda a:$4017
    lsr a
    lsr a
    rol z:ES_MTAP_ON + 1            ; byte B
    dex
    bne @det_b
    ldx #0
    lda z:ES_MTAP_ON
    cmp #$FF
    bne @verdict                    ; nothing forced pin 5 high
    lda z:ES_MTAP_ON + 1
    cmp #$FF
    beq @verdict                    ; stuck high: not pad data
    inx
@verdict:
    .a8
    lda #$01
    sta a:$4016                     ; latch every pad again...
    stz a:$4016                     ; ...and leave the strobe low
    rep #$20
    .a16
    stx z:ES_MTAP_ON
    rts
