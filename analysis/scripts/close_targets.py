"""Give every direct branch or call target, and every arm of a jump table with a checked index, that lies inside or just past a known function an entry of its own.
A branch that leaves its function for an address nobody starts at is lifted as an empty stub, so the code is skipped.
Each new entry runs to the end of the function that holds it, and its own branches are followed until none is left over.
So does an address that mod code writes over a return address (`mov dword ptr [esp], K` and a jump to the function
it wraps: the function returns to K, which does the wrapper's second half; the season before the draft, 0x01563041).
With --original <original.xbe>, a direct branch or call into mod code that is not in one of the mod's code blocks gets
an entry too, when clean code starts there: helpers the mod keeps behind a table in a read-only block (classic teams,
0x01509980), and code written over data of the game's own, told by bytes that differ from the original executable (the
end of the rewritten player generator, 0x004F5082 in .rdata: without it the draft stopped half way through a player; and 0x00010A10 and 0x00010B40 in the
spare room of the executable's header, the first of them called in every game).
Usage: close_targets.py <functions.json> <modded.xbe> <mod-allocations.json> [out.json] [--original <original.xbe>]"""
import sys,json,struct,bisect,collections,capstone
ORIG=None
if "--original" in sys.argv:
    _i=sys.argv.index("--original"); ORIG=open(sys.argv[_i+1],"rb").read(); del sys.argv[_i:_i+2]
f=sys.argv[1]; d=open(sys.argv[2],"rb").read(); A=json.load(open(sys.argv[3])); out=sys.argv[4] if len(sys.argv)>4 else f
md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
import re
IMM=re.compile(r"\b0x[0-9a-f]{5,6}\b"); BRACKETS=re.compile(r"\[[^\]]*\]")
base=struct.unpack_from("<I",d,0x104)[0]; k,h=struct.unpack_from("<II",d,0x11c)
S=[struct.unpack_from("<5I",d,h-base+i*56)[1:5] for i in range(k)]
def at(va,n):
    if base<=va<base+0x1000: return d[va-base:min(0x1000,va-base+n)]      # the header's page: the mod has code in its spare room
    for a,vs,raw,rs in S:
        if a<=va<a+rs: return d[raw+va-a:raw+min(rs,va-a+n)]
    return b""
code=sorted((a["va"],a["va"]+a["size"]) for a in A if a["kind"]=="code"); lo=min(a["va"] for a in A)
def is_code(t):
    if t<lo: return 0x11000<=t<0x4E3AE0
    i=bisect.bisect_right(code,(t,1<<33))-1; return i>=0 and t<code[i][1]
allocs=sorted((a["va"],a["va"]+a["size"]) for a in A)
if ORIG:
    _ob=struct.unpack_from("<I",ORIG,0x104)[0]; _ok,_oh=struct.unpack_from("<II",ORIG,0x11c)
    SO=[struct.unpack_from("<5I",ORIG,_oh-_ob+i*56)[1:5] for i in range(_ok)]
def at_o(va,n):
    if _ob<=va<_ob+0x1000: return ORIG[va-_ob:min(0x1000,va-_ob+n)]
    for a,vs,raw,rs in SO:
        if a<=va<a+rs: return ORIG[raw+va-a:raw+min(rs,va-a+n)]
    return b""
def soft_code(t):
    """mod code outside the mod's code blocks: in another of its blocks, or over the game's data (bytes the mod changed)"""
    if ORIG is None: return False
    if t>=lo:
        i=bisect.bisect_right(allocs,(t,1<<33))-1; return i>=0 and t<allocs[i][1]
    return (0x4E3AE0<=t or base<=t<base+0x1000) and len(at(t,16))==16 and at(t,16)!=at_o(t,16)
fn=json.load(open(f)); end={int(x["start"],16):int(x["end"],16) for x in fn}; rec={int(x["start"],16):x for x in fn}
base_order=sorted(end); reach=[]; m=0
for s in base_order: m=max(m,end[s]); reach.append(m)
cache={}
def arms(t,n):
    """entries of a jump table with n slots, [] unless all of them are code"""
    b=at(t,4*n); v=struct.unpack("<%dI"%n,b) if len(b)==4*n else ()
    return v if v and all(map(is_code,v)) else ()
def near(s,t):
    """arms of a table without a checked index: the compiler puts them between the function's start and the table, or the
    table right behind the jump with the arms after it"""
    out=[]
    for i in range(256):
        b=at(t+4*i,4); v=struct.unpack("<I",b)[0] if len(b)==4 else 0
        if (s<=v<t or t<v<t+0x4000) and t<0x4E3AE0 and is_code(v): out.append(v)      # before the table, or after it (0x1BDDD3 sits right behind its jmp)
        elif i: break
    return out
