; SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
; default.gp: the default program of the geometry processor.
; What it does is docs/SPEC_DL.md (list, transform, clip, submit) and docs/SPEC_PIXEL.md
; sections 2 to 4 (sort, setup, edges). Assemble with tools/gpasm.py.

.equ NIL, 256               ; no slot
.equ CUT, 512               ; cutout flag in a slot code
.equ SENT, 128              ; the active list's head entry
.equ NEWV, 68               ; active table slots of the clipper's new vertices

; ---- persistent state (order matters where a loop fills it) ----
.reg pN                     ; projection record, 13 words
.reg pKX
.reg pKY
.reg pCX
.reg pCY
.reg pGX
.reg pGY
.reg pHX
.reg pHY
.reg pCH
.reg pSH
.reg pCV
.reg pSV
.reg V 9                    ; view rotation, translation
.reg VT 3
.reg MV 9                   ; model-view
.reg MT 3
.reg LW 3                   ; light, world
.reg LM 3                   ; light, model
.reg amb
.reg fogE
.reg fogF
.reg MA 32                  ; material attributes
.reg MB 32                  ; material base and flat texel
.reg E 129                  ; active entries: next(10) event(8) tri(10) switch(1) short-left(1)
; ---- constants ----
.reg SPC1                   ; 1<<24
.reg SPC2                   ; 2<<24
.reg M24                    ; $FFFFFF
.reg QMAX                   ; $FFFF00
.reg K256
.reg K511
.reg K30                    ; 1<<30
.reg K7FFF
.reg KM8192
.reg KNIL
; ---- list walk ----
.reg lp
.reg ls
.reg STK 8
.reg op
.reg cw
.reg cv
.reg mp
.reg w
.reg w2
; ---- picture ----
.reg pW
.reg pH
.reg W16
.reg H16
.reg nGX
.reg nGY
.reg lay
.reg fb
.reg nsub
.reg ntri
.reg nvtx
.reg ndrop
.reg trimax
; ---- scratch ----
.reg t0
.reg t1
.reg t2
.reg t3
.reg t4
.reg M 9                    ; matrix being read
.reg P 3
.reg cnt
.reg vp
.reg vi
.reg lit
.reg px
.reg py
.reg pz
.reg vX
.reg vY
.reg vZ
.reg vS
.reg vT
.reg vL
.reg q
.reg sx
.reg sy
.reg oc
.reg n0
.reg n1
.reg tw
.reg mat
.reg i0
.reg i1
.reg i2
.reg p0
.reg p1
.reg p2
.reg x0
.reg y0
.reg x1
.reg y1
.reg x2
.reg y2
.reg det
.reg first
.reg last
.reg gi
.reg gv
.reg cl
.reg nw
.reg PX                     ; PX + i is PA + i - 1
.reg PA 20
.reg src
.reg dst
.reg n
.reg co
.reg cwd
.reg ck
.reg dp
.reg dc
.reg pv
.reg cu
.reg ip
.reg ou
.reg fr
.reg fi
; ---- render ----
.reg line
.reg ti
.reg lk                     ; its link word: material, next
.reg sl
.reg freeh
.reg tail
.reg prev
.reg cur
.reg e
.reg nact
.reg peak
.reg u1
.reg u2
.reg w1
.reg wv
.reg ex
.reg ey
.reg fx
.reg fy
.reg r
.reg sh
.reg d1
.reg d2
.reg pt
.reg PO 3
.reg rx
.reg ry
.reg qT
.reg qM
.reg qB
.reg aT
.reg aM
.reg aB
.reg ma
.reg code
.reg slp
.reg mid

; ======================================================================
; start
; ======================================================================
start:
    LI  ls, 0
    IN  lp, LIST
    LIH SPC1, 1024
    LIH SPC2, 2048
    SUB M24, SPC1, #1
    LI  t0, 255
    SUB QMAX, M24, t0
    LI  K256, 256
    LI  K511, 511
    LIH K30, 65536
    LI  K7FFF, 32767
    LI  KM8192, -8192
    LI  KNIL, NIL
    BGE lp, SPC2, badptr

next:                       ; one command: op, w, cv
    MOV mp, lp
    CALL rd16
    MOV op, w
    CALL rd16
    MOV cw, w
    CALL rd32
    MOV cv, w
    MOV lp, mp
    AND t0, op, #255
    SHR op, op, #8
    ADD t1, t0, #-19
    BGE t1, #0, badcmd
    JMPX table, t0
table:
    JMP c_end
    JMP c_call
    JMP c_jump
    JMP c_cull
    JMP c_frame
    JMP c_draw
    JMP c_proj
    JMP c_view
    JMP c_model
    JMP c_light
    JMP c_fog
    JMP c_material
    JMP c_colormap
    JMP c_palette
    JMP c_verts
    JMP c_tris
    JMP c_sprite
    JMP c_tables
    OUT PLOAD, cv           ; PROGRAM: does not return

