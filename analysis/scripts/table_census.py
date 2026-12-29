"""Jump tables whose entries leave the function that jumps through them. Usage: table_census.py <functions.json> <xbe>"""
import sys,json,struct,capstone
F=json.load(open(sys.argv[1])); d=open(sys.argv[2],"rb").read(); base=struct.unpack_from("<I",d,0x104)[0]; k,h=struct.unpack_from("<II",d,0x11c)
S=[struct.unpack_from("<5I",d,h-base+i*56) for i in range(k)]
def off(va):
    for f,a,vs,raw,rs in S:
        if a<=va<a+rs: return raw+va-a
code=lambda v:any(f&4 and a<=v<a+vs for f,a,vs,raw,rs in S)
starts={int(f["start"],16) for f in F}; md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32); T={}
for f in F:
    s,e=int(f["start"],16),int(f["end"],16); o=off(s)
    if o is None: continue
    bound=None; c=d[o:o+e-s]; p=0
    if b"\xff\x24" not in c: continue
    for a,n,m,op in md.disasm_lite(c,s):
        if m=="cmp": 
            t=op.split(", ")[-1]; bound=int(t,16) if t.startswith("0x") else int(t) if t.isdigit() else None
        elif m=="jmp" and "*4 + 0x" in op and op.startswith("dword ptr [e") and bound is not None:
            T.setdefault((a,int(op.split("+ ")[1][:-1],16),bound),[]).append((s,e))
R=[]; unknown=set()
for (a,t,b),fs in sorted(T.items()):
    o=off(t)
    if o is None or b>512: continue
    v=[x for x in struct.unpack_from("<%dI"%(b+1),d,o)]
    if not all(map(code,v)): continue
    for s,e in fs:
        out=[x for x in v if not s<=x<e]; miss={x for x in out if x not in starts}
        if out: R.append((s,a,len(v),len(out),len(miss))); unknown|=miss
print("bounded tables",len(T),"uses that leave the function",len(R),"entries with no function",len(unknown))
for r in R[:40]: print("fn %x jmp %x entries %d outside %d unknown %d"%r)
print(sorted(map(hex,unknown))[:60])
