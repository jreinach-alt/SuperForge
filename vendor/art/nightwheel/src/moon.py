import numpy as np, math
from PIL import Image
N=1024;R=272;rng=np.random.RandomState(12)
y,x=np.mgrid[0:N,0:N];X=(x-N/2)/R;Y=(y-N/2)/R;r2=X*X+Y*Y;ins=r2<1;Z=np.sqrt(np.clip(1-r2,0,1))
def noise(s,o=5):
    t=np.zeros((N,N));amp=1
    for k in range(o):
        n=2**k*s;g=rng.rand(n+2,n+2);u=(X*.5+.5).clip(0,1)*n;v=(Y*.5+.5).clip(0,1)*n;i=u.astype(int);j=v.astype(int);fu=u-i;fv=v-j;fu=fu*fu*(3-2*fu);fv=fv*fv*(3-2*fv)
        t+=amp*((g[j,i]*(1-fu)+g[j,i+1]*fu)*(1-fv)+(g[j+1,i]*(1-fu)+g[j+1,i+1]*fu)*fv);amp*=.55
    return t/2.1
h=noise(6)*.05;alb=np.where(noise(3)>.52,.62,1.0);
from numpy import clip
m=clip((noise(3)-.44)/.08,0,1);alb=1-.5*m
for i in range(170):
    a=rng.rand()*2*math.pi;q=math.sqrt(rng.rand())*.97;cx,cy=q*math.cos(a),q*math.sin(a);w=[.025,.035,.05,.07,.1,.16][min(5,int(rng.exponential(1.3)))]
    cz=math.sqrt(max(0,1-q*q));d=np.sqrt((X-cx)**2+(Y-cy)**2+(Z-cz)**2)/w
    h+=w*np.where(d<1,-.24*(1-d**4)+.13*d**8,.16*np.exp(-(d-1)*4)*(d>=1));
    if w>=.07: alb+=.18*np.exp(-np.clip(d-1,0,9)*1.1)*(d>=.9)*(rng.rand()>.4)
gy,gx=np.gradient(h*R);k=1.15
# straight light with a little of every side's rim: it turns with the part
sh=1/np.sqrt(1+(k*gx)**2+(k*gy)**2);lit=(.74+.26*Z**.5)*(.42+.58*sh**1.5)*.90+k*.16*(-gx*X-gy*Y)
v=clip(lit*alb,0,1.15)
rgb=np.stack([v*250,v*244,v*224+10],-1).clip(0,255);out=np.dstack([rgb,ins*255]).astype(np.uint8);Image.fromarray(out).save("out/moon.png")
