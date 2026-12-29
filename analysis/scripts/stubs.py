"""Classify unresolved stubs of a lift. usage: run alloc.json"""
import re, sys, json, bisect, struct
from collections import Counter, defaultdict
run, ap = sys.argv[1:3]
o = run + "/toolkit/tools/disasm/output/"
T = sorted({int(x, 16) for x in re.findall(r"void sub_([0-9A-Fa-f]{8})\w*\(void\)", open(run + "/gen/recomp_stubs_unresolved.c").read())})
F = sorted(json.load(open(o + "functions.json")), key=lambda f: int(f["start"], 16)); st = [int(f["start"], 16) for f in F]
A = sorted((a for a in json.load(open(ap)) if a["va"] >= 0x14BA000), key=lambda a: a["va"]) if ap != "-" else []; av = [a["va"] for a in A]
d = open(run + "/toolkit/game_files/default.xbe", "rb").read(); u = lambda p: struct.unpack_from("<I", d, p)[0]
S = [struct.unpack_from("<6I", d, u(0x120) - 0x10000 + i * 56) for i in range(u(0x11C))]
def sec(v): return next((d[s[5] - 0x10000:].split(b"\0", 1)[0].decode() for s in S if s[1] <= v < s[1] + s[2]), "outside image")
def al(v):
    i = bisect.bisect_right(av, v) - 1
    return A[i] if i >= 0 and v < av[i] + A[i]["size"] else None
def fn(v):
    i = bisect.bisect_right(st, v) - 1
    return F[i] if i >= 0 and v < int(F[i]["end"], 16) else None
src = defaultdict(list)
for x in json.load(open(o + "xrefs.json")):
    if x["type"] in ("call", "jump", "cond_jump"): src[int(x["to"], 16)].append(int(x["from"], 16))
C = Counter(); mod = []
for t in T:
    s = sec(t); a = al(t)
    k = "outside image" if s == "outside image" else ("interior of a lifted function" if fn(t) else "not in any function")
    ko = (a["kind"] if a else "unallocated") if t >= 0x14BA000 and s != "outside image" else s
    C[k, ko] += 1
    if any(f < 0x420114 for f in src[t]) and a and a["kind"] == "code": mod.append((t, a["owner"], [f for f in src[t] if f < 0x420114][0]))
print(run, "stubs", len(T))
for k, n in C.most_common(): print("  ", n, k)
print("  hooks from retail .text into mod code that end in a stub:", len(mod))
for t, w, f in mod[:60]: print("     %08X -> %08X %s" % (f, t, w))
json.dump(["%08X" % t for t in T], open(run + "/stub-targets.json", "w"))