badcmd:
    OUT ERR, #1
    HALT
badptr:
    OUT ERR, #2
    HALT

; 16 bits at mp (either space) -> w; mp += 2
rd16:
    BGE mp, SPC1, rd16r
    ROMW w, [mp]+
    RET
rd16r:
    RAMR w, [mp]+
    RAMR w2, [mp]+
    SHL w2, w2, #8
    OR  w, w, w2
    RET
; 32 bits at mp -> w; mp += 4
rd32:
    BGE mp, SPC1, rd32r
    ROMD w, [mp]+
    RET
rd32r:
    CALL rd16r
    MOV t4, w
    CALL rd16r
    SHL w, w, #16
    OR  w, w, t4
    RET
; signed 16
rds16:
    CALL rd16
    EXTS w, w, 0, 16
    RET

; ======================================================================
; flow
; ======================================================================
c_end:
    BNE ls, #0, pop
    HALT
pop:
    SUB ls, ls, #1
    LDX lp, STK, ls
    JMP next
c_call:
    ADD t0, ls, #-8
    BGE t0, #0, badcmd
    STX STK, ls, lp
    ADD ls, ls, #1
c_jump:
    MOV lp, cv
    BGE lp, SPC2, badptr
    BLT lp, #0, badptr
    JMP next

c_cull:
    ROMS px, [cv]+
    ROMS py, [cv]+
    ROMS pz, [cv]+
    ROMS t3, [cv]
    CALL xform
    SHL t3, t3, #14
    ADD t0, vZ, t3
    BLT t0, pN, culled
    MOV t0, vX
    MUL14 t2, vZ, pSH
    MOV t4, pCH
    CALL side
    MOV t0, vY
    MUL14 t2, vZ, pSV
    MOV t4, pCV
    CALL side
    JMP next
side:                       ; |t0| x t4 - t2 > t3: skip
    BGE t0, #0, side1
    SUB t0, ZERO, t0
side1:
    MUL14 t0, t0, t4
    SUB t0, t0, t2
    BGE t3, t0, side2
    SHL t0, cw, #3
    ADD lp, lp, t0
    LI  cw, 0               ; the second side then adds nothing
side2:
    RET
culled:
    SHL t0, cw, #3
    ADD lp, lp, t0
    JMP next

; ======================================================================
; state
; ======================================================================
c_frame:
    AND t0, op, #1
    SHL t0, t0, #15
    LIH fb, 2
    ADD fb, fb, t0
    OUT FBASE, fb
    MOV lay, cv
    SHL t0, cv, #16
    OR  t0, t0, cw
    OUT PIC, t0
    EXT pW, cw, 0, 6
    SHL pW, pW, #3
    EXT pH, cw, 8, 6
    SHL pH, pH, #3
    SHL W16, pW, #4
    SHL H16, pH, #4
    LI  nsub, 0
    LI  ntri, 0
    LI  nvtx, 0
    LI  ndrop, 0
    LI  t0, 512
    SUB trimax, t0, pH
    LI  t0, 384
    MIN trimax, trimax, t0
    MOV t0, pH
fr1:
    MOV t1, K511
    SUB t1, t1, t0
    ADD t1, t1, #1
    OUT LNK, t1, K511
    SUB t0, t0, #1
    BNE t0, #0, fr1
    JMP next

c_proj:
    MOV mp, cv
    LI  cnt, 0
pr1:
    CALL rd32
    STX pN, cnt, w
    ADD cnt, cnt, #1
    BNE cnt, #13, pr1
    SUB nGX, ZERO, pGX
    SUB nGY, ZERO, pGY
    JMP next

rdmat:                      ; matrix at cv -> M, P
    MOV mp, cv
    LI  cnt, 0
rm1:
    CALL rds16
    STX M, cnt, w
    ADD cnt, cnt, #1
    BNE cnt, #9, rm1
    ADD mp, mp, #2
    LI  cnt, 0
rm2:
    CALL rd32
    STX P, cnt, w
    ADD cnt, cnt, #1
    BNE cnt, #3, rm2
    RET

c_view:
    CALL rdmat
    LI  cnt, 0
vw1:                        ; V.R = MV.R = M
    LDX t0, M, cnt
    STX V, cnt, t0
    STX MV, cnt, t0
    ADD cnt, cnt, #1
    BNE cnt, #9, vw1
    LI  cnt, 0
    LI  t3, 0
vw2:                        ; V.t = MV.t = -(R P)
    CALL rowp
    SUB t0, ZERO, t0
    STX VT, cnt, t0
    STX MT, cnt, t0
    LDX t0, LW, cnt         ; model light = world light
    STX LM, cnt, t0
    ADD t3, t3, #3
    ADD cnt, cnt, #1
    BNE cnt, #3, vw2
    JMP next
