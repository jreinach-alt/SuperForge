#!/usr/bin/env python3
"""instruments.py - alpenglow's instruments, computed: nothing recorded, nothing
borrowed.   instruments.py OUT_DIR"""
import math,struct,sys,wave
from pathlib import Path
import numpy as np
RATE=16000; OUT=Path(sys.argv[1]); P=64                      # a period at 250 Hz
def save(n,x,peak=.7):
    x=x/np.abs(x).max()*peak; assert len(x)%16==0
    with wave.open(str(OUT/f'{n}.wav'),'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes((x*32767).round().astype('<i2').tobytes())
    print(n,len(x),'samples',len(x)//16*9,'B')
def tone(n,parts):                                          # (harmonic, level, decay in periods or None, phase)
    t=np.arange(n); return sum(a*(np.exp(-t/(d*P)) if d else 1)*np.sin(math.tau*h*t/P+p) for h,a,d,p in parts)
def soft(x,n): x=x.copy(); x[:n]*=np.sin(np.linspace(0,math.pi/2,n)); return x
# felt: a muted piano; its upper partials die into the loop, which is nearly a sine
save('felt',soft(tone(P*36,[(1,1,None,0),(2,.12,None,.4),(2,.42,7,.4),(3,.30,5,1.),(4,.16,3.5,.3),(5,.10,2.5,2.),(7,.05,1.6,.7)]),20))
# haze: a string-like bed, five players a little apart, all closing the loop after 64 periods
N=P*64; t=np.arange(N); rng=np.random.default_rng(7); x=np.zeros(N)
for h,a in ((1,1),(2,.46),(3,.26),(4,.13),(5,.08),(6,.04)):
    for c,g in ((-1,.55),(0,1),(1,.55)): x+=a*g*np.sin(math.tau*(64*h+c*(1+h//3))*t/N+rng.uniform(0,math.tau))
save('haze',x,.62)
# reed: a low wooden whistle; a little breath before the note is round
br=np.convolve(np.random.default_rng(3).normal(size=P*12+8),np.ones(9)/9,'valid')[:P*12]*np.exp(-np.arange(P*12)/(3*P))
save('reed',soft(tone(P*12,[(1,1,None,0),(2,.20,None,.5),(3,.15,None,.2),(4,.04,None,0),(5,.03,None,0)]),P*3)+br*.16)
# round: a bass without an edge
save('round',soft(tone(P*24,[(1,1,None,0),(2,.24,None,.3),(2,.4,6,.3),(3,.22,4,.8),(4,.08,2,.1)]),24))
# glass: a far small bell
save('glass',soft(tone(P*40,[(1,1,None,0),(3,.35,9,.2),(4,.16,5,1.1),(6,.10,3,.4)]),10))
