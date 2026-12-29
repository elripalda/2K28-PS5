"""Give a function that was cut short its real end.
A function whose last instruction is neither a return nor a jump, with no function starting where it ends, is lifted as C
that runs off its end: it returns with its frame still on the guest stack (0xBA940: the mod's text inside it ended the
first scan early). Decoding goes on from there, over forward jumps, to the return that ends it or to the next function.
Usage: extend_ends.py <functions.json> <xbe> <toolkit> [out.json]"""
import sys,json,struct,collections,capstone
sys.path.insert(0,sys.argv[3])
from tools.recomp.disasm import Disassembler
from tools.recomp.translator import FunctionTranslator
f=sys.argv[1]; d=open(sys.argv[2],"rb").read(); out=sys.argv[4] if len(sys.argv)>4 else f
base=struct.unpack_from("<I",d,0x104)[0]; k,h=struct.unpack_from("<II",d,0x11c)
S=[struct.unpack_from("<5I",d,h-base+i*56)[1:5] for i in range(k)]
def at(va,n):
    for a,vs,raw,rs in S:
        if a<=va<a+rs: return d[raw+va-a:raw+min(rs,va-a+n)]
    return b""
F=json.load(open(f)); starts={int(x["start"],16) for x in F}; D=Disassembler()
md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
END={"ret","retn","retf","jmp","int3","iretd","iret","hlt","ud2","ljmp"}
BAD={"outsb","outsd","insb","insd","arpl","aas","daa","das","bound","aaa","aam","aad","les","lds","salc","ljmp","lcall","into","enter","hlt","iretd","in","out","int1","int3","int"}
def decode(s,e):
    c=at(s,e-s)
    if len(c)!=e-s or e<=s: return []
    ins=D.disassemble_function(c,s,e); miss=FunctionTranslator._offbeat_targets(ins,s,e,set())
    return D.disassemble_function(c,s,e,resync=miss) if miss else ins
def closed(ins,e):
    """ends in a return or jump, or runs into the function that starts there. A last `call` is an end only where a
    function follows (a call that does not return); with anything else behind it the code goes on (0x14FA41)."""
    last=max(ins,key=lambda i:i.address); return last.mnemonic in END or e in starts
def real_end(s,e,ins):
    """where the code that starts at s really ends, None if what follows is not code"""
    last=max(ins,key=lambda i:i.address); p=last.address+last.size; lim=e+0x2000
    far=max([i.jump_target for i in ins if i.jump_target and p<i.jump_target<lim]+[p])
    while p<lim:
        moved=False
        for a,n,m,op in md.disasm_lite(at(p,min(lim-p,0x400)),p):
            if a in starts and a>=far and a>=e: return a
            if m in BAD: return None
            t=int(op,16) if op.startswith("0x") and m[0]=="j" else None
            if t is not None and a+n<t<lim: far=max(far,t)
            if m=="jmp" and t is not None and t>a+n and t==far: p=t; moved=True; break      # over data: go on at the target
            if m in END and a+n>=far and a+n>e: return a+n
            p=a+n; moved=True
        if not moved: return None
    return None
how=collections.Counter(); done=[]
def maybe_open(s,e):
    """cheap test: a straight decode that ends on something other than a return or jump, or a jump into an instruction"""
    c=at(s,e-s); b=set(); t=[]; last=None
    for a,n,m,op in md.disasm_lite(c,s):
        b.add(a); last=m
        if op.startswith("0x") and m[0]=="j":
            v=int(op,16)
            if s<=v<e: t.append(v)
    return last not in END or any(v not in b for v in t)      # a last `call` counts as open here; closed() decides
for x in F:
    s,e=int(x["start"],16),int(x["end"],16)
    if e in starts or not maybe_open(s,e): continue
    ins=decode(s,e)
    if not ins or closed(ins,e): continue
    n=real_end(s,e,ins); ins2=decode(s,n) if n else []
    if not ins2 or not closed(ins2,n): how["left open"]+=1; continue
    x["end"]="0x%08X"%n; x["size"]=n-s; x["num_instructions"]=len(ins2); how["given an end"]+=1; done.append((s,e,n))
json.dump(F,open(out,"w"),indent=1)
print("open ends:",dict(how),"bytes added",sum(n-e for s,e,n in done)); print("   ",["%x: %x -> %x"%t for t in done[:70]])