rowp:                       ; t0 = sum k (V[t3+k] x P[k]) >> 8
    LDX t0, V, t3
    MUL8 t0, t0, P
    LDX t1, V+1, t3
    MUL8 t1, t1, P+1
    ADD t0, t0, t1
    LDX t1, V+2, t3
    MUL8 t1, t1, P+2
    ADD t0, t0, t1
    RET

c_model:
    CALL rdmat
    LI  cnt, 0              ; row
    LI  t3, 0               ; row x 3
md1:
    CALL rowp
    LDX t1, VT, cnt
    ADD t0, t0, t1
    STX MT, cnt, t0
    LDX px, V, t3
    LDX py, V+1, t3
    LDX pz, V+2, t3
    LI  t2, 0               ; column
md2:
    LDX t0, M, t2
    MUL14 t0, t0, px
    LDX t1, M+3, t2
    MUL14 t1, t1, py
    ADD t0, t0, t1
    LDX t1, M+6, t2
    MUL14 t1, t1, pz
    ADD t0, t0, t1
    ADD t1, t3, t2
    STX MV, t1, t0
    ADD t2, t2, #1
    BNE t2, #3, md2
    LDX t0, M, cnt          ; light: column cnt of M . LW
    MUL14 t0, t0, LW
    LDX t1, M+3, cnt
    MUL14 t1, t1, LW+1
    ADD t0, t0, t1
    LDX t1, M+6, cnt
    MUL14 t1, t1, LW+2
    ADD t0, t0, t1
    STX LM, cnt, t0
    ADD t3, t3, #3
    ADD cnt, cnt, #1
    BNE cnt, #3, md1
    JMP next

c_light:
    MOV amb, op
    ROMS LW, [cv]+
    ROMS LW+1, [cv]+
    ROMS LW+2, [cv]+
    JMP next
c_fog:
    MOV mp, cv
    CALL rd32
    MOV fogE, w
    CALL rd32
    MOV fogF, w
    JMP next
c_material:
    AND op, op, #31
    STX MA, op, cw
    STX MB, op, cv
    JMP next
c_colormap:
    LI  t0, 0
    LI  t1, 4096
cm1:
    ROMW w, [cv]+
    OUT CMAP, t0, w
    ADD t0, t0, #1
    SHR w, w, #8
    OUT CMAP, t0, w
    ADD t0, t0, #1
    BNE t0, t1, cm1
    JMP next
c_palette:
    MUL t0, pW, pH
    BNE lay, #1, pa1
    SHR t0, t0, #1
pa1:
    ADD t0, t0, fb
    MOV t1, K256
pa2:
    ROMW w, [cv]+
    RAMW [t0]+, w
    SHR w, w, #8
    RAMW [t0]+, w
    SUB t1, t1, #1
    BNE t1, #0, pa2
    JMP next

; ======================================================================
; vertices
; ======================================================================
xform:                      ; px py pz -> vX vY vZ
    MUL t0, px, MV
    MUL t1, py, MV+1
    MUL t2, pz, MV+2
    ADD t0, t0, t1
    ADD t0, t0, t2
    ADD vX, t0, MT
    MUL t0, px, MV+3
    MUL t1, py, MV+4
    MUL t2, pz, MV+5
    ADD t0, t0, t1
    ADD t0, t0, t2
    ADD vY, t0, MT+1
    MUL t0, px, MV+6
    MUL t1, py, MV+7
    MUL t2, pz, MV+8
    ADD t0, t0, t1
    ADD t0, t0, t2
    ADD vZ, t0, MT+2
    RET

c_verts:
    MOV vp, cv
    MOV cnt, op
    EXT vi, cw, 0, 8
    EXT lit, cw, 8, 1
vt1:
    ROMS px, [vp]+
    ROMS py, [vp]+
    ROMS pz, [vp]+
    ROMS vS, [vp]+
    ROMS vT, [vp]+
    ROMW n0, [vp]+
    ROMW n1, [vp]+
    ADD vp, vp, #2
    CALL xform
    EXT vL, n1, 8, 8
    BEQ lit, #0, vt2
    EXTS t0, n0, 0, 8
    EXTS t1, n0, 8, 8
    EXTS t2, n1, 0, 8
    MUL t0, t0, LM
    MUL t1, t1, LM+1
    MUL t2, t2, LM+2
    ADD t0, t0, t1
    ADD t0, t0, t2
    SAR t0, t0, #14
    MAX t0, t0, #0
    ADD t0, t0, amb
    MIN vL, t0, #255
vt2:
    CALL fogit
    CALL emit
    ADD vi, vi, #1
    SUB cnt, cnt, #1
    BNE cnt, #0, vt1
    JMP next

fogit:                      ; vL by distance vZ
    SUB t0, fogE, vZ
    MUL24 t0, t0, fogF
    MAX t0, t0, #0
    MIN t0, t0, K256
    MUL8 vL, vL, t0
    RET

