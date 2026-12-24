;; Song and Sound Effect ca65 enums for nightwheel.terrificaudio.
;;
;; Automatically generated using `tad-compiler ca65-enums` or `tad-compiler ca65-export`.
;;
;; This file MUST BE recreated if song list or sound effect export order changes.
;;


LAST_SONG_ID = 1
N_SOUND_EFFECTS = 10

;; Song enum.
;; Input argument for `Tad_LoadSong`
.enum Song
  BLANK = 0 ; blank (silent) song
  nightwheel_song = 1
.endenum


;; Sound Effects enum.
;; Input argument for `Tad_QueueSoundEffect` and `Tad_QueuePannedSoundEffect`
.enum SFX
  ; high-priority sound effects
  dock = 0
  valve = 1
  bicycle = 2
  ; normal-priority sound effects
  clunk = 3
  brake = 4
  steam = 5
  lamp = 6
  ; low-priority sound effects
  link = 7
  iron = 8
  tooth = 9
.endenum
