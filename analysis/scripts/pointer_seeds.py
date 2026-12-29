"""Functions reached only through pointers: code addresses held in data or as immediates, with no function there.
Usage: pointer_seeds.py <functions.json> <out.json> [run.log ...]  (addresses a run failed to resolve are always seeded)"""
import json,struct,capstone,bisect,sys,collections,re
from capstone import x86 as X
d=open("analysis/modded.xbe","rb").read(); md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32); md.detail=False
mdd=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32); mdd.detail=True
base=struct.unpack_from("<I",d,0x104)[0]; k,h=struct.unpack_from("<II",d,0x11c)
S=[struct.unpack_from("<5I",d,h-base+i*56)[1:5] for i in range(k)]
def at(va,n):
    for a,vs,raw,rs in S:
        if a<=va<a+rs: return d[raw+va-a:raw+min(rs,va-a+n)]
    return b""
A=json.load(open("analysis/mod-allocations.json")); C=sorted((a["va"],a["va"]+a["size"]) for a in A if a["kind"]=="code"); cs=[c[0] for c in C]
def code(t):
    if t>=0x14BA000: i=bisect.bisect_right(cs,t)-1; return i>=0 and t<C[i][1]
    return 0x11000<=t<0x4E3AE0
fn={int(f["start"],16):int(f["end"],16) for f in json.load(open(sys.argv[1]))}; order=sorted(fn)
BAD={"outsb","outsd","insb","insd","arpl","aas","daa","das","bound","aaa","aam","aad","les","lds","salc","ljmp","lcall","into","enter","hlt","iretd","in","out","int1"}
def good(t):
    far=t; n=0
    for i in md.disasm(at(t,0x3000),t):
        n+=1; m=i.mnemonic
        if m in BAD or m=="int3": return False
        if m[0]=="j" and i.op_str.startswith("0x"):
            x=int(i.op_str,16)
            if m!="jmp" and t<=x<t+0x3000: far=max(far,x)
            if not at(x,1): return False
        if (m=="ret" or m=="jmp") and i.address+i.size>far: return True
    return False
def extent(t):
    far=t
    for i in md.disasm(at(t,0x3000),t):
        m=i.mnemonic
        if m[0]=="j" and m!="jmp" and i.op_str.startswith("0x"):
            x=int(i.op_str,16)
            if t<=x<t+0x3000: far=max(far,x)
        if (m=="ret" or m=="jmp") and i.address+i.size>far: return i.address+i.size
    return t+1
def owner(t):
    i=bisect.bisect_right(order,t)-1
    return order[i] if i>=0 and t<fn[order[i]] else None
refs=collections.defaultdict(set)
for a,vs,raw,rs in S:                                   # data words
    if a<0x4E3AE0 or 0x14BA000<=a: continue
    for o in range(raw+(-a)%4,raw+rs-3,4):
        v=struct.unpack_from("<I",d,o)[0]
        if v not in fn and code(v): refs[v].add("data")
cover=bytearray(0x4E3AE0-0x11000)                        # tables kept between functions in code sections
for f,e in fn.items():
    if f<0x4E3AE0: cover[f-0x11000:e-0x11000]=b"\1"*(min(e,0x4E3AE0)-f)
for a,vs,raw,rs in S:
    if a>=0x4E3AE0: continue
    for o in range(raw+(-a)%4,raw+rs-3,4):
        va=a+o-raw
        v=struct.unpack_from("<I",d,o)[0]
        if cover[va-0x11000] and not (code(v) and v<0x4E3AE0 and v%16==0 and not cover[v-0x11000] and at(v-2,2) in(b"\x90\x90",b"\xcc\xcc")): continue
        if v not in fn and code(v): refs[v].add("data")
for x in A:                                              # the mod's blocks; in its code blocks, only between functions
    b=at(x["va"],x["size"])
    for o in range((-x["va"])%4,len(b)-3,4):
        if x["kind"]=="code":
            i=bisect.bisect_right(order,x["va"]+o)-1
            if i>=0 and x["va"]+o<fn[order[i]]: continue
        v=struct.unpack_from("<I",b,o)[0]
        if v in fn or not code(v): continue
        # words between functions can be anything: game addresses only when they look like a function start
        if x["kind"]=="code" and v<0x14BA000 and not (v%16==0 and at(v-1,1) in(b"\x90",b"\xcc",b"\xc3")): continue
        refs[v].add("mod data" if x["kind"]=="code" else "data")