; project vX vY vZ, write cache entry vi
emit:
    OUT ACT.0, vi, vX
    OUT ACT.1, vi, vY
    OUT ACT.2, vi, vZ
    OUT ACT.3, vi, vS
    OUT ACT.4, vi, vT
    OUT ACT.5, vi, vL
    OUT ACT.9, vi, #-1
    SHL t0, vT, #16
    EXT t1, vS, 0, 16
    OR  t0, t0, t1
    OUT ACT.12, vi, t0
    BLT vZ, pN, em_behind
    DIV24 q, pN, vZ
    MIN q, q, QMAX
    MUL24 t0, vX, q
    MUL24 t0, t0, pKX
    ADD t0, t0, #1          ; K is doubled: round to nearest
    SAR t0, t0, #1
    MUL24 t1, vY, q
    MUL24 t1, t1, pKY
    ADD t1, t1, #1
    SAR t1, t1, #1
    ADD sx, t0, pCX
    ADD sy, t1, pCY
    LI  oc, 0
    BGE sx, #0, em1
    OR  oc, oc, #32
em1:
    BLT sx, W16, em2
    OR  oc, oc, #64
em2:
    BGE sy, #0, em3
    OR  oc, oc, #128
em3:
    BLT sy, H16, em4
    OR  oc, oc, #-256
em4:
    BEQ oc, #0, em_done
    BGE t0, nGX, em5
    OR  oc, oc, #4
em5:
    BGE pGX, t0, em6
    OR  oc, oc, #2
em6:
    BGE t1, nGY, em7
    OR  oc, oc, #16
em7:
    BGE pGY, t1, em_done
    OR  oc, oc, #8
em_done:
    OUT ACT.6, vi, sx
    OUT ACT.7, vi, sy
    OUT ACT.8, vi, oc
    SHL t0, sy, #16
    EXT t1, sx, 0, 16
    OR  t0, t0, t1
    OUT ACT.10, vi, t0
    SHL t0, vL, #24
    OR  t0, t0, q
    OUT ACT.11, vi, t0
    RET
em_behind:
    LI  oc, 1
    LI  q, 0
    LI  sx, 0
    LI  sy, 0
    JMP em_done

; ======================================================================
; triangles
; ======================================================================
c_tris:
    MOV cnt, cw
ts1:
    ROMD tw, [cv]+
    EXT i0, tw, 0, 9
    EXT i1, tw, 9, 9
    EXT i2, tw, 18, 9
    SHR mat, tw, #27
    CALL submit
    SUB cnt, cnt, #1
    BNE cnt, #0, ts1
    JMP next

submit:                     ; slots i0 i1 i2, material mat
    ADD nsub, nsub, #1
    IN  t0, ACT.8, i0
    IN  t1, ACT.8, i1
    IN  t2, ACT.8, i2
    AND t3, t0, t1
    AND t3, t3, t2
    BNE t3, #0, kr_ret
    OR  t0, t0, t1
    OR  t0, t0, t2
    AND cl, t0, #31
    BNE cl, #0, clip

kern:                       ; the outcodes are done with
    IN  x0, ACT.6, i0
    IN  y0, ACT.7, i0
    IN  x1, ACT.6, i1
    IN  y1, ACT.7, i1
    IN  x2, ACT.6, i2
    IN  y2, ACT.7, i2
    SUB t0, x1, x0
    SUB t1, y2, y0
    MUL det, t0, t1
    SUB t0, x2, x0
    SUB t1, y1, y0
    MUL t0, t0, t1
    SUB det, det, t0
    BEQ det, #0, kr_ret
    BGE det, #0, kr1
    LDX t0, MA, mat
    EXT t0, t0, 12, 1
    BEQ t0, #0, kr_ret
kr1:
    IN  p0, ACT.10, i0
    IN  p1, ACT.10, i1
    IN  p2, ACT.10, i2
    BGE p1, p0, kr2
    CALL swap01
kr2:
    BGE p2, p1, kr3
    MOV t0, p1
    MOV p1, p2
    MOV p2, t0
    MOV t0, i1
    MOV i1, i2
    MOV i2, t0
    BGE p1, p0, kr3
    CALL swap01
kr3:
    SAR first, p0, #16
    ADD first, first, #7
    SAR first, first, #4
    MAX first, first, #0
    SAR last, p2, #16
    ADD last, last, #7
    SAR last, last, #4
    MIN last, last, pH
    BGE first, last, kr_ret
    BGE ntri, trimax, kr_full3
    MOV gi, i0
    CALL stv
    BLT gv, #0, kr_full4
    MOV tw, gv
    MOV gi, i1
    CALL stv
    BLT gv, #0, kr_full4
    SHL gv, gv, #10
    OR  tw, tw, gv
    MOV gi, i2
    CALL stv
    BLT gv, #0, kr_full4
    SHL gv, gv, #20
    OR  tw, tw, gv
    OUT TRI, ntri, tw
    SUB t0, K511, first
    IN  t1, LNK, t0
    SHL t2, mat, #9         ; the material rides in the link word
    OR  t1, t1, t2
    OUT LNK, ntri, t1
    OUT LNK, t0, ntri
    ADD ntri, ntri, #1
