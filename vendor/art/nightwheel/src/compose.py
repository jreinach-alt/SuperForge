"""compose.py - renders -> SNES art (tiles, palettes, textures), and a picture model of the
machine's screen (Mode 1, BG1 wheel, BG2 body, OBJ pinion/sparks, colour math on BG1)."""
import numpy as np, math, sys, json
from PIL import Image
import quantize as Q, quantize_joint as J
W,H=256,200; HX,HY,R=112,104,96; ROWS_UP,ROWS_DN=12,8; ASP=7/8
BODY='out2'
Bk=dict(PX=203,PY=54)
def load(name,size,rgba=False):
    im=Image.open(f"{name}.png" if "/" in name else f"out/{name}.png").convert("RGBA" if rgba else "RGB")
    a=np.asarray(im,float)
    if rgba: a[...,:3]*=a[...,3:]/255
    f=(im.size[1]//size[1],im.size[0]//size[0])
    a=a.reshape(size[1],f[0],size[0],f[1],-1).mean((1,3))
    if rgba: a[...,:3]/=np.maximum(a[...,3:],1)/255
    return a
def usm(a,k=0.45):
    b=a.copy();p=np.pad(a,((1,1),(1,1),(0,0)),'edge')
    bl=(p[:-2,1:-1]+p[2:,1:-1]+p[1:-1,:-2]+p[1:-1,2:]+4*p[1:-1,1:-1])/8
    return np.clip(a+k*(a-bl)*2,0,255)
def grade(a,gain=1.0,gamma=1.0,sat=1.0):
    x=np.clip(a/255*gain,0,1)**gamma;g=x.mean(-1,keepdims=True)
    return np.clip(g+(x-g)*sat,0,1)*255
def part(name,n,k=15,**g):
    a=load(name,(n,n),True);rgb=grade(usm(a[...,:3],.5),**g);s=a[...,3]>127
    lab=Q.to_lab(rgb.astype(np.uint8));px=lab[s]
    cen=Q.kmeans(px,np.ones(len(px)),k,iters=40);cen=cen[np.argsort(cen[:,0])]
    pal=Q.snap555(Q.from_lab(cen));cl=Q.to_lab(pal)
    idx=np.zeros((n,n),np.uint8);idx[s]=((px[:,None]-cl[None])**2).sum(-1).argmin(1)+1
    return idx,np.vstack([[0,0,0],pal]).astype(np.uint8)
def mip(name,n,f,pal,**g):
    a=load(name,(n//f,n//f),True);rgb=grade(usm(a[...,:3],.5),**g);s=a[...,3]>127
    lab=Q.to_lab(rgb.astype(np.uint8));cl=Q.to_lab(pal[1:])
    idx=np.zeros((n//f,)*2,np.uint8);idx[s]=((lab[s][:,None]-cl[None])**2).sum(-1).argmin(1)+1
    return idx
WG=dict(gain=1.12,gamma=1.30,sat=1.30)
PG=dict(gain=0.90,gamma=1.45,sat=1.25)
# the lamp's place in the picture: which of the wheel's palettes a screen tile takes
NL=3
def light_levels():
    """per BG1 tile (rows,cols from the hub): 0 lit .. NL-1 shade. A light high on the left."""
    L=np.zeros((ROWS_UP+ROWS_DN,24),int)
    for r in range(L.shape[0]):
        for c in range(24):
            y=(r-ROWS_UP+.5)*8;x=(c-12+.5)*8/ASP
            t=(x*0.80+y*0.60)/R                    # -1 .. 1 along the light
            L[r,c]=0 if t<-0.38 else (1 if t<0.30 else 2)
    return L
LV=[(1.20,1.12,1.00),(0.98,0.97,0.98),(0.76,0.79,0.90)]
def lightpals(pal): return [Q.snap555(np.clip(pal*np.array(l),0,255).astype(np.uint8)) for l in LV]
def body(slots,max_tiles,log=print):
    b=load(BODY+"/body",(W,H));f=load(BODY+"/front",(W,H),True)[...,3]>127
    ys,xs=np.mgrid[0:H,0:W];sw=(((xs+.5-HX)/ASP)**2+(ys+.5-HY)**2<(R+2)**2)&(ys<HY+ROWS_DN*8)
    # the bore steps back so that the wheel stands out before it
    rr=np.sqrt(((xs+.5-HX)/ASP)**2+(ys+.5-HY)**2)/9.32;k=np.where(f,1.0,np.clip((rr-10.75)/0.35,0,1)*0.42+0.58)
    lum=b.mean(-1,keepdims=True);lamp=np.clip((lum-150)/60,0,1);b=b*(k[...,None]*(1-lamp)+lamp)
    pic=np.zeros((224,W,3));pic[:H]=grade(usm(b,.45),1.10,1.0,1.12)
    solid=np.zeros((224,W),bool);solid[:H]=True
    pri=np.zeros((28,32),bool)
    for r in range(25):
        for c in range(32):
            s=(slice(r*8,min(r*8+8,H)),slice(c*8,c*8+8))
            if (f[s]&sw[s]).any(): pri[r,c]=True;solid[r*8:r*8+8,c*8:c*8+8][:f[s].shape[0]]=f[s]
    idx,pal,_=J.layer([pic.astype(np.uint8)],[1.0],solid,slots,104,max_tiles,dither_span=0.05,grain=0.07,log=log)
    return idx,pal[0],pri
def wheel_pic(tex,ang,scale,cen=(128,128),w=192,h=160,up=96,asp=ASP):
    """the reference: nearest texel, straight from the rotation, no shared code with the ROM"""
    a=ang*2*math.pi/1024;ys,xs=np.mgrid[0:h,0:w];x=(xs+.5-w/2)/asp/scale;y=(ys+.5-up)/scale
    u=np.floor(cen[0]+x*math.cos(a)-y*math.sin(a)).astype(int);v=np.floor(cen[1]+x*math.sin(a)+y*math.cos(a)).astype(int)
    ok=(u>=0)&(v>=0)&(u<tex.shape[1])&(v<tex.shape[0])
    return np.where(ok,tex[np.clip(v,0,tex.shape[0]-1),np.clip(u,0,tex.shape[1]-1)],0)
def to5(c): return (np.asarray(c).astype(int)>>3)
def compose(A,ang,scale,fog=0,sprites=(),pin=True,dim=0):
    """one screen: 200 lines, RGB"""
    body5=to5(A['pal'])[A['idx'][:H]];out=body5.copy();pri=np.kron(A['pri'][:25],np.ones((8,8),bool))
    clear=A['idx'][:H]==0;out[clear]=to5(A['back'])
    r=R*scale
    if scale>0:
        m=0 if scale>.5 else 1
        w=wheel_pic(A['tex'][m],ang,scale*(1 if m==0 else 2),cen=(A['tex'][m].shape[0]/2,)*2)
        lv=np.kron(light_levels(),np.ones((8,8),int))
        p=np.stack([to5(x) for x in A['wpal']])
        c=p[lv,w]
        g=grad(fog)[8:168]
        c=np.clip(c-g[:,None],0,31)
        y0,x0=HY-ROWS_UP*8,HX-96
        reg=(slice(y0,y0+160),slice(x0,x0+192))
        see=(w>0)&~(pri[reg]&~clear[reg])
        out[reg][see]=c[see]
    if pin:
        q=wheel_pic(A['ptex'],-ang*4+A.get('pph',0),1.0,cen=(64,64),w=64,h=64,up=32)
        c=to5(A['ppal'])[q];s=q>0;y0,x0=Bk['PY']-32,Bk['PX']-32
        x1=min(W,x0+64);reg=(slice(y0,y0+64),slice(x0,x1));out[reg][s[:,:x1-x0]]=c[:,:x1-x0][s[:,:x1-x0]]
    for (im,al,x,y) in sprites:
        h,w=al.shape
        for j in range(h):
            for i in range(w):
                if al[j,i] and 0<=y+j<H and 0<=x+i<W: out[y+j,x+i]=to5(im[j,i])
    if dim: out=np.clip(out-dim,0,31)
    return ((out<<3)|(out>>2)).astype(np.uint8)
def grad(fog):
    """COLDATA per line: how much is taken from the wheel (r,g,b), the light falling from above"""
    y=np.arange(H);t=np.clip((y-30)/140,0,1)
    s=np.round(t*4+fog).astype(int)
    return np.stack([s,s,np.round(t*3+fog*0.85).astype(int)],-1)
def show(rgb,k=4):
    """the picture as a television shapes it: 224 lines with the bands, pixels 8:7"""
    f=np.zeros((224,W,3),np.uint8);f[12:212]=rgb
    return Image.fromarray(f).resize((W*k,224*k),0).resize((round(W*k*8/7),224*k),Image.BICUBIC)
def assets(log=print):
    A={}
    A['tex0'],p=part("wheel",256,**WG);A['tex']=[A['tex0'],mip("wheel",256,2,p,**WG)]
    A['wpal']=lightpals(p);A['wbase']=p
    A['ptex'],A['ppal']=part("pinion",128,**PG)
    A['idx'],A['pal'],A['pri']=body([3,4,5,6,7],767,log)
    A['back']=np.array([8,12,16])
    return A
if __name__=="__main__":
    A=assets()
    np.savez("art.npz",**{k:v for k,v in A.items() if k!='tex'},mip1=A['tex'][1])
    show(compose(A,20,1.0)).save("t_full.png");show(compose(A,60,.45,fog=6)).save("t_far.png")

    import sprites as S
    sh=S.sheet();sp=[]
    def spr(n,w,h,pal,x,y):
        a=sh[(n>>4)*8:(n>>4)*8+h,(n&15)*8:(n&15)*8+w];sp.append((pal[a],a>0,x,y))
    spr(192,32,32,S.PMAN,44,139);spr(256,32,32,S.PMAN,146,139)
    show(compose(A,20,1.0,sprites=sp)).save("t_full.png");show(compose(A,60,.45,fog=4,sprites=sp)).save("t_far.png")
