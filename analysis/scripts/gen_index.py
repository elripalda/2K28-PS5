"""Fingerprint every function in a folder of generated C, or compare two fingerprints.
Usage: gen_index.py <gen folder> <out.json>   |   gen_index.py --diff <a.json> <b.json>"""
import sys,glob,hashlib,json,re
if sys.argv[1]=="--diff":
    a,b=[json.load(open(p)) for p in sys.argv[2:4]]
    ch=sorted(k for k in a if k in b and a[k]!=b[k]); print("functions",len(a),"->",len(b),"| gone",len(set(a)-set(b)),"new",len(set(b)-set(a)),"changed",len(ch)); print("changed:",ch[:60]); print("new:",sorted(set(b)-set(a))[:40])
else:
    out={}
    for p in sorted(glob.glob(sys.argv[1]+"/recomp_0*.c")):
        name=None; h=None
        for l in open(p,encoding="utf8"):
            m=re.match(r"void (sub_[0-9A-Fa-f_a-z]+)\(void\)$",l.rstrip())
            if m: name=m[1]; h=hashlib.sha1()
            if name: h.update(l.encode())
            if name and l.startswith("}"): out[name]=h.hexdigest(); name=None
    json.dump(out,open(sys.argv[2],"w")); print(len(out),"functions")