kr_ret:
    RET
kr_full3:
    OUT ERR, #3
    ADD ndrop, ndrop, #1
    RET
kr_full4:
    OUT ERR, #4
    ADD ndrop, ndrop, #1
    RET
swap01:
    MOV t0, p0
    MOV p0, p1
    MOV p1, t0
    MOV t0, i0
    MOV i0, i1
    MOV i1, t0
    RET
stv:                        ; cache entry gi -> its store vertex gv, made if new; -1 = full
    IN  gv, ACT.9, gi
    BGE gv, #0, stv1
    LI  t0, 768
    BGE nvtx, t0, stv1
    MOV gv, nvtx
    IN  t0, ACT.10, gi
    OUT VTX.0, gv, t0
    IN  t0, ACT.11, gi
    OUT VTX.1, gv, t0
    IN  t0, ACT.12, gi
    OUT VTX.2, gv, t0
    OUT ACT.9, gi, gv
    ADD nvtx, nvtx, #1
stv1:
    RET

; ---- clip --------------------------------------------------------------
; The polygon is a list of slots, PA[src ..]; new vertices go to slots 68 and up.
clip:
    MOV PA, i0
    MOV PA+1, i1
    MOV PA+2, i2
    LI  src, 0
    LI  dst, 10
    LI  n, 3
    LI  nw, NEWV
    LI  cwd, 0
    LI  co, 0
    SUB ck, ZERO, pN
    EXT t0, cl, 0, 1
    BEQ t0, #0, cl1
    CALL plane
    LI  cl, 31              ; the new vertices may lie outside any guard plane
cl1:
    LI  ck, 0
    SUB co, ZERO, pHX
    EXT t0, cl, 1, 1
    BEQ t0, #0, cl2
    CALL plane
cl2:
    MOV co, pHX
    EXT t0, cl, 2, 1
    BEQ t0, #0, cl3
    CALL plane
cl3:
    LI  cwd, 1
    SUB co, ZERO, pHY
    EXT t0, cl, 3, 1
    BEQ t0, #0, cl4
    CALL plane
cl4:
    MOV co, pHY
    EXT t0, cl, 4, 1
    BEQ t0, #0, cl5
    CALL plane
cl5:
    BLT n, #3, kr_ret
    LI  fi, 0
cl6:                        ; project the new vertices
    ADD t0, src, fi
    LDX vi, PA, t0
    BLT vi, #NEWV, cl7
    IN  vX, ACT.0, vi
    IN  vY, ACT.1, vi
    IN  vZ, ACT.2, vi
    MAX vZ, vZ, pN
    IN  vS, ACT.3, vi
    IN  vT, ACT.4, vi
    IN  vL, ACT.5, vi
    CALL emit
cl7:
    ADD fi, fi, #1
    BNE fi, n, cl6
    LI  fi, 2
cl8:                        ; fan
    LDX i0, PA, src
    ADD t0, src, fi
    LDX i1, PX, t0
    LDX i2, PA, t0
    CALL kern
    ADD fi, fi, #1
    BNE fi, n, cl8
    RET
dist:                       ; signed distance of slot gi -> t0
    SHL t1, gi, #4
    ADD t1, t1, cwd
    IN  t0, ACTX, t1
    MUL14 t0, t0, co
    IN  t1, ACT.2, gi
    ADD t0, t0, t1
    ADD t0, t0, ck
    RET
plane:                      ; clip PA[src .. src+n-1] by plane co cwd ck -> dst, swap
    BEQ n, #0, pl_ret
    ADD t4, src, n
    LDX pv, PX, t4
    MOV gi, pv
    CALL dist
    MOV dp, t0
    MOV ip, src
    MOV ou, dst
pl1:
    LDX cu, PA, ip
    MOV gi, cu
    CALL dist
    MOV dc, t0
    XOR t0, dp, dc
    BGE t0, #0, pl4
    BLT dp, #0, pl2
    SUB t0, dp, dc          ; inside pv, outside cu
    DIV24 fr, dp, t0
    SHL t2, pv, #4
    SHL t3, cu, #4
    JMP pl3
pl2:
    SUB t0, dc, dp
    DIV24 fr, dc, t0
    SHL t2, cu, #4
    SHL t3, pv, #4
pl3:                        ; the crossing: six words, inside + fr (outside - inside)
    STX PA, ou, nw
    ADD ou, ou, #1
    SHL w, nw, #4
    ADD nw, nw, #1
    ADD w2, t2, #6
le1:
    IN  t0, ACTX, t2
    IN  t1, ACTX, t3
    SUB t1, t1, t0
    MUL24 t1, t1, fr
    ADD t0, t0, t1
    OUT ACTX, w, t0
    ADD t2, t2, #1
    ADD t3, t3, #1
    ADD w, w, #1
    BNE t2, w2, le1