for s,e in fn.items():                                  # push/mov immediates
    for i in mdd.disasm(at(s,e-s),s):
        if i.mnemonic in("push","mov") and i.operands and i.operands[-1].type==X.X86_OP_IMM:
            v=i.operands[-1].imm&0xffffffff
            if v not in fn and code(v): refs[v].add("imm")
seen=set()
for l in sys.argv[3:]: seen|={int(x,16) for x in re.findall(r"Failed to resolve VA (0x[0-9A-F]+)",open(l,errors="replace").read())}
seen={v for v in seen if code(v) and v not in fn}
alias={}
def after_table(v):
    b=at(v-8,8)
    return len(b)==8 and all(v-0x4000<x<v and code(x) for x in struct.unpack("<2I",b))
def boundary(v,o):
    prev=None
    for i in md.disasm(at(o,fn[o]-o),o):
        if i.address==v: return prev
        if i.address>v: return None
        prev=i.mnemonic
    return None
out={}; why=collections.Counter(); todo=dict(refs); rounds=0
while todo:                                             # functions found here point at further functions
    rounds+=1; new=[]
    for v,src in todo.items():
        p=at(v-1,1); o=owner(v)
        if o is not None and "imm" in src and boundary(v,o) in("ret","jmp","int3","nop") and good(v): alias[v]="imm"; continue
        # after a jump table the decoder is out of step, so boundary() cannot see the start: padding before an aligned address
        if o is not None and "imm" in src and v%16==0 and at(v-2,2) in(b"\x90\x90",b"\xcc\xcc") and good(v): out[v]="imm, after padding"; continue
        # a neighbour measured too long hides real starts: aligned, after padding, a return or a jump table, and named from data
        if o is not None and v%16==0 and good(v) and (p in(b"\xcc",b"\x90",b"\xc3") or at(v-3,1)==b"\xc2" or after_table(v)):
            if after_table(v) and p not in(b"\xcc",b"\x90",b"\xc3") and "imm" not in src: why["inside a function"]+=1; continue
            alias[v]="hidden by a longer neighbour"; continue
        if o is not None: why["inside a function"]+=1; continue        # mostly jump tables, which the lifter reads itself
        if not (v%16==0 or p in(b"\xcc",b"\x90",b"\xc3") or at(v-3,1)==b"\xc2"): why["no boundary before it"]+=1; continue
        if not good(v): why["does not decode as code"]+=1; continue
        out[v]="/".join(sorted(src)); new.append(v)
    todo={}
    for s0 in new:
        e0=extent(s0)
        if s0 not in fn: fn[s0]=e0; bisect.insort(order,s0)
    for s0 in new:
        for i in mdd.disasm(at(s0,fn[s0]-s0),s0):
            if i.mnemonic in("push","mov") and i.operands and i.operands[-1].type==X.X86_OP_IMM:
                v=i.operands[-1].imm&0xffffffff
                if v not in fn and v not in refs and code(v): refs[v]={"imm"}; todo[v]={"imm"}
print("rounds",rounds)
print("static candidates",len(out),dict(why)); print("observed misses",[(hex(v),"found" if v in out or v in alias else "MISSED, refs %s owner %s"%(refs.get(v),owner(v) and hex(owner(v)))) for v in sorted(seen)])
for v in seen-set(out): (alias if owner(v) is not None else out).setdefault(v,"a run called it")
json.dump([{"start":"0x%08X"%v,"note":s} for v,s in sorted(alias.items())],open(sys.argv[2].replace(".json","-alias.json"),"w"),indent=1); print("aliases",len(alias))
json.dump([{"start":"0x%08X"%v,"observed":True,"note":"function pointer (%s)"%s} for v,s in sorted(out.items())],open(sys.argv[2],"w"),indent=1); print("seeds",len(out))
