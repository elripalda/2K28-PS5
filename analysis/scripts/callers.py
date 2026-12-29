"""Name the callers in '[ICALL]' failure lines of a run log."""
import re,sys,json,struct,bisect
d=open("analysis/modded.xbe","rb").read(); base=struct.unpack_from("<I",d,0x104)[0]; k,h=struct.unpack_from("<II",d,0x11c)
S=[struct.unpack_from("<5I",d,h-base+i*56)[1:5] for i in range(k)]
def at(va,n):
    for a,vs,raw,rs in S:
        if a<=va<a+rs: return d[raw+va-a:raw+va-a+n]
    return b""
F=sorted(int(f["start"],16) for f in json.load(open("lift/modded-v2/toolkit/tools/disasm/output/functions.json")))
for l in open(sys.argv[1],errors="replace"):
    if "[ICALL]" in l: print(l.strip()[:150])
    if ", stack:" in l:
        print(l.split(", stack:")[0]); w=[int(x,16) for x in l.split("stack:")[1].split()]
        for n,v in enumerate(w):
            if 0x11000<=v<0x4E3AE0 or 0x14BA000<=v<0x1677000:
                b=at(v-7,7)
                if len(b)==7 and (b[2]==0xE8 or 0xFF in(b[0],b[1],b[4],b[5])): print("   +%X ret %X in %X"%(n*4,v,F[bisect.bisect_right(F,v)-1]))
