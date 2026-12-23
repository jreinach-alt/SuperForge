"""sprites.py - the small things: sparks, steam, the keeper at the crank, the bicycle"""
import numpy as np, math
from PIL import Image
def hexs(*c): return np.array([[int(x[i:i+2],16) for i in (0,2,4)] for x in c],np.uint8)
PSPARK=hexs("000000","fff8e0","ffe890","ffc048","ff9020","e85810","a83010","602010","fffff8","c8e8ff","70b8f0","3068a8","ffd870","884018","402018","ffffff")
PSTEAM=np.vstack([[0,0,0],[np.clip(np.array([52,64,80])+(np.array([232,236,236])-np.array([52,64,80]))*(k/14)**0.9,0,255) for k in range(15)]]).astype(np.uint8)
#        0 clear 1 outline 2 coat dk 3 coat 4 coat lt 5 skin 6 skin sh 7 hair/cap 8 trousers 9 boots a steel b steel lt c lamp d lamp glow e red f brass
PMAN=hexs("000000","080c14","143440","28586a","4c8c98","f0b888","b87850","6c4a34","2c2838","18141c","5c6c80","b0c0d0","fff0b0","ffb040","c83020","d8a040")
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

# ---- the keeper's other pictures: 32x32 each, one under the other (keeper.png)
def _put(im,rows,x,y):
    for r,row in enumerate(rows):
        for c,ch in enumerate(row):
            if ch!='.' and 0<=y+r<32 and 0<=x+c<32: im[y+r,x+c]=int(ch,16)
def _line(im,x0,y0,x1,y1,c):
    n=int(max(abs(x1-x0),abs(y1-y0))*2)+1
    for k in range(n+1):
        a,b=int(round(y0+(y1-y0)*k/n)),int(round(x0+(x1-x0)*k/n))
        if 0<=a<32 and 0<=b<32: im[a,b]=c
HEAD=["...77.....","..7777....",".777777...",".155561...","..55561...","..6555...."]
UP=["....77....","...7777...",".777777...",".555571...",".555561...","..6555...."]
TORSO=[".33e331...","1334331...","1334332...","1333332...","1233332...",".233321...",".233321...",".223221..."]
LEGS=[".118811...",".188.88...",".188.88...",".188.88...",".188.88...","199..199.."]
def lift(look):
    im=np.zeros((32,32),np.uint8)
    im[28:30,2:30]=10;im[28,2:30]=11;im[30,3:29]=1;im[29,6::6]=1                       # the plank
    for x in (3,28): im[14:28,x]=10
    im[14,3:29]=15;im[21,3:29]=10                                                     # the rail
    _put(im,UP if look else HEAD,11,8);_put(im,TORSO,11,14);_put(im,LEGS,11,22)
    im[14,3:11]=15;im[14,21:29]=15;im[21,3:11]=10;im[21,20:29]=10
    _line(im,19,16,23,14,3);im[14,23]=5                                               # a hand on it
    im[16:19,25:28]=np.array([[15,15,15],[13,12,13],[13,12,13]]);im[15,26]=15          # his lantern hangs there
    return im
def walk(f):
    im=np.zeros((32,32),np.uint8);_put(im,HEAD,10,12+0*f);_put(im,TORSO,10,18)
    if f: _line(im,13,26,10,31,8);_line(im,15,26,19,31,8);im[31,9:12]=9;im[31,18:21]=9
    else: _line(im,14,26,13,31,8);_line(im,15,26,15,31,8);im[31,13:17]=9
    _line(im,17,20,20,25,3);im[26:29,20:23]=np.array([[15,15,15],[13,12,13],[13,12,13]]);im[25,20]=5
    return im
def ride(f):
    im=np.zeros((32,32),np.uint8);b=bike();im[2:,:]=b[:-2] if False else im[2:,:];im=np.where(b>0,b,im).astype(np.uint8)
    a=f*2*math.pi/3;px,py=14+2.6*math.cos(a),26+2.4*math.sin(a);qx,qy=14-2.6*math.cos(a),26-2.4*math.sin(a)
    for (x,y),c in (((qx,qy),1),((px,py),8)):                                         # far leg, near leg
        kx,ky=(12+x)/2+3,(16+y)/2-1.5;_line(im,12,16,kx,ky,c if c==8 else 1);_line(im,12,17,kx,ky+1,c if c==8 else 1);_line(im,kx,ky,x,y,c if c==8 else 1);im[min(31,int(round(y))+0),int(round(x))]=9
    for k in range(9):                                                                # his back, bent to the bars
        x=12+k*.35;im[int(16-k),int(x)-2:int(x)+3]=[1,2,3,3,4] if k<8 else [1,2,3,3,3]
    _line(im,16,9,21,13,3);_line(im,16,10,21,14,2);im[13,21]=5
    _put(im,HEAD,11,2)
    return im
def post():
    im=man()[0].copy();im[:,:18]=0;im[19:24,18:22]=0                                   # the crank with nobody at it
    for k in range(24):
        t=k*math.pi/12;im[int(round(19+4.2*math.sin(t))),int(round(22.5+4.2*math.cos(t)))]=15
    return im
def cage():
    im=lift(0);m=lift(0);im[8:28,9:27]=0;im[14,3:29]=15;im[21,3:29]=10;im[28,2:30]=11;im[28,3:28]=11
    im[16:19,25:28]=0;im[15,26]=0
    return im
def keeper():
    # 0-1 on the lift, 2-3 walking, 4-6 riding, 7 the lift empty, 8-11 at the crank, 12 the crank alone, 13 the bicycle
    return [lift(0),lift(1),walk(0),walk(1)]+[ride(f) for f in range(3)]+[cage()]+man()+[post(),bike()]
if __name__=="__main__":
    k=np.vstack(keeper());p=np.zeros((256,3),np.uint8);p[:16]=PMAN
    Image.fromarray(np.hstack([PMAN[x] for x in keeper()])).resize((32*14*5,160),0).save("keeper_view.png")
