"""export.py - the converted art as indexed PNGs, the form the repository keeps"""
import numpy as np, sys, os
from PIL import Image
import sprites as S, compose as C, soft
z=np.load("tall.npz")
w,wp,w1=soft.part("wheel",256,soft.WG)
q,qp,_=soft.part("pinion",128,dict(gain=.98,gamma=1.40,sat=1.5))
soft.DARK=np.array([44,70,130.]);m,mp,m1=soft.part("moon",256,dict(gain=1.0,gamma=1.15,sat=1.2),blur=.8,wear=.2)
out=sys.argv[1];os.makedirs(out,exist_ok=True)
def save(n,a,pal):
    im=Image.fromarray(a.astype(np.uint8));im=im.convert("P") if im.mode!="P" else im
    im=Image.frombytes("P",(a.shape[1],a.shape[0]),a.astype(np.uint8).tobytes());im.putpalette(np.asarray(pal,np.uint8).reshape(-1).tolist());im.save(f"{out}/{n}.png",optimize=True)
hall=z['palH'].copy();roof=z['palR'].copy()
# the standing light: small steps, so that no cell's edge shows; the table by line does the rest
for i,l in enumerate([(1.08,1.05,.98),(1.,1.,1.),(.90,.92,.98)]): hall[i*16:i*16+16]=np.clip(wp*np.array(l),0,255)
for i,l in enumerate([(1.0,1.0,1.0)]*3): roof[i*16:i*16+16]=np.clip(mp*np.array(l),0,255)
hall[0::16]=(8,12,16);roof[0::16]=(48,88,176)
save("tower_roof",z['idx'][:200],roof);save("tower_low",z['idx'][200:],hall)
Image.fromarray((z['pri']*1).astype(np.uint8)).save(f"{out}/front.png")
save("wheel_256",w,wp);save("wheel_128",w1,wp);save("pinion_128",q,qp)
save("moon_256",m,mp);save("moon_128",m1,mp)
g=np.array([[10,10,14],[22,22,28],[58,62,70],[104,110,118],[160,166,172],[216,220,224]],np.uint8);save("chain",z['chain'],g)
sp=np.zeros((128,3),np.uint8);sp[0:16]=S.PSPARK;sp[16:32]=S.PSTEAM;sp[32:48]=S.PMAN;sp[64:80]=qp
save("sprites",S.sheet(),sp);save("keeper",np.vstack(S.keeper()),S.PMAN)
