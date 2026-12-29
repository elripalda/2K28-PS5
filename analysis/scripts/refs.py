"""Who names an address: words in data, immediates and branches in code. Usage: refs.py 0xADDR [...]"""
import sys,json,struct
d=open("analysis/modded.xbe","rb").read(); base=struct.unpack_from("<I",d,0x104)[0]; k,h=struct.unpack_from("<II",d,0x11c)
S=[struct.unpack_from("<5I",d,h-base+i*56)[1:5] for i in range(k)]
F=sorted((int(f["start"],16),int(f["end"],16)) for f in json.load(open("lift/modded-v2/toolkit/tools/disasm/output/functions.json")))
own=lambda v:[hex(a) for a,b in F if a<=v<b][:1]
for t in (int(x,16) for x in sys.argv[1:]):
    p=struct.pack("<I",t); r=[]
    for a,vs,raw,rs in S:
        o=d.find(p,raw,raw+rs)
        while o>=0: r.append((hex(a+o-raw),"word",own(a+o-raw))); o=d.find(p,o+1,raw+rs)
        for op in(b"\xe8",b"\xe9"):
            o=d.find(op,raw,raw+rs)
            while o>=0 and o+5<=raw+rs:
                if (a+o-raw+5+struct.unpack_from("<i",d,o+1)[0])&0xffffffff==t: r.append((hex(a+o-raw),"call" if op==b"\xe8" else "jmp",own(a+o-raw)))
                o=d.find(op,o+1,raw+rs)
    print(hex(t),r[:40])
