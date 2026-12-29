"""Contact sheet of a run's frames: sheet.py <frames folder> <out.png> [max] [first frame]"""
import glob,sys
from PIL import Image
m=int(sys.argv[3]) if len(sys.argv)>3 else 12; first=int(sys.argv[4]) if len(sys.argv)>4 else 0
fs=[]
for f in sorted(glob.glob(sys.argv[1]+"/*.bmp")):
    try:
        if int(f[-10:-4])>=first: Image.open(f).load(); fs.append(f)
    except Exception: pass                      # cut off when the run was stopped
if len(fs)>m: fs=[fs[round(k*(len(fs)-1)/(m-1))] for k in range(m)]
W,H,c=426,240,3; s=Image.new("RGB",(W*c,H*max(1,(len(fs)+c-1)//c)))
for k,f in enumerate(fs): s.paste(Image.open(f).convert("RGB").resize((W,H)),((k%c)*W,(k//c)*H))
s.save(sys.argv[2]); print([f[-10:-4] for f in fs])
