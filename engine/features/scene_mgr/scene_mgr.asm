; =============================================================================
; scene_mgr.asm — frame heartbeat, NMI core, scene dispatch + transitions
; =============================================================================
; Global-feature runtime (symbols from engine_state_globals.inc):
;  ES_SM_CTL +0 cur scene id +1 next scene id +2 phase +3 spare
;  ES_SM_NMI +0 nmi_ready +1 INIDISP shadow (committed at VBlank)
;  ES_SM_FRAME u16 frame counter (WRAM)
;
; The including ROM provides (in bank 0):
;  sm_enter_tab / sm_tick_tab / sm_exit_tab:
;  .word per-scene routine addrs, indexed by scene id * 2 (manifest order)
;  sm_nmi_hook: VBlank work (DMAs, shadow commits). A8/I16, DB=0. May clobber
;  A/X/Y. Runs ONLY on frames the main loop armed (nmi_ready).
;
; Scene routine contracts (all jsr'd from A16/I16, DB=0, must return so):
;  enter: scene is under FORCED BLANK with NMI masked — upload VRAM/CGRAM,
;  init the scene's declared state (its .inc init contract), set PPU
;  regs. exit: tear down what enter armed (usually nothing — the next
;  enter re-declares everything it owns). tick: one game frame.
;
; Transition phase machine (ES_SM_CTL+2):
;  0 run · 1 fade-out (level -> 0) · 2 blank switch (exit/enter under forced
;  blank, NMI masked) · 3 fade-in (level -> 15) · 4 CUT switch — the SAME
;  phase-2 body, entered with no ramp and left with no ramp, and with the
;  forced blank HELD BY THE BODY rather than armed a frame ahead, so a
;  switch that fits in the VBlank it starts in blanks no displayed line
;
; TWO TRANSITION STYLES, AND THE GAME DECLARES WHICH. A `[[edge]]` in game.toml
; carries `style = "fade" | "cut" | "mosaic"`; the allocator emits
; `ES_E_<SRC>_TO_<DST>_CUT` from it, and the SM_SWITCH macro below picks the
; entry point with a `.if` on that symbol at ASSEMBLY time — so an edge's
; declared style is the path its ROM takes, and there is no runtime dispatch to
; get wrong. `SF_SM_CUT` is emitted only where some edge declares "cut", and
; every line the cut adds sits inside `.if SF_SM_CUT`, so a composition of fade
; edges alone assembles byte-for-byte what it did before the cut existed. That
; opt-in shape is the irq `$FFEE` vector's (vendor/rom/header.inc's `.ifndef
; SF_IRQ_VECTOR`), taken for the same reason: a file that lands in every ROM
; grows a capability without moving one byte of the ROMs that do not ask.
;
; THE CUT PATH SHARES PHASE 2'S BODY rather than duplicating it — the
; dispatcher sends both to `@switch` and only the TAIL asks which phase
; arrived. One copy of the mask/exit/clear/enter/restore sequence means "cut"
; cannot drift from "fade" in anything but the ramp, and the alternative (a
; macro expanded twice) was measured and rejected: it is byte-identical but it
; makes width-check read the macro DEFINITION's closing A8 as a fall-through
; into the next label, and moving the definition to a `.inc` to escape that
; would take the NMITIMEN writes out of `no_literals`'s scene_writes
; validation, which scans `.asm` under the feature dir.
; =============================================================================

; --- SM_SWITCH "SRC", "DST": request the transition the EDGE declares -------
; In/out: A8/I16 — the same contract `sm_request` has, because that is what it
; expands to on a fade edge. Loads the destination scene id and calls the entry
; point the declared style names, both from allocator-emitted symbols, both
; resolved at ASSEMBLY time:
;
;  ES_E_<SRC>_TO_<DST>_DST the manifest-order scene id (what sm_request
;  takes) — so a call site does not keep a second
;  copy of the manifest's ordering beside the edge
;  name, where the two can drift in silence.
;  ES_E_<SRC>_TO_<DST>_CUT PRESENT iff `style = "cut"`, absent otherwise.
;
; PRESENCE, not value, and that is forced rather than stylistic: this macro
; expands inside a scene's `.scope`, where ca65 defers an unqualified global
; symbol to end-of-assembly instead of resolving it — so `.if <symbol>` there
; fails with "Constant expression expected" (measured) while `.defined` answers
; immediately. It is the `.ifndef SF_IRQ_VECTOR` idiom, per edge.
;
; A transition the game.toml does not declare has no symbols and stops the
; build naming the edge; an edge declared "fade" expands to exactly `lda #<id>`
; + `jsr sm_request`, which is what every existing call site already assembles
; to. Scene ids are the game.toml ones UPPERCASED (ca65 identifiers are
; case-sensitive, so a lowercase argument simply does not
; resolve and the `.error` fires).
;
; Defined here, at the top, deliberately: a macro DEFINITION is stored tokens,
; never executed where it is written, but `make width-check` is a single-file
; TEXTUAL model and reads the body's last instruction as a fall-through into
; whatever label follows. Above the first label there is no label to fall into.
.macro SM_SWITCH sm_src, sm_dst
    .if .not .defined(.ident(.sprintf("ES_E_%s_TO_%s_DST", sm_src, sm_dst)))
        .error .sprintf("SM_SWITCH: game.toml declares no [[edge]] %s -> %s", sm_src, sm_dst)
    .elseif .defined(.ident(.sprintf("ES_E_%s_TO_%s_CUT", sm_src, sm_dst)))
        lda #.ident(.sprintf("ES_E_%s_TO_%s_DST", sm_src, sm_dst))
        jsr ::sm_request_cut        ; `::` — expanded inside a scene's .scope
    .else
        lda #.ident(.sprintf("ES_E_%s_TO_%s_DST", sm_src, sm_dst))
        jsr ::sm_request
    .endif
