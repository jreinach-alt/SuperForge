"""soft.py - live parts as textures that forgive a coarse pixel: edges fall off into the dark behind
them inside the art, surfaces a little smoother than the render"""
import numpy as np
from PIL import Image, ImageFilter
import compose as C, quantize as Q
DARK=np.array([17,15,17.])
def prep(name,n,g,blur=2.2,wear=0.5,f=1):
    im=Image.open(f"out/{name}.png").convert("RGBA");a=np.asarray(im,float);al=a[...,3:]/255
    pre=a[...,:3]*al
    # smoother wear: colour averaged over a small neighbourhood inside the part
    k=im.size[0]//n
    def box(x,r):
        R=int(3*r)+1;w=np.exp(-(np.arange(-R,R+1)/max(r,.01))**2/2);w/=w.sum()
        for ax in (0,1): x=np.apply_along_axis(lambda q:np.convolve(q,w,"same"),ax,x)
        return x
    A=box(al,k*blur*.9);P=box(pre,k*blur*.9)/np.maximum(A,1e-3)
    detail=a[...,:3]
    rgb=detail*(1-wear)+P*wear
    # keep the strong things (bolts, brass edges, the red) as they are
    d=np.abs(detail-P).max(-1,keepdims=True);keep=np.clip((d-26)/22,0,1);rgb=rgb*(1-keep)+detail*keep
    pre=box(rgb*al,k*.32);A=box(al,k*.32)
    h=im.size[0]//k
    m=lambda x:x.reshape(n,k,n,k,-1).mean((1,3))
    pre,A=m(pre),m(A)
    body=C.grade(pre/np.maximum(A,1e-3),**g)
    lo=A[...,0]
    out=body*A+DARK*(1-A)
    return out.clip(0,255),lo>0.30
def quant(rgb,s,k=15):
    lab=Q.to_lab(rgb.astype(np.uint8));px=lab[s];cen=Q.kmeans(px,np.ones(len(px)),k,iters=60);cen=cen[np.argsort(cen[:,0])]
    pal=Q.snap555(Q.from_lab(cen));return np.vstack([[0,0,0],pal]).astype(np.uint8)
def apply(rgb,s,pal):
    cl=Q.to_lab(pal[1:]);lab=Q.to_lab(rgb.astype(np.uint8));i=np.zeros(s.shape,np.uint8);i[s]=((lab[s][:,None]-cl[None])**2).sum(-1).argmin(1)+1;return i
def part(name,n,g,**k):
    rgb,s=prep(name,n,g,**k);pal=quant(rgb,s);r2,s2=prep(name,n//2,g,**k);return apply(rgb,s,pal),pal,apply(r2,s2,pal)
WG=dict(gain=1.20,gamma=1.24,sat=1.62)
if __name__=="__main__":
    import edge as E
    t,p,_=part("wheel",256,WG);np.savez("soft_wheel.npz",t=t,p=p)
    q=p.astype(float).copy();q[0]=E.pal[0]
    crop=lambda x,b=(90,0,180,64):Image.fromarray(x.clip(0,255).astype(np.uint8)).crop(b).resize((720,585),0)
    s=Image.new("RGB",(720*3,585*2))
    for k,(a,b) in enumerate(((.37,(90,0,180,64)),(1.9,(0,40,90,104)))):
        s.paste(crop(E.render(a,"now"),b),(0,585*k));s.paste(crop(E.render(a,"now",t.astype(int),q),b),(720,585*k));s.paste(crop(E.render(a,(2,2),t.astype(int),q),b),(1440,585*k))
    s.save("soft.png")
