"""Contact sheet of the last N frames: tail_sheet.py <frames folder> <out.png> [N]"""
import sys,glob
from PIL import Image
f=sorted(glob.glob(sys.argv[1]+"/frame-*.bmp"))[-int(sys.argv[3]) if len(sys.argv)>3 else -12:]
s=Image.new("RGB",(3*520,((len(f)+2)//3)*293))
for i,x in enumerate(f):
    try: s.paste(Image.open(x).convert("RGB").resize((520,293)),((i%3)*520,i//3*293))
    except Exception as e: print(x,e)
s.save(sys.argv[2]); print(f[0][-10:-4],f[-1][-10:-4])
