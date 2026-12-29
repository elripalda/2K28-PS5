"""Functions whose last instruction is not a return or jump: the lifted C runs off the end and returns with the frame still
on the stack. Usage: open_ends.py <functions.json> <xbe> [toolkit]   (toolkit: decode as the translator does, with resync)"""
import sys,json,struct,collections
sys.path.insert(0,sys.argv[3] if len(sys.argv)>3 else "recomp/defjam-ps5/tools/xboxrecomp")
from tools.recomp.disasm import Disassembler
from tools.recomp.translator import FunctionTranslator
F=json.load(open(sys.argv[1])); d=open(sys.argv[2],"rb").read(); base=struct.unpack_from("<I",d,0x104)[0]; k,h=struct.unpack_from("<II",d,0x11c)
S=[struct.unpack_from("<5I",d,h-base+i*56)[1:5] for i in range(k)]
def at(va,n):
    for a,vs,raw,rs in S:
        if a<=va<a+rs: return d[raw+va-a:raw+min(rs,va-a+n)]
    return b""
starts={int(f["start"],16) for f in F}; D=Disassembler(); out=collections.defaultdict(list)
END={"ret","retn","retf","jmp","int3","iretd","iret","hlt","ud2","ljmp"}
for f in F:
    s,e=int(f["start"],16),int(f["end"],16); c=at(s,e-s)
    if len(c)!=e-s or e-s<1: continue
    ins=D.disassemble_function(c,s,e)
    miss=FunctionTranslator._offbeat_targets(ins,s,e,set())
    if miss: ins=D.disassemble_function(c,s,e,resync=miss)
    if not ins: continue
    last=max(ins,key=lambda i:i.address); m=last.mnemonic.split()[-1] if last.mnemonic.startswith(("rep","lock")) else last.mnemonic
    if m in END: continue
    kind=("call" if m=="call" else "other")+(" then function" if e in starts else " then gap")
    out[kind].append((s,e,f.get("detection_method"),last.mnemonic+" "+getattr(last,"op_str","")))
for kkind,v in sorted(out.items()):
    print(kkind,len(v))
    for s,e,dm,l in v[:60]: print("   %x-%x %s | %s"%(s,e,dm,l[:50]))
