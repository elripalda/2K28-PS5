"""Mod code: push imm/ret jumps, and jumps or calls to code that reads flags before setting them."""
import json,struct,capstone,sys,collections
sys.path.insert(0,"recomp/defjam-ps5/tools/xboxrecomp")
from tools.recomp.lifter import _EFLAGS_PRESERVE
d=open("analysis/modded.xbe","rb").read(); md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
base=struct.unpack_from("<I",d,0x104)[0]; k,h=struct.unpack_from("<II",d,0x11c)
S=[struct.unpack_from("<5I",d,h-base+i*56)[1:5] for i in range(k)]
def at(va,n):
    for a,vs,raw,rs in S:
        if a<=va<a+rs: return d[raw+va-a:raw+min(rs,va-a+n)]
    return b""
fn=json.load(open("lift/modded-seeded/toolkit/tools/disasm/output/functions.json")); starts={int(f["start"],16) for f in fn}
def reads(va):
    for i in md.disasm(at(va,64),va):
        m=i.mnemonic
        if m in("jecxz",): return None
        if (m[0]=="j" and m!="jmp") or m.startswith(("set","cmov")) or m in("adc","sbb","pushfd","lahf","rcl","rcr","cmc"): return (hex(i.address),m)
        if m in _EFLAGS_PRESERVE and m not in("call","ret","int3"): continue
        if m[0]=="f" and "com" not in m: continue
        return None
pr={}; tj=collections.Counter()
for f in fn:
    s,e=int(f["start"],16),int(f["end"],16); prev=None
    mod=s>=0x14BA000
    for i in md.disasm(at(s,e-s),s):
        if i.mnemonic=="ret" and prev and prev.mnemonic=="push" and prev.op_str.startswith("0x"): pr[prev.address]=(int(prev.op_str,16),s)
        if mod and i.mnemonic[0]=="j" and i.op_str.startswith("0x"):
            t=int(i.op_str,16)
            if t<0x14BA000: tj[t]+=1
        prev=i
print("push/ret:",len(pr)); 
for a,(t,s) in sorted(pr.items()): print(" ",hex(a),"->",hex(t),"known" if t in starts else "NOT A KNOWN FUNCTION","in",hex(s))
r={t:reads(t) for t in tj}; r={t:x for t,x in r.items() if x}
print("mod->retail jump targets",len(tj),"that read incoming flags:",len(r)); print([(hex(t),x[1]) for t,x in r.items()][:40])
q=[ (hex(s),reads(s)) for s in sorted(starts) if s>=0x14BA000 and reads(s)]
c=collections.Counter(x[1] for _,x in q); print("mod functions whose first flag use is a read:",c); print([x for x in q if x[1][1] not in("pushfd",)][:30])
