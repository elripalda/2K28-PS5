"""push imm; (label) ret left as written in the lifted C: census_pushret.py GEN_DIR"""
import sys, re, glob, os
gen = sys.argv[1]; hits = []
push = re.compile(r"^\s*PUSH32\(esp, (0x[0-9A-Fa-f]+)\);")
for f in sorted(glob.glob(os.path.join(gen, "recomp_0*.c"))):
    L = open(f, encoding="latin-1").read().split("\n"); fn = None
    for i, s in enumerate(L):
        if s.startswith("void sub_"): fn = s[5:17]
        m = push.match(s)
        if not m: continue
        j = i + 1; lab = None
        while j < len(L) and (not L[j].strip() or L[j].startswith("loc_")):
            if L[j].startswith("loc_"): lab = L[j][:12]
            j += 1
        if j + 1 < len(L) and "RECOMP_RET_NOTE" in L[j] and "/* ret */" in L[j + 1] and "esp += 4;" in L[j + 1]:
            hits.append((fn, m.group(1), lab, os.path.basename(f), i + 1))
for h in hits: print(*h)
print(len(hits), "sites")
