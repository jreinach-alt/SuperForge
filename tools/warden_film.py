"""Decode 512 pictures with their actual HUD from the Warden tour."""
from pathlib import Path
import subprocess, pickle, sys
import numpy as np
from PIL import Image
from warden_probe import picture

dest=Path(sys.argv[1])
d=pickle.loads(Path('build/warden-tests/tour/run.pickle').read_bytes())
font=np.unpackbits(np.fromfile('build/assets/font_2bpp.bin',np.uint8).reshape(-1,8,2)[:64,:,0,None],axis=2)
p=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pixel_format','rgb24','-s','224x144','-framerate','30','-i','-','-vf','scale=896:576:flags=neighbor','-pix_fmt','yuv420p','-c:v','libx264','-crf','16','-preset','veryfast','-maxrate','3500k','-bufsize','3800k','-movflags','+faststart',str(dest/'Warden.mp4')],stdin=subprocess.PIPE)
for i in range(512):
    r=d['shown'][i]
    frame=picture(r)
    row=(np.frombuffer(r['hud'],'<u2').reshape(32,32)[5,2:30].astype(int)&1023)-688
    if row.max()<64 and row.min()>=0:
        bitmap=font[row].transpose(1,0,2).reshape(8,224)
        frame[:8]=np.where(bitmap[:,:,None],[255,255,255],[16,8,24])
    if i in (120,126,130,220):print(i,''.join(chr(c+32) for c in row))
    p.stdin.write(frame.tobytes())
p.stdin.close()
assert p.wait()==0
