"""Watchdog stack -> guest call chain: keeps words that follow a call instruction, names their function."""
import sys,re,json,struct,bisect
d=open("analysis/modded.xbe","rb").read(); base=struct.unpack_from("<I",d,0x104)[0]; k,h=struct.unpack_from("<II",d,0x11c)
S=[struct.unpack_from("<5I",d,h-base+i*56)[1:5] for i in range(k)]
def at(va,n):
    for a,vs,raw,rs in S:
        if a<=va<a+rs: return d[raw+va-a:raw+va-a+n]
    return b""
F=sorted(int(f["start"],16) for f in json.load(open("lift/modded-v2/toolkit/tools/disasm/output/functions.json")))
A=sorted((a["va"],a["va"]+a["size"],a["owner"]) for a in json.load(open("analysis/mod-allocations.json")))
for l in open(sys.argv[1],errors="replace"):
    if "[WATCHDOG]" in l or "regs:" in l or "recent ICALL" in l: print(l.strip()[:200])
    m=re.search(r"GS ([0-9A-F]{8}) ([0-9A-F]{8})",l)
    if m:
        v=int(m[2],16)
        if 0x11000<=v<0x4E3AE0 or 0x14BA000<=v<0x1677000:
            b=at(v-7,7)
            if len(b)==7 and (b[2]==0xE8 or b[1]==0xFF or b[4]==0xFF or b[5]==0xFF or b[0]==0xFF):
                f=F[bisect.bisect_right(F,v)-1]; o=[x[2] for x in A if x[0]<=v<x[1]]
                print(m[1],"ret",hex(v),"in",hex(f),o)
