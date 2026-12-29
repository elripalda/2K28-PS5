"""Which stubbed call targets are reachable from the entry point through direct calls/jumps?"""
import json,re,struct,capstone,bisect,collections
d=open("analysis/modded.xbe","rb").read(); md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
base=struct.unpack_from("<I",d,0x104)[0]; k,h=struct.unpack_from("<II",d,0x11c)
S=[struct.unpack_from("<5I",d,h-base+i*56)[1:5] for i in range(k)]
def at(va,n):
    for a,vs,raw,rs in S:
        if a<=va<a+rs: return d[raw+va-a:raw+min(rs,va-a+n)]
    return b""
fn={int(f["start"],16):int(f["end"],16) for f in json.load(open("lift/modded-seeded/toolkit/tools/disasm/output/functions.json"))}
callers=collections.defaultdict(set)
for s,e in fn.items():
    for i in md.disasm(at(s,e-s),s):
        if i.mnemonic in("call","jmp") and i.op_str.startswith("0x"):
            t=int(i.op_str,16)
            if t not in fn and not s<=t<e: callers[t].add((s,i.mnemonic))
reg=lambda a: "mod" if a>=0x14BA000 else "retail text" if a<0x420114 else "retail libs"
c=collections.Counter()
good=[]
for t,cs in callers.items():
    where="nowhere" if not at(t,1) else reg(t)
    c[(where,"/".join(sorted({reg(s) for s,_ in cs})))]+=1
    if where!="nowhere" and any(s<0x14BA000 for s,_ in cs): good.append((t,cs))
print("unlifted direct targets:",len(callers)); [print(n,"target in",a,"called from",b) for (a,b),n in c.most_common()]
print("called from retail code:"); 
for t,cs in sorted(good)[:40]: print(hex(t),[hex(s)+" "+m for s,m in sorted(cs)][:4])
