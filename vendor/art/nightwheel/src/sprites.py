"""sprites.py - the small things: sparks, steam, the keeper at the crank, the bicycle"""
import numpy as np, math
from PIL import Image
def hexs(*c): return np.array([[int(x[i:i+2],16) for i in (0,2,4)] for x in c],np.uint8)
PSPARK=hexs("000000","fff8e0","ffe890","ffc048","ff9020","e85810","a83010","602010","fffff8","c8e8ff","70b8f0","3068a8","ffd870","884018","402018","ffffff")
PSTEAM=np.vstack([[0,0,0],[np.clip(np.array([52,64,80])+(np.array([232,236,236])-np.array([52,64,80]))*(k/14)**0.9,0,255) for k in range(15)]]).astype(np.uint8)
#        0 clear 1 outline 2 coat dk 3 coat 4 coat lt 5 skin 6 skin sh 7 hair/cap 8 trousers 9 boots a steel b steel lt c lamp d lamp glow e red f brass
PMAN=hexs("000000","080c14","143440","28586a","4c8c98","f0b888","b87850","302420","2c2838","18141c","5c6c80","b0c0d0","fff0b0","ffb040","c83020","d8a040")
def spark(): 
    out=[]
    A=["........","........","...22...","..2112..","..2112..","...22...","........","........"],\
      ["........",".....21.","....211.","...321..","..432...",".54.....","........","........"],\
      ["........","........","........","...34...","...45...","........","........","........"],\
      ["........","........","........","....5...","...6....","........","........","........"],\
      ["...2....","...2....","..312...","2211112.","..312...","...2....","...3....","........"],\
      ["........","........","...6....","...7....","........","........","........","........"],\
      ["........","...3....","...2....","..212...","...2....","...3....","........","........"],\
      ["........","........","........","...7....","........","........","........","........"]
    for a in A: out.append(np.array([[0 if c=='.' else int(c,16) for c in r] for r in a],np.uint8))
    return out
def steam():
    """four ages of a puff: whole, then torn open by the same smooth noise - no checkerboard,
    which composite video turns into a grey mesh"""
    out=[];ys,xs=np.mgrid[0:32,0:32]+.5
    g=np.random.RandomState(8).rand(10,10)
    def nz(f):
        u,v=xs/32*f,ys/32*f;i,j=u.astype(int),v.astype(int);a,b=u-i,v-j;a=a*a*(3-2*a);b=b*b*(3-2*b)
        return (g[j,i]*(1-a)+g[j,i+1]*a)*(1-b)+(g[j+1,i]*(1-a)+g[j+1,i+1]*a)*b
    n=nz(5)*.65+nz(8.9)*.35;n=(n-n.min())/(n.max()-n.min())
    for f in range(4):
        rng=np.random.RandomState(3);R=[7,10,13,14.5][f];d=np.zeros((32,32));sh=np.zeros((32,32))
        for i in range(11):
            a=i*2.4;rr=R*0.62*math.sqrt((i+.5)/11);cx,cy=16+rr*math.cos(a),16+rr*math.sin(a);r=R*(.36+.2*rng.rand())
            q=np.sqrt((xs-cx)**2+(ys-cy)**2)/r;z=np.sqrt(np.clip(1-q*q,0,1))
            lit=np.clip(.42+.58*(-(xs-cx)/r*.5-(ys-cy)/r*.75+z*.35),0,1);m=z>d;sh=np.where(m,lit,sh);d=np.maximum(d,z)
        al=(d>.12)&(n*.75+d*.45>[0,.36,.62,.80][f])
        v=np.clip(sh*[1,.9,.74,.56][f]*13+n*1.6-.8,0,14).astype(int)+1
        out.append(np.where(al,v,0).astype(np.uint8))
    return out
MAN=["......77.....",".....7777....","....777777...","....155561...",".....55561...",".....6555....","....33e331...","...1334331...","...1334332...","...1333332...","...1233332...","....233321...","....233321...","....223221...","....118811...","....188.881..","....188.188..","...188...881.","...188...188.","...199...1991"]
def man():
    out=[]
    for f in range(4):
        im=np.zeros((32,32),np.uint8)
        a=f*math.pi/2+.4;px,py=22.5,19.0;hx,hy=px+4.2*math.cos(a),py+4.2*math.sin(a)
        dy=1 if math.sin(a)>.2 else 0
        im[19:32,22:24]=10;im[19:32,22]=11;im[30:32,19:27]=10;im[31,18:28]=1            # the stand
        for r,row in enumerate(MAN):
            for c,ch in enumerate(row):
                if ch!='.':
                    y=12+r+(dy if r<13 else 0);x=3+c+(1 if r<13 and math.cos(a)>0 else 0)
                    if y<32: im[y,x]=int(ch,16)
        def line(x0,y0,x1,y1,c):
            n=int(max(abs(x1-x0),abs(y1-y0))*2)+1
            for k in range(n+1): im[int(round(y0+(y1-y0)*k/n)),int(round(x0+(x1-x0)*k/n))]=c
        for k in range(24):
            t=k*math.pi/12;im[int(round(py+4.2*math.sin(t))),int(round(px+4.2*math.cos(t)))]=15   # the hand wheel
        line(px,py,hx,hy,14);im[int(py),int(px)]=11
        sx,sy=12,20+dy;line(sx,sy,hx,hy,3);line(sx,sy+1,hx,hy+1,2);im[int(round(hy)),int(round(hx))]=5
        out.append(im)
    return out
def bike():
    im=np.zeros((32,32),np.uint8)
    def ring(cx,cy,r,c):
        for k in range(64):
            t=k*math.pi/32;im[int(round(cy+r*math.sin(t))),int(round(cx+r*math.cos(t)))]=c
    def line(x0,y0,x1,y1,c):
        n=int(max(abs(x1-x0),abs(y1-y0))*2)+1
        for k in range(n+1): im[int(round(y0+(y1-y0)*k/n)),int(round(x0+(x1-x0)*k/n))]=c
    for cx in (7,23):
        ring(cx,25.5,5,10);im[25,cx]=11;line(cx-3,22,cx+3,29,10);line(cx-3,29,cx+3,22,10)
    P=dict(r=(7,25),b=(14,26),s=(12,17),h=(20,17),f=(23,25))
    for a,b in (("r","b"),("b","s"),("s","h"),("h","b"),("r","s"),("h","f")): line(*P[a],*P[b],14)
    line(20,17,19,14,11);line(19,14,22,13,11);line(10,15,14,15,7);line(12,15,12,17,11)
    im[16:19,21:24]=np.array([[15,12,0],[13,12,12],[15,12,0]])
    return im
def sheet():
    """320 OBJ names, 16 across: 128-191 steam, 192-255 the keeper, 256.. sparks (8), 264-.. ; the bicycle at 272+"""
    s=np.zeros((20*8,128),np.uint8)
    for i,a in enumerate(steam()): s[64:96,i*32:i*32+32]=a
    for i,a in enumerate(man()): s[96:128,i*32:i*32+32]=a
    for i,a in enumerate(spark()): s[128:136,32+i*8:40+i*8]=a
    s[128:160,0:32]=bike()
    return s
if __name__=="__main__":
    s=sheet();rgb=np.zeros((*s.shape,3),np.uint8)
    rgb[64:96]=PSTEAM[s[64:96]];rgb[96:128]=PMAN[s[96:128]];rgb[128:,:32]=PMAN[s[128:,:32]];rgb[128:136,32:]=PSPARK[s[128:136,32:]]
    Image.fromarray(rgb[64:]).resize((1024,768),0).save("sprites.png")
