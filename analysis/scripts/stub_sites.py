"""List call/jump targets the lift stubbed that lie inside a detected function.
Usage: stub_sites.py   (addresses only)"""
import re,glob,json,bisect,collections
F=json.load(open("lift/modded-v2/toolkit/tools/disasm/output/functions.json"))
A=json.load(open("analysis/mod-allocations.json"))
iv=sorted((int(f["start"],16),int(f["end"],16),f.get("detection_method")) for f in F)
S=[x[0] for x in iv]
stub={}; ref=collections.defaultdict(set)
for p in glob.glob("port/src/recomp/gen/*.c"):
    cur=None
    for l in open(p,encoding="utf8",errors="replace"):
        m=re.match(r"void sub_([0-9A-F]{8})\(void\)(.*)",l)
        if m:
            if "not detected" in m[2]: stub[int(m[1],16)]=1; cur=None
            elif ";" not in m[2]: cur=int(m[1],16)
        elif cur:
            for t in re.findall(r"sub_([0-9A-F]{8})\(\); return; \}? ?/\* j",l): ref[int(t,16)].add((cur,"jump"))
            for t in re.findall(r"RECOMP_ABI_CALL\(0x[0-9A-F]+u, sub_([0-9A-F]{8})\)",l): ref[int(t,16)].add((cur,"call"))
def owner(v):
    return [(x["owner"],x["kind"]) for x in A if x["va"]<=v<x["va"]+x["size"]]
n=collections.Counter()
for t in sorted(stub):
    i=bisect.bisect_right(S,t)-1; ins=i>=0 and iv[i][0]<t<iv[i][1]
    kinds={k for _,k in ref[t]}; near=any(abs(c-t)<0x4000 for c,_ in ref[t])
    n[(ins,tuple(sorted(kinds)),near)]+=1
    if near and "jump" in kinds: print(hex(t),"in",hex(iv[i][0]) if ins else "-",hex(iv[i][1]),iv[i][2],"from",[(hex(c),k) for c,k in sorted(ref[t])][:4],owner(t)[:1])
print(len(stub)); [print(v,k) for k,v in n.most_common()]
