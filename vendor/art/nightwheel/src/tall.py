"""tall.py - the whole tower, roof to deck, as one picture 256 x 664: 83 tile rows.
rows 0-24 the roof, 25-49 the shaft, 50-57 the hall's top, 58-82 the hall."""
import numpy as np, math, sys, os
from PIL import Image
import compose as C, quantize as Q, qtall as T
ROWS=83;HALL=464;SHAFT=(200,464)
def get(name,h,rgba=False): return C.load(f"out4/{name}",(256,h),rgba)
def chain():
    """16 lines of chain, 8 columns (the other 8 are its mirror): colours 1-7 of the words' palette order below"""
    a=np.zeros((16,16),int)
    ys,xs=np.mgrid[0:16,0:16]+.5
    # one link seen from the front (a long ring), one from its edge (a bar), 8 lines each
    fx,fy=(xs-8)/4.6,((ys-4)%16)/5.2
    fy=np.where(((ys-4)%16)>8,((ys-4)%16)-16,(ys-4)%16)/5.6
    ring=np.sqrt(np.abs(fx)**2.6+np.abs(fy)**2.6)
    face=(ring<1)&(ring>0.52)
    a[face]=3;a[face&(np.abs(xs-8)>3.2)]=2;a[face&(np.abs(fy)>.72)]=4
    by=((ys-12)%16);by=np.where(by>8,by-16,by)
    bar=(np.abs(xs-8)<1.6)&(np.abs(by)<5.4);a[bar]=4;a[bar&(np.abs(xs-8)>.9)]=2;a[bar&(np.abs(xs-8)<.6)]=5
    return a
def layer(rgb,solid,slots,master,fixed,**k):
    idx,pal,_=T.layer([rgb.clip(0,255).astype(np.uint8)],[1.],solid,slots,master,10**6,fixed=fixed,dither_span=.05,grain=.07,**k);return idx,pal[0]
def main():
    body=get("body",264);front=get("front",264,True)[...,3]>127
    ys,xs=np.mgrid[0:264,0:256];hy=C.HY+64
    rr=np.sqrt(((xs+.5-C.HX)/C.ASP)**2+(ys+.5-hy)**2)/9.32
    k=np.where(front,1.0,np.clip((rr-10.75)/0.35,0,1)*0.42+0.58);lum=body.mean(-1,keepdims=True);lamp=np.clip((lum-150)/60,0,1)
    body=body*(k[...,None]*(1-lamp)+lamp);body=C.grade(C.usm(body,.45),1.10,1.0,1.12)
    sh=get("shaft",200);ys2,xs2=np.mgrid[0:200,0:256];w=(((xs2+.5-133)/C.ASP)**2+(ys2+.5-100)**2)<14.3**2
    sh=np.where(w[...,None],sh*np.array([.10,.24,.42]),sh);sh=C.grade(C.usm(sh,.4),1.12,1.0,1.10)
    ra=get("roof",200,True);rs=ra[...,3]>127;ro=C.grade(C.usm(ra[...,:3],.4),1.05,1.0,1.15)
    # a slot for the chain, and what is behind it
    def recess(img,cols):
        for c in cols:
            x=np.arange(16);img[:,c*8:c*8+16]=(np.array([14,15,20])[None]*(.55+.45*np.sin((x+.5)/16*math.pi))[:,None])[None]
    # 1 the shaft and the hall's top share two palettes, which every scene keeps
    mid=np.concatenate([sh,body[:64],np.zeros((8,256,3))]);sol=np.ones(mid.shape[:2],bool);sol[264:]=False;recess(mid,[29])
    iM,pM=layer(mid,sol,[3,4],30,None)
    fix={s:[tuple(int(v) for v in c) for c in pM[s*16+1:s*16+16]] for s in (3,4)}
    # 2 the hall: those two and three of its own; tiles before the wheel keep only what stands there
    h=body[64:];f=front[64:];sw=(rr[64:]*9.32<98)&(ys[:200]<C.HY+64);pri=np.zeros((25,32),bool);sol=np.ones((200,256),bool)
    for r in range(25):
        for c in range(32):
            s=(slice(r*8,r*8+8),slice(c*8,c*8+8))
            if (f[s]&sw[s]).any(): pri[r,c]=True;sol[s]=f[s]
    h=h.copy();recess(h[:168],[29])
    iH,pH=layer(h,sol,[3,4,5,6,7],120,fix)
    # 3 the roof
    iR,pR=layer(ro,rs,[3,4,5,6,7],100,fix)
    priR=np.array([[rs[r*8:r*8+8,c*8:c*8+8].any() for c in range(32)] for r in range(25)])
    # the night in the shaft's window needs a blue the brass around it does not: a pixel that took it
    # by way of the dither goes to its palette's nearest other
    def noblue(ix,pal,keep):
        lab=Q.to_lab(pal)
        for i in range(128):
            c=pal[i].astype(int)
            if i&15 and c[2]>c[0]+36 and c[2]>c[1]+22:
                own=[j for j in range(i&112|1,(i&112)+16) if not(int(pal[j][2])>int(pal[j][0])+36 and int(pal[j][2])>int(pal[j][1])+22)]
                to=min(own,key=lambda j:((lab[j]-lab[i])**2)[0]*2+((lab[j]-lab[i])**2).sum());ix[(ix==i)&~keep]=to
    kw=np.zeros(iM.shape,bool);kw[:200]=w;noblue(iM,pM,kw);noblue(iH,pH,np.zeros(iH.shape,bool))
    idx=np.concatenate([iR,iM[:264],iH]);P=np.concatenate([priR,np.zeros((33,32),bool),pri])
    np.savez("tall.npz",idx=idx,pri=P,palR=pR,palH=pH,chain=chain())
    a=np.concatenate([C.to5(pR)[iR],C.to5(pH)[idx[200:]]]);a[:200][iR==0]=(3,7,14)
    Image.fromarray(((a<<3)|(a>>2)).astype(np.uint8)).resize((585,1328),0).save("tall.png")
    print("shared palette use",[(s,int(((iH>>4)==s).sum())) for s in range(3,8)])
if __name__=="__main__": main()
