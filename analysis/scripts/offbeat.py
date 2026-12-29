"""Branches whose target is inside their own function but between two decoded instructions: data sits in the code there.
Usage: offbeat.py <functions.json> <xbe>   (addresses only)"""
import sys,json,struct,capstone,collections
F=json.load(open(sys.argv[1])); d=open(sys.argv[2],"rb").read(); md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
base=struct.unpack_from("<I",d,0x104)[0]; k,h=struct.unpack_from("<II",d,0x11c); S=[struct.unpack_from("<5I",d,h-base+i*56)[1:5] for i in range(k)]
def at(va,n):
    for a,vs,raw,rs in S:
        if a<=va<a+rs: return d[raw+va-a:raw+min(rs,va-a+n)]
    return b""
hit=collections.defaultdict(set)
for f in F:
    s,e=int(f["start"],16),int(f["end"],16); b=set(); t=[]; end=s
    for a,n,m,op in md.disasm_lite(at(s,e-s),s):
        b.add(a); end=a+n
        if m[0]=="j" and op.startswith("0x"): t.append((int(op,16),a,m))
    for x,a,m in t:
        if s<=x<e and x not in b: hit[x].add((a,m,s))
print(len(hit),"targets"); 
for x in sorted(hit): print(hex(x),sorted((hex(a),m,hex(s)) for a,m,s in hit[x])[:2])