def scan(s,e):
    """instruction starts and the branch/call targets outside [s,e)"""
    if (s,e) not in cache:
        b=set(); t=set(); top=None
        pushed=None
        for a,n,mn,op in md.disasm_lite(at(s,e-s),s):
            b.add(a)
            if op.startswith("0x") and (mn[0]=="j" or mn=="call"):
                x=int(op,16)
                if not s<=x<e:
                    t.add((x,mn))
                    if mn=="jmp" and pushed is not None and not s<=pushed<e: t.add((pushed,"jmp"))   # push K; jmp F: F returns to K
            elif mn=="cmp":
                v=op.split(", ")[-1]; top=int(v,16) if v.startswith("0x") else int(v) if v.isdigit() else None
            elif mn=="jmp" and op.startswith("dword ptr [e") and "*4 + 0x" in op:
                T=int(op.split("+ ")[1][:-1],16)
                t.update((x,mn) for x in [*near(s,T),*(arms(T,top+1) if top is not None and top<512 else ())] if pushed is not None or not s<=x<e)   # push K; jmp [table]: the arms are called, those inside too
            if mn=="mov" and op.startswith("dword ptr [esp], 0x"):      # mov [esp], K; jmp F: the return address is replaced, F returns to K
                x=int(op.split(", ")[1],16)
                if x>=lo and is_code(x): t.add((x,"jmp"))
            pushed=int(op,16) if mn=="push" and op.startswith("0x") and n==5 else None
            if s>=lo and "0x" in op:                # mod code naming an address inside the game's code
                for v in IMM.findall(BRACKETS.sub("",op)):
                    x=int(v,16)
                    if 0x11000<=x<0x4E3AE0 and not (mn[0]=="j" or mn=="call"): t.add((x,"imm"))
        cache[s,e]=(b,t)
    return cache[s,e]
BAD={"outsb","outsd","insb","insd","arpl","aas","daa","das","bound","aaa","aam","aad","les","lds","salc","ljmp","lcall","into","enter","hlt","iretd","in","out","int1","int3"}
def runs(t,lim):
    """length of plausible code at t, in a gap between functions. A branch may leave for code further on that is
    not joined to this (0x00010A10 ends in a ret, with a jne to 0x00010CAC before it and a table between the two):
    when what follows the first ret or jmp is not code, the function ends there and the branch's target is another"""
    far=t; first=0; count=0
    for a,n,mn,op in md.disasm_lite(at(t,min(lim-t,0x3000)),t):
        if mn in BAD: return first
        count+=1
        if mn[0]=="j" and mn!="jmp" and op.startswith("0x"):
            x=int(op,16)
            if t<=x<lim: far=max(far,x)
        if mn in("ret","jmp"):
            if a+n>far: return a+n-t
            if not first and count>=3: first=a+n-t
        if a+n==lim and lim in end: return a+n-t      # runs straight on into the next function
    return first
new={}; odd={}; how=collections.Counter(); work=list(base_order)
# addresses a run of the game asked for and did not find ("[ICALL] Failed to resolve VA ..." in a log): reached only
# through pointers worked out at run time, so nothing in the code names them
import os
_seen=os.path.join(os.path.dirname(os.path.abspath(sys.argv[3])),"seed-observed.json")
observed=[(int(x["start"],16),"jmp") for x in json.load(open(_seen))] if os.path.exists(_seen) else []
first=True
while work or first:
    if first: first=False; s=None; targets=observed
    else: s=work.pop(); e=end[s]; targets=scan(s,e)[1]
    for t,mn in targets:
        if t in end or t in odd: continue
        soft=False
        if not is_code(t):
            if mn=="imm" or not soft_code(t): odd[t]="not code"; continue
            soft=True
        i=bisect.bisect_right(base_order,t)-1; own=None
        while i>=0 and reach[i]>t:
            a=base_order[i]
            if end[a]>t and t in scan(a,end[a])[0] and (own is None or end[a]>own): own=end[a]
            i-=1
        kind="inside"
        if own is None:
            j=bisect.bisect_right(base_order,t)
            # a guess of the gap sweep's a few bytes on does not end real code (0x01563044 is the middle of a call)
            while j<len(base_order) and base_order[j]-t<64 and rec.get(base_order[j],{}).get("detection_method")=="gap_code": j+=1
            lim=base_order[j] if j<len(base_order) else t+0x3000
            n=runs(t,lim)
            if not n: odd[t]="no clean code from %X"%(s or 0); continue
            own=t+n; kind="soft" if soft else "gap"
        end[t]=own; new[t]=(kind,s); how[kind]+=1; work.append(t)
for t,(kind,s) in new.items():
    rec[t]=dict(rec[base_order[0]],start="0x%08X"%t,end="0x%08X"%end[t],size=end[t]-t,name="sub_%08X"%t,section=rec[s]["section"] if s in rec else ".text",
        confidence=0.88,detection_method="tail_jump_alias",num_instructions=len(scan(t,end[t])[0]),has_prologue=False,calls_to=[],called_by=[])
json.dump([rec[a] for a in sorted(rec)],open(out,"w"),indent=1)
print("closed targets:",dict(how),"code bytes added",sum(end[t]-t for t in new),"of",sum(int(x["size"]) for x in fn))
print("largest:",[(hex(t),end[t]-t) for t in sorted(new,key=lambda t:t-end[t])[:6]])
print("left alone:",collections.Counter(v.split(" from")[0] for v in odd.values()),[hex(t) for t in sorted(odd) if is_code(t)][:40])