.endmacro

; --- SM_INIDISP_SHADOW: the brightness this feature commits, as an ADDRESS ---
; The one scene_mgr value that a per-scanline gate may read (sm_display's
; `gates = ["INIDISP"]`, docs/105): a forced-blank letterbox's indirect HDMA
; table points its picture band HERE, so every shown line carries the fade's
; live level and only the bands are forced blank. Bank $00 (DP = $0000
; template-wide, init.inc), so an indirect HDMA's DASB of $00 reaches it.
; An equate only — no byte of any ROM moves.
SM_INIDISP_SHADOW = ES_SM_NMI + 1
; ...and, for a gate that writes two bytes a transfer ($21FF, then INIDISP —
; the S-CPU-A erratum workaround, docs/105 §3), a PAIR of bytes BOTH equal to
; the committed value: the workaround asks for equal bytes because the PPU's
; early read of an INIDISP write latches the bus's previous byte (the $21FF
; one) for about a dot. The allocator places ES_SM_GATE_PAIR (2 B of DP,
; bank $00) only when a composition gates INIDISP; sm_nmi_core writes it
; [v, v] in the same breath as the commit to $2100, so the gate's picture
; lines carry exactly what this feature committed and it stays the one
; writer of brightness. Without a gate: neither equate nor write exists.
.ifdef ES_SM_GATE_PAIR
SM_INIDISP_PAIR = ES_SM_GATE_PAIR
.endif

.ifndef SF_SM_CUT
; No edge in this composition declares "cut" — the cut path is not assembled.
; The allocator emits `SF_SM_CUT = 1` into engine_state_globals.inc (included
; before this file in every main.asm) when one does.
SF_SM_CUT = 0
.endif

