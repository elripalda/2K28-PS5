"""Seeds for direct call/jump targets the detector missed, followed until no new ones appear.
Usage: seed_targets.py <functions.json> <out seeds.json>"""
import json,struct,capstone,bisect,sys,collections
d=open("analysis/modded.xbe","rb").read(); md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
base=struct.unpack_from("<I",d,0x104)[0]; k,h=struct.unpack_from("<II",d,0x11c)
S=[struct.unpack_from("<5I",d,h-base+i*56)[1:5] for i in range(k)]
def at(va,n):
    for a,vs,raw,rs in S:
        if a<=va<a+rs: return d[raw+va-a:raw+min(rs,va-a+n)]
    return b""
A=sorted((a["va"],a["va"]+a["size"]) for a in json.load(open("analysis/mod-allocations.json")) if a["kind"]=="code"); as_=[a[0] for a in A]
def code(t):
    if t>=0x14BA000:
        i=bisect.bisect_right(as_,t)-1; return i>=0 and t<A[i][1]
    return 0x11000<=t<0x4E3AE0 and bool(at(t,1))
fn={int(f["start"],16):int(f["end"],16) for f in json.load(open(sys.argv[1]))}; order=sorted(fn)
BAD={"outsb","outsd","insb","insd","arpl","aas","daa","das","bound","aaa","aam","aad","les","lds","salc","ljmp","lcall","into","enter","hlt","iretd","in","out"}
def body(s,e):
    r=[]
    for i in md.disasm(at(s,e-s),s): r.append(i)
    return r
def ok(ins): return ins and not any(i.mnemonic in BAD for i in ins)
def linear(t):
    r=[]; far=t
    for i in md.disasm(at(t,0x4000),t):
        r.append(i); m=i.mnemonic
        if m[0]=="j" and i.op_str.startswith("0x"):
            x=int(i.op_str,16)
            if m!="jmp" and t<=x<t+0x4000: far=max(far,x)
        if (m in("ret","int3") or m=="jmp") and i.address+i.size>far: break
    return r
boundary={}
def inside(t):
    i=bisect.bisect_right(order,t)-1
    s=order[i]; e=fn[s]
    if t>=e: return None
    if s not in boundary: boundary[s]={x.address for x in body(s,e)}
    return t in boundary[s]
want={}; reject=collections.Counter(); todo=[]
def scan(ins,s,e,src):
    for i in ins:
        if i.mnemonic in("call","jmp") and i.op_str.startswith("0x"):
            t=int(i.op_str,16)
            if t in fn or s<=t<e or t in want: continue
            if not code(t): reject["not code"]+=1; continue
            if inside(t) is False: reject["mid-instruction"]+=1; bad.append(hex(t)); continue
            l=linear(t)
            if not ok(l): reject["does not decode as code"]+=1; continue
            want[t]=src; todo.append((t,l))
bad=[]
for s,e in fn.items():
    b=body(s,e)
    if ok(b): scan(b,s,e,s)
while todo:
    t,l=todo.pop(); scan(l,t,l[-1].address+l[-1].size,t)
alias={t for t in want if inside(t)}
json.dump([{"start":"0x%08X"%t,"note":"branch target inside a function"} for t in sorted(alias)],open(sys.argv[2].replace(".json","-alias.json"),"w"),indent=1); print("aliases",len(alias))
want={t:s for t,s in want.items() if t not in alias}
json.dump([{"start":"0x%08X"%t,"observed":True,"note":"direct branch target from %08X"%s} for t,s in sorted(want.items())],open(sys.argv[2],"w"),indent=1)
print("seeds",len(want),"rejected",dict(reject),"mid:",bad[:20])
