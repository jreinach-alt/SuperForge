; =============================================================================
; sffx_cockpit.asm - the chip's picture in a frame of the game's own
; =============================================================================
; docs/sffx.md, section 4. All of it is sffx_view.asm with SFV_PICTURE defined; this
; file only sees to it that it is. A game:
;
;   SFV_PICTURE = 144               ; or 136, 128: in main.asm, outside every scope
;   sfv_arm with A, Y = the bank and address of the frame (tools/sffx/cockpit.py packs
;     it: tiles, map, 32 colours), in place of the font
;   in play: write map words into ES_SFV_TEXT (two rows of 32, 64 bytes apart), then
;     ES_SFV_TEXTON = 1; not again before it is back to 0. They go up in the next VBlank
;   what the bar says should be what the picture shows: a list is on screen two or three
;     pictures after it was built, and the picture on screen is ES_SFV_SHOWN - 1
;
; A frame that changes colour (a hit, an alarm) needs no upload of its own: words 0-31 of
; the palette a picture is sent with are the frame's.
.ifndef SFV_PICTURE
.error "sffx_cockpit: define SFV_PICTURE = 144, 136 or 128 in main.asm, outside every scope"
.endif
.include "sffx_view.asm"
