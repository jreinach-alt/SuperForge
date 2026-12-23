"""mockups.py - the three stage-1 stills, inside the real limits, plain and through composite video"""
import numpy as np, math, os, subprocess, sys
from PIL import Image
import compose as C, sprites as S, quantize_joint as J, quantize as Q
OUT="../mockups";os.makedirs(OUT,exist_ok=True)
z=np.load("art.npz");A={k:z[k] for k in z.files};A['tex']=[A['tex0'],A['mip1']];A['pph']=52
sh=S.sheet()
def spr(sp,n,w,h,pal,x,y): 
    a=sh[(n>>4)*8:(n>>4)*8+h,(n&15)*8:(n&15)*8+w];sp.append((pal[a],a>0,x,y))
def keep(sp,f=0): spr(sp,192+4*f,32,32,S.PMAN,44,136);spr(sp,256,32,32,S.PMAN,146,136)
sys.path.insert(0,"../../../../tools")
import gen_nightwheel_assets as G
def lit(A,k):
    B=dict(A)
    def f(p,lamp=True): return np.array([G.dim(c,k,lamp and G.is_lamp(c)) for c in p.astype(int)]).clip(0,255).astype(np.uint8)
    B['pal']=f(A['pal']);B['wpal']=[f(p,False) for p in A['wpal']];B['ppal']=f(A['ppal'],False);B['back']=f(A['back'][None])[0];return B
def raw(rgb):
    f=np.zeros((224,256,3),np.uint8);f[12:212]=rgb;return Image.fromarray(f)
def save(n,rgb): raw(rgb).save(f"{OUT}/{n}_256x224.png");C.show(rgb).save(f"{OUT}/{n}.png")
# 1 the waking: far down the bore, the keeper at his crank
sp=[];keep(sp,1);save("mock1_wakes",C.compose(lit(A,8),120,.52,fog=3,sprites=sp))
# 2 the work: docked, turning, sparks from the mesh, steam
rng=np.random.RandomState(5);sp=[];keep(sp,2)
for i in range(30):
    t=rng.rand()*34;vx=-2.4+4*rng.rand();vy=-.75-2*rng.rand();x=185+vx*t;y=63+vy*t+.055*t*t
    if y<196 and 0<x<250: spr(sp,260+[4,0,1,1,2,3,3][int(t/5)],8,8,S.PSPARK,int(x)-4,int(y)-4)
for x,y,f in ((0,60,1),(8,36,2),(206,104,1),(203,78,2)): spr(sp,128+4*f,32,32,S.PSTEAM,x,y)
save("mock2_works",C.compose(A,70,1.0,sprites=sp[::-1]))
# 3 the scale: stage 2's roof, the moon on the hoist - the live part is the moon
b=C.load("out3/roof",(256,200));mo=C.part("moon",256,15,gain=1.0,gamma=1.1,sat=1.3)
pic=np.zeros((224,256,3));pic[:200]=C.grade(C.usm(b,.4),1.25,.95,1.15)
sol=np.zeros((224,256),bool);sol[:200]=True
# the ring's mouth, less the beam and the gantry, is sky: the moon passes behind what is left
idx,pal,_=J.layer([pic.astype(np.uint8)],[1.],sol,[2,3,4,5,6,7],104,767,dither_span=.05,grain=.07)
out=C.to5(pal[0])[idx[:200]]
w=C.wheel_pic(mo[0],40,1.0)                               # R 80 x 1.0
B=pic[:200].copy();sky=(np.abs(B-np.median(B[60:140,60:160].reshape(-1,3),0)).sum(-1)<40)
import collections
full=np.zeros((200,256),int);full[8:168,16:208]=w
hide=np.zeros((200,256),bool);hide[:17]=True;hide[162:]=True;hide[:,:36]|=~sky[:,:36];hide[:,188:]|=~sky[:,188:]
m=(full>0)&~hide;out[m]=C.to5(mo[1])[full][m]
sp=[];spr(sp,192,32,32,S.PMAN,52,132)
img=np.stack([out]*1)[0]
for im,al,x,y in sp:
    for j in range(32):
        for i in range(32):
            if al[j,i]: img[y+j,x+i]=C.to5(im[j,i])
save("mock3_the_moon",((img<<3)|(img>>2)).astype(np.uint8))