pl4:
    BLT dc, #0, pl5
    STX PA, ou, cu
    ADD ou, ou, #1
pl5:
    MOV pv, cu
    MOV dp, dc
    ADD ip, ip, #1
    BNE ip, t4, pl1
    SUB n, ou, dst
    MOV t0, src
    MOV src, dst
    MOV dst, t0
pl_ret:
    RET

; ---- sprite ------------------------------------------------------------
c_sprite:
    ROMS px, [cv]+
    ROMS py, [cv]+
    ROMS pz, [cv]+
    CALL xform
    ROMS x0, [cv]+          ; half width, height
    ROMS y0, [cv]+
    SHL x0, x0, #14
    SHL y0, y0, #14
    ROMS x1, [cv]+          ; texture size
    ROMS y1, [cv]+
    SUB x1, x1, #1
    SUB y1, y1, #1
    ROMW vL, [cv]
    AND vL, vL, #255
    CALL fogit
    LI  vi, 64              ; upper left
    SUB vX, vX, x0
    SUB vY, vY, y0
    LI  vS, 0
    LI  vT, 0
    CALL emit
    LI  vi, 65              ; upper right
    ADD vX, vX, x0
    ADD vX, vX, x0
    MOV vS, x1
    CALL emit
    LI  vi, 66              ; lower right
    ADD vY, vY, y0
    MOV vT, y1
    CALL emit
    LI  vi, 67              ; lower left
    SUB vX, vX, x0
    SUB vX, vX, x0
    LI  vS, 0
    CALL emit
    MOV mat, op
    LI  i0, 64
    LI  i1, 65
    LI  i2, 66
    CALL submit
    LI  i0, 64
    LI  i1, 66
    LI  i2, 67
    CALL submit
    JMP next

; ======================================================================
; render
; ======================================================================
c_draw:
    LI  t0, 128             ; all slots free, the list empty
    MOV freeh, KNIL
dr1:
    SUB t0, t0, #1
    STX E, t0, freeh
    MOV freeh, t0
    BNE t0, #0, dr1
    MOV E+SENT, KNIL
    LI  tail, SENT
    LI  nact, 0
    LI  peak, 0
    LI  line, 0
ln1:
    OUT LBEG, line
    SUB t0, K511, line
    IN  ti, LNK, t0
    BEQ ti, K511, ln3
ln2:
    IN  lk, LNK, ti
    CALL activate
    EXT ti, lk, 0, 9
    BNE ti, K511, ln2
    MAX peak, peak, nact
ln3:
    LI  prev, SENT
    EXT cur, E+SENT, 0, 10
    BEQ cur, KNIL, ln_done
step:
    LDX e, E, cur
    EXT t0, e, 10, 8
    BEQ t0, line, event
dospan:
    SPAN cur
    MOV prev, cur
    EXT cur, e, 0, 10
    BNE cur, KNIL, step
ln_done:
    OUT LEND, #0
    ADD line, line, #1
    BNE line, pH, ln1
    IN  t0, SYNC
    OUT NSUB, nsub
    OUT NKEPT, ntri
    OUT NDROP, ndrop
    OUT NPEAK, peak
    OUT DONE, #1
    JMP next

event:
    EXT t0, e, 28, 1
    BNE t0, #0, switch
    EXT t1, e, 0, 10        ; ended on the line before: unlink, free
    LDX t0, E, prev
    SUB t0, t0, cur
    ADD t0, t0, t1
    STX E, prev, t0
    AND t0, cur, #127
    STX E, t0, freeh
    MOV freeh, t0
    SUB nact, nact, #1
    BNE cur, tail, ev1
    MOV tail, prev
ev1:
    MOV cur, t1
    BNE cur, KNIL, step
    JMP ln_done
switch:                     ; the short side changes to the middle-bottom edge
    EXT ti, e, 18, 10
    IN  tw, TRI, ti
    IN  t0, VTX.0, tw/1
    EXTS ex, t0, 0, 16
    SAR ey, t0, #16
    IN  t0, VTX.0, tw/2
    EXTS fx, t0, 0, 16
    SAR fy, t0, #16
    CALL edge
    AND t1, cur, #127       ; word 14, or 12 when the short side is left
    SHL t1, t1, #4
    ADD t1, t1, #14
    EXT t2, e, 29, 1
    SUB t1, t1, t2
    SUB t1, t1, t2
    OUT ACTX, t1, t0
    ADD t1, t1, #1
    OUT ACTX, t1, slp
    ADD t0, fy, #7
    SAR t0, t0, #4
    MIN t0, t0, pH
    SHL t0, t0, #10
    EXT e, e, 0, 10
    OR  e, e, t0
    STX E, cur, e
    JMP dospan

