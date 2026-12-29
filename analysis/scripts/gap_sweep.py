"""Code that no function covers: in the gaps between known functions, whatever starts after padding (or right at the gap)
and decodes cleanly to a return or jump becomes a function. Such code is reached only through pointers computed at run
time, so no scan of calls or stored addresses finds it, and a call to it would fail when the game gets there.
Usage: gap_sweep.py <functions.json> <modded.xbe> <mod-allocations.json> [out.json] [--list]"""
import sys,json,struct,bisect,collections,capstone
f=sys.argv[1]; d=open(sys.argv[2],"rb").read(); A=json.load(open(sys.argv[3])); args=[a for a in sys.argv[4:] if not a.startswith("--")]; out=args[0] if args else f
md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
base=struct.unpack_from("<I",d,0x104)[0]; k,h=struct.unpack_from("<II",d,0x11c)
S=[struct.unpack_from("<5I",d,h-base+i*56)[1:5] for i in range(k)]
def at(va,n):
    for a,vs,raw,rs in S:
        if a<=va<a+rs: return d[raw+va-a:raw+min(rs,va-a+n)]
    return b""
fn=json.load(open(f)); end={int(x["start"],16):int(x["end"],16) for x in fn}; order=sorted(end)
regions=[(0x11000,0x4E3AE0)]+sorted((a["va"],a["va"]+a["size"]) for a in A if a["kind"]=="code")
BAD={"outsb","outsd","insb","insd","arpl","aas","daa","das","bound","aaa","aam","aad","les","lds","salc","ljmp","lcall","into","enter","hlt","iretd","iret","in","out","int1","int3","int","retf","sahf","lahf","cli","sti","xlatb","cmc","stc","std","cld","clc","wait","popal","pushal","popfd","pushfd","loopne","loope","jecxz","insw","outsw"}
PAD=(b"\x90",b"\xcc",b"\x8b\xff",b"\x8d\x49\x00",b"\x8d\x64\x24\x00",b"\x8d\xa4\x24\x00\x00\x00\x00",b"\x8d\x9b\x00\x00\x00\x00",b"\x8d\x40\x00",b"\x8b\xc0",b"\x8d\x80\x00\x00\x00\x00",b"\x8d\xb6\x00\x00\x00\x00",b"\x8d\xbf\x00\x00\x00\x00",b"\x8d\x76\x00",b"\x8d\x7f\x00")
# The mod's hooks save and restore everything (pushfd, pushal ... popal, popfd) and are reached through pointers worked
# out at run time: in the mod's own code those instructions are what a function starts with, not a sign of data
# (0x014DF2B3: push ecx; pushfd; pushal, the autosave hook, was passed over and a guess made five bytes into it).
HOOK={"popal","pushal","popfd","pushfd","cld","std","clc","stc","jecxz","sahf","lahf"}
def code_len(t,lim):
    """bytes of clean code at t: to a return or jump with no branch left open, or straight into the function at lim"""
    far=t; n_ins=0; mem=0
    for a,n,mn,op in md.disasm_lite(at(t,lim-t),t):
        if (mn in BAD and not (t>=0x4E3AE0 and mn in HOOK)) or mn.startswith(("f","rep")) and n_ins==0: return 0
        n_ins+=1
        if op.startswith("0x") and (mn[0]=="j" or mn=="call"):
            x=int(op,16)
            if mn!="call" and t<=x<lim: far=max(far,x)
            elif not (0x11000<=x<0x1677000): return 0
        if "ptr [0x" in op or ", 0x" in op: mem+=1
        if mn in("ret","jmp") and a+n>far: return a+n-t if n_ins>=2 or mn=="jmp" else 0
        if a+n==lim and lim in end: return a+n-t
    return 0
new=[]; gaps=0; left=collections.Counter()
for lo,hi in regions:
    i=bisect.bisect_left(order,lo); p=lo; reach=lo
    cover=[(s,end[s]) for s in order[i:bisect.bisect_left(order,hi)]]
    for s,e in cover+[(hi,hi)]:
        if s>p:
            gaps+=1; t=p; lim=s
            while t<lim:
                b=at(t,8); pad=next((x for x in PAD if b.startswith(x)),None)
                if pad: t+=len(pad); continue
                if b[:1]==b"\x00": t+=1; continue
                n=code_len(t,lim)
                if n and (t%4==0 or t==p or n>=16): new.append((t,t+n)); t+=n; continue
                nxt=min(lim,(t|15)+1 if lo<0x4E3AE0 else (t|3)+1); left[lo<0x4E3AE0]+=nxt-t; t=nxt
        p=max(p,e)
tpl=fn[0]
if "--list" in sys.argv:
    for s,e in new: print("%x-%x %d"%(s,e,e-s))
for s,e in new:
    fn.append(dict(tpl,start="0x%08X"%s,end="0x%08X"%e,size=e-s,name="sub_%08X"%s,section=".text" if s<0x4E3AE0 else ".AS",confidence=0.6,
        detection_method="gap_code",num_instructions=sum(1 for _ in md.disasm_lite(at(s,e-s),s)),has_prologue=False,calls_to=[],called_by=[]))
fn.sort(key=lambda x:int(x["start"],16)); json.dump(fn,open(out,"w"),indent=1)
print("gap sweep: gaps",gaps,"functions added",len(new),"bytes",sum(e-s for s,e in new),"| left uncovered: game",left[True],"mod",left[False])
