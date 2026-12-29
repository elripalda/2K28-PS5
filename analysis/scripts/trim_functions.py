"""Drop functions the disassembler found in the mod's data, and cut those that run past their code block.
Usage: trim_functions.py <disasm-output-dir> <mod-allocations.json>. Keeps functions.json.orig."""
import sys, json, bisect, pathlib, shutil
d=pathlib.Path(sys.argv[1]); f=d/"functions.json"; o=d/"functions.json.orig"
if not o.exists(): shutil.copy(f,o)
fn=json.load(open(o)); A=json.load(open(sys.argv[2]))
rows=sorted((a["va"],a["va"]+a["size"],a["kind"]) for a in A); st=[r[0] for r in rows]
lo=min(st); keep=[]; drop=[]; cut=[]
for x in fn:
    s,e=int(x["start"],16),int(x["end"],16)
    if s<lo: keep.append(x); continue
    i=bisect.bisect_right(st,s)-1; a=rows[i]
    if s>=a[1] or a[2]!="code": drop.append((x["start"],a[2] if s<a[1] else "gap",len(x["called_by"]))); continue
    if e>a[1]:
        cut.append((x["start"],x["end"],hex(a[1]))); x=dict(x,end="0x%08X"%a[1],size=a[1]-s)
    keep.append(x)
json.dump(keep,open(f,"w"),indent=1)
print("kept",len(keep),"dropped",len(drop),"cut",len(cut)); print("dropped but called:",[r for r in drop if r[2]][:20]); print("cut:",cut[:30])

# Second part: `push imm32; ret` jumps from mod code land on addresses nothing else names.
import struct, capstone
xbe=open(sys.argv[3],"rb").read(); md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
base=struct.unpack_from("<I",xbe,0x104)[0]; n,h=struct.unpack_from("<II",xbe,0x11c)
S=[struct.unpack_from("<5I",xbe,h-base+i*56)[1:5] for i in range(n)]
def at(va,k):
    for a,vs,raw,rs in S:
        if a<=va<a+rs: return xbe[raw+va-a:raw+min(rs,va-a+k)]
    return b""
known={int(x["start"],16):x for x in keep}; order=sorted(known); want=set()
for s in order:
    if s<lo: continue
    prev=None
    for i in md.disasm(at(s,int(known[s]["end"],16)-s),s):
        if i.mnemonic=="ret" and not i.op_str and prev is not None and prev.mnemonic=="push" and prev.op_str.startswith("0x"):
            t=int(prev.op_str,16)
            if t not in known and at(t,1): want.add(t)
        prev=i
added=[]; odd=[]
for a in sys.argv[6:]: want|={int(x["start"],16) for x in json.load(open(a))}-set(known)   # extra entry points
sure={int(x["start"],16) for a in sys.argv[6:] for x in json.load(open(a)) if x.get("sure")}   # checked by hand: a function of its own wherever it lies
retail=json.load(open(sys.argv[4])); rx=open(sys.argv[5],"rb").read()
rb=struct.unpack_from("<I",rx,0x104)[0]; rn,rh=struct.unpack_from("<II",rx,0x11c)
RS=[struct.unpack_from("<5I",rx,rh-rb+i*56)[1:5] for i in range(rn)]
def rat(va,k):
    for a,vs,raw,rs in RS:
        if a<=va<a+rs: return rx[raw+va-a:raw+min(rs,va-a+k)]
    return b""
for t in sorted(want):
    # the smallest known function that holds t on an instruction boundary
    owner=None
    for s in order[max(0,bisect.bisect_right(order,t)-40):bisect.bisect_right(order,t)]:
        e=int(known[s]["end"],16)
        if s<=t<e and any(i.address==t for i in md.disasm(at(s,e-s),s)): owner=known[s]
    if owner is None:
        # The mod's own jmp hides what follows it; the unmodified game still has the function whole.
        for x in retail:
            a,e=int(x["start"],16),int(x["end"],16)
            if a<=t<e and any(i.address==t for i in md.disasm(rat(a,e-a),a)): owner=x
    if owner is None and (t in sure or t%16==0) and (t in sure or at(t-2,2) in(b"\x90\x90",b"\xcc\xcc") or (len(at(t-8,8))==8 and all(t-0x4000<w<t for w in struct.unpack("<2I",at(t-8,8))))):
        # clear padding or a jump table in front: a function of its own, as long as its branches reach
        far=t; n=0
        for a,z,m,op in md.disasm_lite(at(t,0x3000),t):
            if m[0]=="j" and m!="jmp" and op.startswith("0x") and t<=int(op,16)<t+0x3000: far=max(far,int(op,16))
            if m in("ret","jmp") and a+z>far: n=a+z; break
        if n: owner=dict(keep[0],section=".text" if t<0x4E3AE0 else ".AS",end="0x%08X"%n)
    if owner is None: odd.append(hex(t)); continue
    e=int(owner["end"],16)
    added.append(dict(owner,start="0x%08X"%t,end="0x%08X"%e,size=e-t,name="sub_%08X"%t,detection_method="push_ret_target",
                      has_prologue=False,calls_to=[],called_by=[]))
keep=sorted(keep+added,key=lambda x:int(x["start"],16))
json.dump(keep,open(f,"w"),indent=1)
print("extra entry points added",len(added),"not on a known boundary:",odd)