edge:                       ; (ex,ey)-(fx,fy) -> t0 = biased x on this line, slp
    SUB t0, fx, ex
    SUB t1, fy, ey
    DIV16 slp, t0, t1
    SHL t1, line, #4
    ADD t1, t1, #8
    SUB t1, t1, ey
    MUL4 t1, slp, t1
    SHL t0, ex, #12
    ADD t0, t0, t1
    ADD t0, t0, K7FFF
    RET

act_full:
    OUT ERR, #5
    ADD ndrop, ndrop, #1
    RET
activate:                   ; triangle ti -> a slot at the end of the list
    BEQ freeh, KNIL, act_full
    MOV sl, freeh
    LDX freeh, E, sl
    ADD nact, nact, #1
    IN  tw, TRI, ti
    IN  t0, VTX.0, tw
    EXTS x0, t0, 0, 16
    SAR y0, t0, #16
    IN  t0, VTX.0, tw/1
    EXTS x1, t0, 0, 16
    SAR y1, t0, #16
    IN  t0, VTX.0, tw/2
    EXTS x2, t0, 0, 16
    SAR y2, t0, #16
    SUB u1, y2, y0          ; dy2 dy1 dx2 dx1, in the order they are used
    SUB u2, y1, y0
    SUB w1, x2, x0
    SUB wv, x1, x0
    MUL det, wv, u1
    MUL t0, w1, u2
    SUB det, det, t0
    MOV t0, det
    BGE det, #0, ac1
    SUB t0, ZERO, det
ac1:
    CLZ t1, t0
    SUB t1, t1, #1
    SHL t0, t0, t1
    DIV30 r, K30, t0
    BGE det, #0, ac2
    SUB r, ZERO, r
ac2:
    MUL16 u1, u1, r
    MUL16 u2, u2, r
    SUB u2, ZERO, u2
    MUL16 w1, w1, r
    SUB w1, ZERO, w1
    MUL16 wv, wv, r
    SAR t0, u1, #31
    XOR t0, t0, u1
    SAR t2, u2, #31
    XOR t2, t2, u2
    OR  t0, t0, t2
    SAR t2, w1, #31
    XOR t2, t2, w1
    OR  t0, t0, t2
    SAR t2, wv, #31
    XOR t2, t2, wv
    OR  t0, t0, t2
    CLZ t0, t0
    SUB t0, t0, #9          ; k
    ADD sh, t0, #16
    SUB sh, sh, t1          ; e
    SUB t0, ZERO, t0
    ASH u1, u1, t0
    ASH u2, u2, t0
    ASH w1, w1, t0
    ASH wv, wv, t0
    BGE sh, #-6, ac3
    LI  u1, 0
    LI  u2, 0
    LI  w1, 0
    LI  wv, 0
ac3:
    LI  t0, 8
    SUB rx, t0, x0
    SUB ry, t0, y0
    ; depth
    IN  aT, VTX.1, tw
    IN  aM, VTX.1, tw/1
    IN  aB, VTX.1, tw/2
    AND qT, aT, M24
    AND qM, aM, M24
    AND qB, aB, M24
    SHL pt, qT, #7
    SHL t0, qM, #7
    SUB d1, t0, pt
    SHL t0, qB, #7
    SUB d2, t0, pt
    CALL pleq
    OUT ACT.9, sl, PO+1
    OUT ACT.11, sl, PO+2
    MUL t0, line, PO+2
    ADD t0, t0, PO
    OUT ACT.10, sl, t0
    ; light
    SHR pt, aT, #24
    SHR d1, aM, #24
    SHR d2, aB, #24
    SUB d1, d1, pt
    SUB d2, d2, pt
    SHL pt, pt, #8
    SHL d1, d1, #8
    SHL d2, d2, #8
    CALL pleq
    SHL t0, PO+2, #16
    EXT t1, PO+1, 0, 16
    OR  t0, t0, t1
    OUT ACT.6, sl, t0
    ; material
    SHR t0, lk, #9
    LDX ma, MA, t0
    LDX t1, MB, t0
    OUT ACT.7, sl, t1
    SHL t0, PO, #14
    EXT t1, ma, 0, 12
    OR  t0, t0, t1
    OUT ACT.8, sl, t0
    MOV code, sl
    EXT t0, ma, 10, 2
    BEQ t0, #1, ac_edges
    BEQ t0, #0, ac4
    ADD code, code, K256    ; cutout: bit 9
    ADD code, code, K256
ac4:                        ; texture
    IN  aT, VTX.2, tw
    IN  aM, VTX.2, tw/1
    IN  aB, VTX.2, tw/2
    EXTS pt, aT, 0, 16
    EXTS d1, aM, 0, 16
    EXTS d2, aB, 0, 16
    EXT t3, ma, 8, 1
    CALL texpl
    OUT ACT.0, sl, PO
    OUT ACT.1, sl, PO+1
    OUT ACT.2, sl, PO+2
    SAR pt, aT, #16
    SAR d1, aM, #16
    SAR d2, aB, #16
    EXT t3, ma, 9, 1
    CALL texpl
    OUT ACT.3, sl, PO
    OUT ACT.4, sl, PO+1
    OUT ACT.5, sl, PO+2