; --- sm_hdma_shadow_clear: unprogram every channel, shadow AND registers ----
; sm_nmi_core re-arms, every armed frame, the configuration of each channel
; that carries an active claim in some scene, from this block to $4300 (see
; the rule there). Two ways a slot ends up unprogrammed, and both are hostile:
;
;  * At power-on it holds random DRAM garbage (CLAUDE.md rule 5 — RAM is not
;  zero at boot on real hardware). An arbitrary DMAP/BBAD/A1T is HDMA
;  pointed at an arbitrary PPU port from an arbitrary address.
;  * After a scene it holds the PREVIOUS scene's live HDMA configuration. Any
;  later scene that arms a channel number the old scene used inherits that
;  scene's registers for it.
;
; The REGISTERS are cleared too, all eight channels, bytes 0-15: the
; per-frame re-arm no longer copies the whole block (it never touches a
; channel no active claim uses, and never A2A/NLTR), so this is the one place
; a channel nothing claims is put back to zero — at power-on ($FF on the
; emulator, anything on hardware) and after a scene whose GP-DMAs programmed
; it. Writing working state here is safe: HDMAEN is 0 on both call sites
; (boot, and the forced-blank switch after `stz $420C`), and line 0's init
; reloads A2A/NLTR before any channel runs again. The register file then
; agrees with the declarations, which tests/test_decl_impl_channels.py reads.
;
; Either way the only thing standing between the stale slot and the PPU is one
; HDMAEN bit. Clearing the block at boot AND at every transition makes a stray
; arm inert instead of catastrophic. It is defence in depth, not the detector:
; tests/test_decl_impl_channels.py asserts the enablement invariant directly.
;
; Cost: 64 iterations of a straight-line loop (one long shadow store, one
; register store), once per scene change, inside the forced-blank switch with
; NMI masked. MEASURED on the emulator: 7 iterations = 1,020 mc (~146 mc an
; iteration with the 40-mc DRAM refresh share), so ~9,300 mc for the block =
; 2.6% of one NTSC frame (the shadow-only loop was 6,334 mc / 1.80%: 98 mc an
; iteration, + 40 mc where a scanline's refresh lands). Deliberately NOT
; converted to "CPU cycles": the loop runs at 8 mc/fetch from bank $00. The
; frame it lands on is a forced-blank switch frame with no other work, and
; `make measure` confirms the steady-state per-frame pins are untouched. See
; tests/test_scene_mgr_shadow.py::test_measured_cost_of_the_transition_clear.
; WIDTH-RISK: entry AND exit A16/I16, DB=0 (the block lives in $7E and is
; reached long). Clobbers A and X.
SM_DMA_FILE = $4300 + ES_H_SM_REARM_CH * 16  ; the channel register file
; CONTRACT sm_hdma_shadow_clear
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the 128-B channel shadow and $4300-$437F all zero
;   clobbers: A, X, N, Z
;   assumes:  HDMAEN is 0 and no GP-DMA is in flight (forced blank with NMI
;             masked: sm_init, @switch, or a rail's own swap service — rpg,
;             mode7_explore). Every channel's registers are unprogrammed
;             after it; the scene's enter/resume re-stages what it uses
;   tail:     rts
sm_hdma_shadow_clear:
    .a16
    .i16
    .assert ES_SM_HDMA_SIZE = 128, error, "the clear covers all 8 channels"
    lda #0
    ldx #(ES_SM_HDMA_SIZE - 2)
:   sta f:ES_SM_HDMA_LONG, x
    sta a:SM_DMA_FILE, x        ; and the registers themselves (DB=0)
    ; CHANNEL-LINT: ok — zero UNPROGRAMS every channel (no claim's encoding: HDMAEN is 0 here)
    dex
    dex
    bpl :-
    rts

; --- sm_init: boot-time init contract (zero exactly the declared claims) ----
; CONTRACT sm_init
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      exactly the declared claims zeroed — the scene id, the
;             phase, the frame counter and the NMI shadow block (and the
;             INIDISP gate's pair, when the allocator placed one). Nothing
;             wider: a zero-fill past the claim would hide a missing
;             establishment rather than expose it
;   clobbers: A, N, Z
;   assumes:  ONCE, from MAIN's boot block, before the first sm_frame_sync
;   tail:     rts
sm_init:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sm_init"
    stz z:ES_SM_CTL
    stz z:ES_SM_CTL+2
    stz z:ES_SM_NMI
.ifdef ES_SM_GATE_PAIR
    stz z:ES_SM_GATE_PAIR       ; the gate's pair = the shadow just zeroed
.endif
    sep #$20
    .a8
    stz z:ES_SM_NMI+2           ; HDMAEN shadow (claim is 3 B)
    rep #$20
    .a16
    lda #0
    sta f:ES_SM_FRAME_LONG
    jsr sm_hdma_shadow_clear    ; channel-reg shadow (init contract)
    rts

; --- sm_request: ask for a scene switch (fade-out begins next tick) ---------
; CONTRACT sm_request
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   in:       A = the target scene id
;   out:      the request latched; the fade-out begins on the next tick.
;             Asking for the scene already running is a no-op
;   clobbers: A, N, Z, C
;   assumes:  A8 is the caller's, and the id is a byte — an A16 arrival
;             would compare and store two
;   tail:     rts
sm_request:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "sm_request"
    sta z:ES_SM_CTL+1           ; next
    cmp z:ES_SM_CTL             ; already there?
    beq :+
    lda #1
    sta z:ES_SM_CTL+2           ; phase = fade-out
    jsr fade_start_out
:   rts

; --- sm_request_cut: ask for a CUT switch (no ramp, either direction) -------
; In: A8 = target scene id. A8/I16 in and out. ASSEMBLED ONLY where an edge
; declares `style = "cut"`, and reached only through SM_SWITCH — which picks it
; from the allocator's emitted per-edge symbol, so the declaration and the path
; cannot disagree.
;
; The fade path's phase 1 exists to WAIT for the ramp to reach black and only
; then arm the forced blank (@fading_out below). With no ramp there is nothing
; to wait for, so this skips phase 1 entirely.
;
; AND IT ARMS NO BLANK, which is the difference between a cut you SEE and a cut
; you do not. This used to write $80 into the INIDISP shadow so the NMI would
; commit forced blank, and the switch then ran during the whole of the frame
; that blank covered — one all-black DISPLAYED frame per swap, MEASURED on
; meteor_event's two Mode-1 <-> Mode-7 swaps as a 61,184-pixel black frame
; between two pictures that are otherwise pixel-identical. A single black frame
; between two identical pictures is a blink, and the owner reported it as one.
;
; @switch now asserts the blank ITSELF, directly, around the switch body — and
; the body begins inside the VBlank the tick started in (MEASURED: scanline
; 235). So a switch whose body fits in the rest of that VBlank blanks no
; DISPLAYED scanline at all, and one that does not fit degrades to a black band
; at the top of one frame rather than to a torn or corrupted one. THAT IS THE
; CUT'S CONTRACT, and it is the destination scene's `enter` that has to meet
; it: a long VRAM upload belongs at boot or behind a fade edge, not inside a
; cut. meteor_event's two enters cost 19,794 and 25,978 mc against the ~36,000
; a body starting at scanline 235 has left (tests/test_scene_mgr_cut.py pins
; both the picture and the margin).
;
; The one frame between the request and the switch is NOT shaveable, and is now
; load-bearing rather than incidental: `sm_tick` reads the phase once per
; frame, so the switch lands on the next tick — which `sm_frame_sync` has just
; released from its `wai`, i.e. at the top of VBlank.
.if SF_SM_CUT
sm_request_cut:
    .a8
    .i16
    sta z:ES_SM_CTL+1           ; next
    cmp z:ES_SM_CTL             ; already there?
    beq :+
    ; Cancel any ramp still in flight, or fade_tick — which runs AFTER sm_tick
    ; in every main loop — keeps ramping the screen into and across the switch
    ; frame. Not reachable on meteor_event (its trigger is ~120 frames of
    ; walking past the boot fade-in), and reachable in general: a scene tick
    ; runs in phase 0, and phase 0 is where the BOOT scene's own fade-in is
    ; still ramping. The mirror of @cut_done's cancel, on the way in.
    stz z:ES_FADE_CTL+1         ; dir = idle
    lda #4
    sta z:ES_SM_CTL+2           ; phase = CUT switch (on the next tick, which
                                ;   begins at the top of VBlank)
:   rts
.endif

; --- sm_tick: run one frame of the phase machine ----------------------------
; CONTRACT sm_tick
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      one frame of the phase machine run: the scene's own tick, or
;             the transition step that is displacing it
;   clobbers: A, X, N, Z, C, and whatever the scene tick and transition
;             steps it dispatches to clobber
;   assumes:  ONCE per frame from the main loop, outside VBlank. It calls
;             into scene code, so it is not an ISR-safe routine
;   tail:     rts
sm_tick:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sm_tick"
    sep #$20
    .a8
    lda z:ES_SM_CTL+2           ; phase
    bne @transition
    ; ---- phase 0: run the current scene -----------------------------------
    lda z:ES_SM_CTL             ; cur
    rep #$20
    .a16
    and #$00FF
    asl
    tax
    jsr (sm_tick_tab, x)
    rts

@transition:
    .a8
    cmp #1
    beq @fading_out
    cmp #2
    beq @switch
.if SF_SM_CUT
    cmp #4
    beq @switch                 ; phase 4: the SAME body; the tail differs
.endif
    ; ---- phase 3: fading in ----------------------------------------------
    lda z:ES_FADE_CTL+1         ; dir still running?
    bne @tr_done
    stz z:ES_SM_CTL+2           ; phase = 0 (run)
@tr_done:
    .a8                         ; every entry path is A8
    rep #$20
    .a16
    rts
@fading_out:
    .a8                         ; reached only via A8 beq (textual pred is A16!)
    ; ---- phase 1: wait for the ramp to hit black --------------------------
    lda z:ES_FADE_CTL+1         ; dir: 0 once the ramp finished
    bne @tr_done
    lda #$80
    sta z:ES_SM_NMI+1           ; INIDISP shadow = forced blank (NMI commits)
    lda #2
    sta z:ES_SM_CTL+2           ; phase = switch (runs after one more VBlank)
    bra @tr_done

@switch:
    .a8                         ; reached only via A8 beq
    ; ---- phase 2 (and phase 4, the cut): swap scenes under forced blank.
    ;  ONE body, two styles — only the tail differs --------------------
    ; The blank is asserted HERE, on the port, rather than being taken on
    ; trust from the INIDISP shadow. For the FADE (phase 2) that is a no-op
    ; with a purpose: the NMI committed $80 a frame ago, so this writes the
    ; value already in the register and the fade behaves exactly as before.
    ; For the CUT (phase 4) it is the whole change — nothing armed a blank
    ; ahead of this frame, so the body is bracketed instead, and a body that
    ; fits in the VBlank it starts in blanks no displayed scanline.
    lda #$80
    sta a:$2100                 ; INIDISP: forced blank, NOW
    ; Long uploads under NMI corrupt VRAM (VMADD clobber) — mask NMI next.
    stz a:$4200                 ; NMITIMEN: mask NMI + auto-joypad
    stz a:$420C                 ; HDMAEN off NOW (HDMA runs in forced blank)
    stz z:ES_SM_NMI+2           ; and the shadow (scenes re-arm in enter)
    lda a:$4210                 ; RDNMI: ack any pending edge
    rep #$20
    .a16
    lda z:ES_SM_CTL             ; cur (low byte)
    and #$00FF
    asl
    tax
    jsr (sm_exit_tab, x)
    ; The incoming scene must find an UNPROGRAMMED channel register file, not
    ; the outgoing scene's. Placed AFTER exit so it holds regardless of what a
    ; teardown routine touches, and BEFORE enter so the scene's own arm code is
    ; the only thing in the shadow. See sm_hdma_shadow_clear.
    jsr sm_hdma_shadow_clear
    sep #$20
    .a8
    lda z:ES_SM_CTL+1           ; cur = next
    sta z:ES_SM_CTL
    rep #$20
    .a16
    and #$00FF
    asl
    tax
    jsr (sm_enter_tab, x)
    sep #$20
    .a8
    lda #$81
    sta a:$4200                 ; NMI + auto-joypad back on
.if SF_SM_CUT
    ; Which phase asked for this switch? Nothing in the body writes the phase
    ; byte, so it still reads what the requesting routine put there. Still A8
    ; on both sides of this block, so the fade tail below is unaffected.
    lda z:ES_SM_CTL+2
    cmp #4
    beq @cut_done
.endif
    lda #3
    sta z:ES_SM_CTL+2           ; phase = fade-in
    jsr fade_start_in
    rep #$20
    .a16
    rts

.if SF_SM_CUT
@cut_done:
    .a8                         ; reached only via A8 beq
    ; ---- the incoming scene's SHADOWS, committed here ---------------------
    ; THE CUT RUNS AFTER THIS FRAME'S NMI, so the hook that normally carries a
    ; scene's per-frame shadows to the hardware has already been and gone. Any
    ; port the scene writes through a shadow rather than directly — the eight
    ; Mode-7/scroll ports and the OAM table, on the rails that have them —
    ; would otherwise reach the PPU one frame LATE, and the frame in between
    ; renders the new scene through the OLD scene's values.
    ;
    ; That is not hypothetical: MEASURED on meteor_event the moment the black
    ; frame went away, it was 809 pixels of Mode-7 plane on the forward swap
    ; (the plane drawn at the LEVEL's camera instead of its off-field park) and
    ; 8,704 pixels of misplaced ground on the return (BG1HOFS/BG1VOFS still
    ; holding the cutscene's last Mode-7 origin). One frame of wrong picture in
    ; place of one frame of black is not a fix.
    ;
    ; The hook is the game's own commit and it is idempotent, so running it
    ; once more here is the whole repair. HDMA is deliberately NOT re-armed:
    ; `@switch` cleared HDMAEN and the register-file shadow, and the real $4300
    ; file is not refreshed until the next NMI's re-arm — so enabling a channel
    ; here would point it at the OUTGOING scene's registers. One frame with
    ; HDMA off is what the switch has always cost.
    jsr sm_nmi_hook             ; A8/I16, DB=0 — the contract we are already in
    .a8
    ; ---- full brightness NOW, not through fade's ramp ---------------------
    ; The scene `enter` this switch just ran may have armed one: EVERY scene
    ; enter in this tree calls fade_start_in, because that is also how the BOOT
    ; scene lifts init.inc's forced blank when MAIN calls enter outside the
    ; phase machine. So a cut that only wrote the INIDISP shadow would be
    ; overwritten by fade_tick on this very frame. One 16-bit store cancels the
    ; ramp and re-seats the level: ES_FADE_CTL is +0 level, +1 dir, so #15 is
    ; "level = full, dir = idle". Re-seating matters beyond this frame — a
    ; later FADE edge on the same rail would otherwise ramp out from a stale
    ; level and skip most of its own ramp.
    rep #$20
    .a16
    lda #15
    sta z:ES_FADE_CTL           ; level = 15, dir = 0 (idle) — one store
    sep #$20
    .a8
    sta z:ES_SM_NMI+1           ; INIDISP shadow = full brightness (NMI commits)
    ; ...and LIFT the blank on the port, here, closing the bracket @switch
    ; opened. Waiting for the NMI to commit the shadow would leave forced
    ; blank standing until the NEXT VBlank — which is a whole displayed frame
    ; of black, i.e. the flicker this path exists to not have.
    sta a:$2100                 ; INIDISP: full brightness, NOW
    stz z:ES_SM_CTL+2           ; phase = 0 (run): the switch frame is the last
    rep #$20
    .a16
    rts
.endif

; --- the forced-blank BAND: INIDISP's single writer lends a band ------------
; A VRAM copy too big for VBlank (a SuperFX bitmap is 16 KB; VBlank carries
; under 6 KB) can still be atomic if the display stays blanked from the NMI
; into the top of the next frame and the copy ends before the first line the
; scene draws. INIDISP stays scene_mgr's: these two routines are the only
; other writers, and `release` re-commits the SAME shadow the NMI commits,
; so a fade in progress is never disturbed — the band only delays when its
; level reaches the screen. A scene using the band must keep its picture
; below the band's last line (the gsu feature: the canvas starts at line 72).
; Assembled only into a cart with a SuperFX (SF_GSU_CART, emitted by the allocator
; from a gsu_ram claim) or with our own chip (SF_SFFX_DATA), so every other ROM stays
; byte-identical. sffx_view takes its bands from the scanline IRQ, with the picture's
; surroundings black as they are: there the line these run on is never seen. $8F, not
; $80: the brightness then does not have to climb when the picture comes back (SNESdev
; wiki, Errata, INIDISP).
.if .defined(SF_GSU_CART) .or .defined(SF_SFFX_DATA)
;
; CONTRACT sm_blank_force
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      the display forced blank ($80) until sm_blank_release
;   clobbers: A, N, Z
;   assumes:  the NMI hook, or forced blank already (scene enter); a scanline IRQ
;             on a line that shows nothing (sffx_view)
;   tail:     rts
sm_blank_force:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "sm_blank_force"
.ifdef SF_SFFX_DATA
    lda #$8F
.else
    lda #$80
.endif
    sta a:$2100                 ; INIDISP: forced blank
    rts

; CONTRACT sm_blank_release
;   entry:    A8 I16 DB=0
;   exit:     A8 I16
;   out:      INIDISP back to the shadow sm_nmi_core commits (the fade
;             level, or forced blank if the shadow says so)
;   clobbers: A, N, Z
;   assumes:  called after sm_blank_force, from the NMI hook or the same IRQ —
;             the band ends at whatever line this runs on
;   tail:     rts
sm_blank_release:
    .a8
    .i16
    SF_ASSERT_WIDTH 8, 16, "sm_blank_release"
    lda z:ES_SM_NMI+1
    sta a:$2100                 ; INIDISP from the shadow
    rts
.endif

; --- sm_frame_sync: arm the NMI and block until it consumed the frame -------
; CONTRACT sm_frame_sync
;   entry:    A16 I16 DB=0
;   exit:     A16 I16
;   out:      the NMI armed and the frame consumed: it returns after the
;             NMI has committed INIDISP and run sm_nmi_hook exactly once
;   clobbers: A, N, Z
;   assumes:  the NMI vector points at this feature's handler and
;             interrupts are enabled. It BLOCKS on `wai`, so it is the
;             loop's one waiting point and the tick's unit of time
;   tail:     rts
sm_frame_sync:
    .a16
    .i16
    SF_ASSERT_WIDTH 16, 16, "sm_frame_sync"
    sep #$20
    .a8
    lda #1
    sta z:ES_SM_NMI             ; nmi_ready
:   wai
    lda z:ES_SM_NMI
    bne :-                      ; cleared by the NMI when consumed
    rep #$20
    .a16
    rts


; the re-arm span's first channel (the allocator's: always channel 0) and its
; place in the register file and in the shadow
SM_REARM_REGS = $4300 + ES_H_SM_REARM_CH * 16
SM_REARM_OFS  = ES_H_SM_REARM_CH * 16

; --- sm_nmi_core: the NMI handler body (game ROM: NMI: jmp sm_nmi_core) -----
; WIDTH-RISK: interrupt entry — full push, explicit widths, full restore.
sm_nmi_core:
    rep #$30
    .a16
    .i16
    pha
    phx
    phy
    phb
    phd
.ifdef SF_SFFX_DATA
    ; D = 0, which every z: from here on takes for granted. The main thread of a chip
    ; game has a tick that spans NMIs, and TAD's loader runs in it with D = $2100:
    ; then z:ES_SM_NMI+1 is $2137, and a hook's `inc z:` can land on the sound CPU's
    ; ports (it stopped a song's load for good). Other carts pump the sound right
    ; behind the NMI and keep their bytes; the hole is the same there.
    lda #$0000
    tcd
.endif
    sep #$20
    .a8
    lda #$00
    pha
    plb                         ; DB = 0 for I/O
    lda z:ES_SM_NMI             ; armed this frame?
    bne :+                      ; the unrolled re-arm is out of beq's reach
    jmp @unarmed
:
    lda z:ES_SM_NMI+1
    sta a:$2100                 ; commit INIDISP shadow (fade / forced blank)
.ifdef ES_SM_GATE_PAIR
    sta z:ES_SM_GATE_PAIR       ; the INIDISP gate's picture pair, [v, v]:
    sta z:ES_SM_GATE_PAIR+1     ;   the committed value, twice (docs/105 §3)
.endif
    jsr sm_nmi_hook             ; game VBlank work (A8/I16, DB=0)
    .a8
    ; ---- the per-frame HDMA re-arm: the shadow -> $4300 ------------------
    ; ONE rule for every composition (the whole-block MVN is gone). The
    ; allocator emits which channels it covers and how (_rearm_lines):
    ;   ES_SM_REARM_MASK      channels carrying an ACTIVE claim in some scene
    ;                         (HDMA, or a pre-armed GP-DMA). A channel only
    ;                         vblank GP-DMAs use programs its own registers
    ;                         before every fire and is not touched here.
    ;   ES_SM_REARM_DAS_MASK  of those, the ones whose DAS is written too.
    ; Per re-armed channel:
    ;   ALWAYS   DMAP, BBAD, A1T, A1B (bytes 0-4) and DASB (7) — the channel's
    ;            CONFIGURATION. HDMA never changes it. A vblank GP-DMA that
    ;            time-shares the channel does (the allocator only lets one when
    ;            the pool has no other channel), and this is what puts it back
    ;            before line 0's HDMA init reads it.
    ;   DAS      (5-6) on every re-armed channel EXCEPT one that is an
    ;            INDIRECT HDMA channel in some scene. DAS is working state
    ;            only for an indirect channel (its current data address,
    ;            loaded from the table at line 0, advanced line by line); a
    ;            direct HDMA channel never reads it. A PRE-ARMED GP-DMA
    ;            (`prearmed_gpdma`: the seam pairs of sit_cam/shg_cam, fired
    ;            by MDMAEN from a mid-frame IRQ, never in HDMAEN) holds its
    ;            byte count there, which every fire consumes to 0 — this store
    ;            is what re-arms it each frame. The allocator refuses a channel
    ;            that is indirect in one scene and pre-armed in another.
    ;   NEVER    A2A (8-9) and NLTR (10) — pure working state. Line 0's init
    ;            loads them (A2A from A1T, NLTR from the table), so before
    ;            line 0 a write is dead and after it the write replaces a
    ;            running channel's table address or line count (the MVN did,
    ;            and tore admitted compositions whose NMI overran line 0).
    ;            A feature must not seed them in the shadow expecting them to
    ;            reach the channel.
    ;
    ; WHERE IT LANDS. Normally in VBlank, before line 0: the allocator charges
    ; this block (and the rest of this NMI's own time) to the VBlank budget,
    ; `[measured.vblank] sm_*` (tools/sm_nmi_cost.py). If an over-budget
    ; NMI overruns line 0 anyway: a channel no GP-DMA touched holds what its
    ; config already was (an equal write is a no-op), so it runs on untorn;
    ; a time-shared channel ran line 0's init from the GP-DMA's registers and
    ; shows a bad frame. A channel whose HDMAEN bit is GAINED on an
    ; overrunning NMI (a scene's first armed frame) starts mid-frame from
    ; stale A2A/NLTR for that one frame (fullsnes "Starting HDMA midframe");
    ; from the next frame line 0's init owns it.
    ;
    ; Unrolled: A16 word copies, then A8 byte copies; never a store that
    ; touches byte 8. A DAS channel copies bytes 0-7 as four words; an
    ; indirect one copies 0-1, 2-3, 3-4 (byte 3 twice, same value) and
    ; DASB's byte.
    ; >>> sm_rearm_span (tests/test_hdma_rearm.py assembles this block)
.ifndef ES_SM_HDMA_REARM_BYTES
    .error "scene_mgr: the allocator emitted no re-arm span (ES_SM_HDMA_REARM_BYTES)"
.endif
    .assert ES_SM_HDMA_REARM_BYTES >= 0 && ES_SM_HDMA_REARM_BYTES <= ES_SM_HDMA_SIZE && (ES_SM_HDMA_REARM_BYTES .mod 16) = 0, error, "re-arm span outside the HDMA shadow"
    .assert ES_H_SM_REARM_CH = 0, error, "re-arm span must start at channel 0"
.if ES_SM_HDMA_REARM_BYTES > 0
    rep #$20
    .a16
    .assert (ES_SM_REARM_DAS_MASK & ~ES_SM_REARM_MASK) = 0, error, "a DAS re-arm on a channel that is not re-armed"
    .repeat ES_SM_HDMA_REARM_BYTES / 16, SMC
    .if ((ES_SM_REARM_MASK >> SMC) & 1) = 0
        ; (channel SMC: GP-DMA only in every scene — not re-armed)
    .elseif (ES_SM_REARM_DAS_MASK >> SMC) & 1
        .repeat 4, SMW
            lda f:ES_SM_HDMA_LONG + SM_REARM_OFS + SMC * 16 + SMW * 2
            sta a:SM_REARM_REGS + SMC * 16 + SMW * 2
        .endrepeat
    .else
        .repeat 3, SMW
            lda f:ES_SM_HDMA_LONG + SM_REARM_OFS + SMC * 16 + SMW * 2 - SMW / 2
            sta a:SM_REARM_REGS + SMC * 16 + SMW * 2 - SMW / 2
        .endrepeat
    .endif
    .endrepeat
    sep #$20
    .a8
    .repeat ES_SM_HDMA_REARM_BYTES / 16, SMC
    .if ((ES_SM_REARM_MASK >> SMC) & 1) && (((ES_SM_REARM_DAS_MASK >> SMC) & 1) = 0)
        lda f:ES_SM_HDMA_LONG + SM_REARM_OFS + SMC * 16 + 7
        sta a:SM_REARM_REGS + SMC * 16 + 7
    .endif
    .endrepeat
.endif
    ; (a span of 0: no scene has an HDMA channel — nothing to re-arm)
    ; <<< sm_rearm_span
    lda z:ES_SM_NMI+2
    sta a:$420C                 ; HDMAEN from shadow
    stz z:ES_SM_NMI             ; frame consumed
.ifndef ES_SM_PREARM_MASK
    .error "scene_mgr: the allocator emitted no ES_SM_PREARM_MASK"
.endif
.if ES_SM_PREARM_MASK <> 0
    bra @skip
.endif
    ; ---- an UNARMED NMI (a lag frame): the pre-armed GP-DMA channels ------
    ; The main thread did not arm this frame, so neither the hook nor the
    ; re-arm runs. On most rails the picture simply repeats (the PPU
    ; registers and HDMA tables keep last frame's values) -- NOT on the seam
    ; rails (shg_cam / sit_cam): their hook re-writes band 1's origin
    ; (M7X/M7Y/HOFS/VOFS) in VBlank every armed frame, because the seam fire
    ; overwrote them mid-frame, so on a lag frame band 1 is drawn with band
    ; 2's origin for that ONE frame (~113 rows flash; measured, engine re-arm
    ; audit-2 R1) and is right again from the next armed frame. Accepted:
    ; neither rail lags in normal running. A lag-safe fix would be a
    ; band-1 restore hook called from here, or delivering band 1's origin by
    ; a line-0 HDMA pair instead of VBlank register writes.
    ;
    ; What a lag frame MUST still do: a PRE-ARMED channel's IRQ
    ; (shg_cam / sit_cam's seam fire) fires MDMAEN every frame regardless,
    ; and the last fire consumed its DAS to 0 = 65,536 B: unrestored, the
    ; next fire runs two 64 KB GP-DMAs into the seam registers through
    ; active display and stalls the CPU ~3 frames (engine re-arm audit-1 N1,
    ; measured on split_h_irq_grad_demo; pre-existing on origin/main). So
    ; these channels, and only these, get the same four-word copy here
    ; (configuration + DAS, never A2A/NLTR) from the same shadow. The seam
    ; features stage those slots once, at scene enter, and never change
    ; them per frame, so the copy cannot catch a half-written slot. Lag
    ; frames only: the armed path branches over it, so the VBlank budget's
    ; charge (_sm_nmi_mc) is unchanged.
@unarmed:
    .a8
.if ES_SM_PREARM_MASK <> 0
    .assert (ES_SM_PREARM_MASK & ~ES_SM_REARM_DAS_MASK) = 0, error, "a pre-armed channel whose DAS the re-arm does not write"
    rep #$20
    .a16
    .repeat 8, SMC
    .if (ES_SM_PREARM_MASK >> SMC) & 1
        .repeat 4, SMW
            lda f:ES_SM_HDMA_LONG + SM_REARM_OFS + SMC * 16 + SMW * 2
            sta a:SM_REARM_REGS + SMC * 16 + SMW * 2
        .endrepeat
    .endif
    .endrepeat
    sep #$20
    .a8
.endif
@skip:
    .a8
    rep #$20
    .a16
    lda f:ES_SM_FRAME_LONG
    inc a
    sta f:ES_SM_FRAME_LONG
    sep #$20
    .a8
    lda a:$4210                 ; RDNMI: acknowledge
    rep #$30
    .a16
    .i16
    pld
    plb
    ply
    plx
    pla
    rti
