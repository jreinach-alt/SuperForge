"""export.py - the converted art as indexed PNGs, the form the repository keeps"""
import numpy as np, sys, os
from PIL import Image
import sprites as S
A=np.load("art.npz");out=sys.argv[1];os.makedirs(out,exist_ok=True)
def save(n,a,pal):
    im=Image.fromarray(a.astype(np.uint8),"P");im.putpalette(np.asarray(pal,np.uint8).reshape(-1).tolist());im.save(f"{out}/{n}.png",optimize=True)
pal=A['pal'].copy()
for i in range(3): pal[i*16:i*16+16]=A['wpal'][i]
pal[0::16]=A['back']
save("body",A['idx'],pal)
Image.fromarray((A['pri']*1).astype(np.uint8)).save(f"{out}/front.png")
save("wheel_256",A['tex0'],A['wbase']);save("wheel_128",A['mip1'],A['wbase']);save("pinion_128",A['ptex'],A['ppal'])
sp=np.zeros((128,3),np.uint8);sp[0:16]=S.PSPARK;sp[16:32]=S.PSTEAM;sp[32:48]=S.PMAN;sp[64:80]=A['ppal']
save("sprites",S.sheet(),sp)