ac_edges:
    ADD t0, y2, #7
    SAR t0, t0, #4
    MIN last, t0, pH
    ADD t0, y1, #7
    SAR mid, t0, #4
    MOV ex, x0
    MOV ey, y0
    MOV fx, x2
    MOV fy, y2
    CALL edge
    SHL cu, sl, #4
    ADD cu, cu, #12         ; the long side's word: left when det > 0
    LI  t2, 2
    BGE det, #0, ac5
    ADD cu, cu, #2
    LI  t2, -2
ac5:
    OUT ACTX, cu, t0
    ADD t1, cu, #1
    OUT ACTX, t1, slp
    ADD cu, cu, t2          ; the short side's
    SHL e, ti, #18
    MOV t3, last
    BGE line, mid, ac7      ; the short side starts below the middle vertex
    MOV fx, x1
    MOV fy, y1
    BGE mid, last, ac6
    MOV t3, mid             ; and will switch
    LIH t0, 16384           ; bit 28
    OR  e, e, t0
    BGE det, #0, ac6
    LIH t0, 32768           ; bit 29: the short side is left
    OR  e, e, t0
ac6:
    JMP ac8
ac7:
    MOV ex, x1
    MOV ey, y1
ac8:
    CALL edge
    OUT ACTX, cu, t0
    ADD t1, cu, #1
    OUT ACTX, t1, slp
    SHL t3, t3, #10
    OR  e, e, t3
    OR  e, e, KNIL
    STX E, code, e
    LDX t0, E, tail         ; append
    ADD t0, t0, code
    SUB t0, t0, KNIL
    STX E, tail, t0
    MOV tail, code
    RET

texpl:                      ; one texture axis: pt d1 d2 = s of T M B; t3 = clamp
    BNE t3, #0, tp1
    MIN t0, pt, d1
    MIN t0, t0, d2
    AND t0, t0, KM8192
    SUB pt, pt, t0
    SUB d1, d1, t0
    SUB d2, d2, t0
tp1:
    MUL8 pt, pt, qT
    MUL8 d1, d1, qM
    MUL8 d2, d2, qB
    SUB d1, d1, pt
    SUB d2, d2, pt
pleq:                       ; pt, differences d1 d2 -> PO: value at (0,0), dx, dy
    MUL24 t0, d1, u1
    MUL24 t1, d2, u2
    ADD t0, t0, t1
    ASH PO+1, t0, sh
    MUL24 t0, d1, w1
    MUL24 t1, d2, wv
    ADD t0, t0, t1
    ASH PO+2, t0, sh
    MUL4 t0, rx, PO+1
    MUL4 t1, ry, PO+2
    ADD t0, t0, t1
    ADD PO, pt, t0
    RET

; ======================================================================
; Mode 7 tables
; ======================================================================
c_tables:
    MOV mp, cv
    LI  cnt, 0
tb1:                        ; D A0 A1 B0 B1 M C S -> x0 ...
    CALL rd32
    STX x0, cnt, w
    ADD cnt, cnt, #1
    BNE cnt, #8, tb1
    SHR n, x0, #24          ; lines
    MOV sx, x0              ; A/B table
    LI  sy, 1024            ; C/D table, + 1024
    ADD sy, x0, sy
    SUB fi, ZERO, det+1     ; -S
    LIH q, 512              ; $7FFFFF
    SUB q, q, #1
    LI  gi, 0               ; lines left in the block
tb2:
    BNE gi, #0, tb3
    MIN gi, n, #127
    ADD t0, gi, #128
    RAMW [sx]+, t0
    RAMW [sy]+, t0
tb3:
    MOV t0, q
    BGE ZERO, y0, tb4
    SHL t1, K256, #8
    DIV16 t0, t1, y0
    MIN t0, t0, q
tb4:
    MUL16 t1, t0, y1        ; d
    DIV t1, t1, y2          ; h
    MUL24 w, t0, det        ; A
    CALL out16x
    MUL24 w, t1, fi         ; B
    CALL out16x
    MUL24 w, t0, det+1      ; C
    CALL out16y
    MUL24 w, t1, det        ; D
    CALL out16y
    ADD y0, y0, x1
    ADD y1, y1, x2
    ADD y2, y2, #1
    SUB gi, gi, #1
    SUB n, n, #1
    BNE n, #0, tb2
    RAMW [sx], ZERO
    RAMW [sy], ZERO
    OUT DONE, #2
    JMP next
out16x:
    RAMW [sx]+, w
    SHR w, w, #8
    RAMW [sx]+, w
    RET
out16y:
    RAMW [sy]+, w
    SHR w, w, #8
    RAMW [sy]+, w
    RET
