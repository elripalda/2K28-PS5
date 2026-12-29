"""Where detour code returns into an address it pushed itself. Follows every path of each function in the mod's code
(0x014BA000 up) through its jumps, keeping what is on the stack above the entry; at each `ret`, reports a constant on top
(a jump by `push F; ret`) or a depth that is not zero. Usage: ret_push_census.py"""
import json, struct, collections, capstone
d=open("analysis/modded.xbe","rb").read(); base=struct.unpack_from("<I",d,0x104)[0]; k,h=struct.unpack_from("<II",d,0x11c)
S=[struct.unpack_from("<5I",d,h-base+i*56)[1:5] for i in range(k)]
def rd(va,n):
    for a,vs,raw,rs in S:
        if a<=va<a+rs: return d[raw+va-a:raw+min(rs,va-a+n)]
    return b""
F=json.load(open("lift/modded-v2/toolkit/tools/disasm/output/functions.json"))
starts={int(f["start"],16) for f in F}; CAVE=0x14BA000
md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32); md.detail=True
cache={}
def ins(va):
    if va not in cache: cache[va]=next(md.disasm(rd(va,16),va,1),None)
    return cache[va]
def walk(entry):
    out=set(); seen=set(); todo=[(entry,())]; steps=0
    while todo and steps<4000:
        va,st=todo.pop()
        while steps<4000:
            steps+=1
            if (va,st) in seen: break
            seen.add((va,st)); i=ins(va)
            if i is None or len(st)>400: break
            m,o=i.mnemonic,i.operands; nx=va+i.size
            if m=="push": st+=((("K",o[0].imm&0xffffffff) if o[0].type==2 else "?"),)
            elif m=="pop": st=st[:-1] if st else None
            elif m in("pushal","pushad"): st+=("?",)*8
            elif m in("popal","popad"): st=st[:-8] if len(st)>=8 else None
            elif m in("pushfd","pushf"): st+=("?",)
            elif m in("popfd","popf"): st=st[:-1] if st else None
            elif m in("sub","add") and o[0].type==1 and i.reg_name(o[0].reg)=="esp":
                if o[1].type!=2 or o[1].imm%4: break
                n=o[1].imm//4*(1 if m=="sub" else -1)
                st=st+("?",)*n if n>=0 else (st[:n] if -n<=len(st) else None)
            elif m in("ret","retn"):
                if st: out.add((va,st[-1][1] if st[-1]!="?" else 0,len(st)))
                break
            elif m=="jmp":
                if o[0].type!=2: break
                nx=o[0].imm&0xffffffff
                if nx<CAVE: break
            elif m=="call":
                break_=False
                t=o[0].imm&0xffffffff if o[0].type==2 else 0
                if t==nx: st+=("?",)
                else: # callee cleans its own arguments: unknown, so only follow calls with nothing pushed since
                    pass
            elif m[0]=="j" and o and o[0].type==2: todo.append((o[0].imm&0xffffffff,st))
            elif m in("leave","int3","hlt","ud2") or (o and o[0].type==1 and i.reg_name(o[0].reg)=="esp" and m in("mov","and","lea","xchg")): break
            if st is None: break
            va=nx
    return out
# who enters mod code from outside it, and how
hits=collections.OrderedDict()
for f in sorted(starts):
    if f<CAVE: continue
    for r,kk,depth in walk(f):
        if kk and rd(kk,1): hits.setdefault(f,set()).add((hex(r),hex(kk),depth))
calls=collections.defaultdict(list)
for a,vs,raw,rs in S:
    b=d[raw:raw+rs]
    for op,name in((0xE8,"call"),(0xE9,"jmp")):
        o=b.find(bytes([op]))
        while 0<=o<=len(b)-5:
            t=(a+o+5+struct.unpack_from("<i",b,o+1)[0])&0xffffffff
            if t in hits: calls[t].append((name,hex(a+o)))
            o=b.find(bytes([op]),o+1)
print(len(hits),"functions return into an address they pushed")
c=collections.Counter()
for f,v in hits.items():
    kinds=collections.Counter(n for n,_ in calls[f]); c[tuple(sorted(kinds))]+=1
    if "call" in kinds: print(hex(f),sorted(v)[:2],"called from",[x for n,x in calls[f] if n=="call"][:4])
print("entered by:",dict(c))
