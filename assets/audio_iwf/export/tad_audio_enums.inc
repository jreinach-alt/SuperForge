;; Song and Sound Effect ca65 enums for iwf.terrificaudio.
;;
;; Automatically generated using `tad-compiler ca65-enums` or `tad-compiler ca65-export`.
;;
;; This file MUST BE recreated if song list or sound effect export order changes.
;;


LAST_SONG_ID = 4
N_SOUND_EFFECTS = 39

;; Song enum.
;; Input argument for `Tad_LoadSong`
.enum Song
  BLANK = 0 ; blank (silent) song
  zone1 = 1
  warden = 2
  title = 3
  victory = 4
.endenum


;; Sound Effects enum.
;; Input argument for `Tad_QueueSoundEffect` and `Tad_QueuePannedSoundEffect`
.enum SFX
  ; high-priority sound effects
  hurt = 0
  die = 1
  warden_die = 2
  warden_phase = 3
  warden_charge = 4
  warden_shot = 5
  warden_pain = 6
  warden_sight = 7
  key_get = 8
  secret = 9
  door_locked = 10
  gun_get = 11
  shot_b = 12
  shot_t = 13
  ; normal-priority sound effects
  stoker_attack = 14
  riveter_shot = 15
  stoker_die = 16
  riveter_die = 17
  stoker_pain = 18
  riveter_pain = 19
  stoker_sight = 20
  riveter_sight = 21
  burst = 22
  health_get = 23
  ammo_get = 24
  switch = 25
  lift = 26
  door_open = 27
  door_shut = 28
  sizzle = 29
  dry = 30
  load_b = 31
  ; low-priority sound effects
  ric = 32
  land = 33
  step_a = 34
  step_b = 35
  menu_move = 36
  menu_ok = 37
  ric_brick = 38
.endenum
