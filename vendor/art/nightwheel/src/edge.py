import numpy as np, math
from PIL import Image
V="../"
im=Image.open(V+"wheel_256.png");tex=np.asarray(im).astype(int);pal=np.array(im.getpalette()[:48]).reshape(16,3).astype(float);pal[0]=(26,20,16)
hi=np.asarray(Image.open("out/wheel.png").convert("RGBA")).astype(float)
def step(a): 
    return math.sin(a),math.cos(a)
def samp(u,v,t=tex): 
    n=t.shape[0];ok=(u>=0)&(v>=0)&(u<n)&(v<n);return np.where(ok,t[v.clip(0,n-1),u.clip(0,n-1)],0)
def render(a,mode,t=tex,p=pal):
    s,c=step(a);X=(np.arange(192)+.5-96)*8/7;Y=(np.arange(160)+.5-96)[:,None]
    ub,vb=128-Y*s,128+Y*c;ou,ov=X*c,X*s
    if mode=="exact": u,v=np.floor(ub+ou),np.floor(vb+ov)
    elif mode=="now": u,v=np.floor(ub)+np.floor(ou+.5),np.floor(vb)+np.floor(ov+.5)
    else:                       # N phases a side of the line's own fraction
        nu,nv=mode;fu=np.floor((ub%1)*nu);fv=np.floor((vb%1)*nv)
        u=np.floor(ub)+np.floor(ou+(fu+.5)/nu);v=np.floor(vb)+np.floor(ov+(fv+.5)/nv)
    return p[samp(u.astype(int),v.astype(int),t)]
def ideal(a,N=6):
    # from the 4x render, box over each screen pixel
    s,c=step(a);acc=0
    for j in range(N):
        for i in range(N):
            X=(np.arange(192)+(i+.5)/N-96)*8/7;Y=(np.arange(160)+(j+.5)/N-96)[:,None]
            u=((128+X*c-Y*s)*4).astype(int).clip(0,1023);v=((128+X*s+Y*c)*4).astype(int).clip(0,1023)
            q=hi[v,u];al=q[...,3:]/255;acc=acc+q[...,:3]*al+pal[0]*(1-al)
    return acc/N/N
if __name__=="__main__":
    A=[.13,.37,.71,1.05,1.9,2.6]
    for m in ("now",(2,1),(1,2),(2,2),(4,4),"exact"):
        e=[np.sqrt(((render(a,m)-ideal(a))**2).mean()) for a in A];print(m,"rms to the ideal %.2f"%np.mean(e))
    crop=lambda x:Image.fromarray(x.clip(0,255).astype(np.uint8)).crop((90,0,180,64)).resize((720,585),0)
    s=Image.new("RGB",(720*3,585*2))
    for k,m in enumerate(["now",(2,1),(2,2),(4,4),"exact"]): s.paste(crop(render(.37,m)),((k%3)*720,(k//3)*585))
    s.paste(crop(ideal(.37)),(1440,585));s.save("edge.png")
