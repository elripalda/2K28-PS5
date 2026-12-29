"""Absolute-address writes (no base/index register) into code; classifies each target. usage: run alloc.json"""
import json, sys, struct, bisect
from collections import defaultdict, Counter
import capstone
from capstone import x86 as X
run, ap = sys.argv[1:3]; o = run + "/toolkit/tools/disasm/output/"
F = sorted(json.load(open(o + "functions.json")), key=lambda f: int(f["start"], 16)); st = [int(f["start"], 16) for f in F]
A = sorted((a for a in json.load(open(ap)) if a["va"] >= 0x14BA000), key=lambda a: a["va"]); av = [a["va"] for a in A]
rd = Counter(int(x["to"], 16) for x in json.load(open(o + "xrefs.json")) if x["type"] in ("data_read", "data_imm"))
d = open(run + "/toolkit/game_files/default.xbe", "rb").read(); u = lambda p: struct.unpack_from("<I", d, p)[0]
S = [struct.unpack_from("<6I", d, u(0x120) - 0x10000 + i * 56) for i in range(u(0x11C))]
off = lambda v: next((s[3] + v - s[1] for s in S if s[1] <= v < s[1] + s[4]), None)
def alloc(v):
    i = bisect.bisect_right(av, v) - 1
    return A[i] if i >= 0 and v < av[i] + A[i]["size"] else None
def func(v):
    i = bisect.bisect_right(st, v) - 1
    return F[i] if i >= 0 and v < int(F[i]["end"], 16) else None
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32); md.detail = True
seen = set(); R = defaultdict(set)
for f in F:
    s, e = int(f["start"], 16), int(f["end"], 16); p = off(s)
    if p is None: continue
    for i in md.disasm(d[p:p + e - s], s):
        if i.address in seen: continue
        seen.add(i.address)
        for op in i.operands:
            if op.type == X.X86_OP_MEM and not op.mem.base and not op.mem.index and not op.mem.segment and op.access & capstone.CS_AC_WRITE:
                t = op.mem.disp & 0xFFFFFFFF; a = alloc(t)
                if (a and a["kind"] in ("code", "read_only")) or 0x11000 <= t < 0x420114 or 0x499D20 <= t < 0x4D6F1C:
                    R[a["owner"] if a else ".text/XONLINE"].add((i.address, t))
for k, v in R.items():
    T = {t for _, t in v}; hit = defaultdict(set)
    for t in T:
        g = func(t)
        if g: hit[g["start"]].add(t)
    p = [d[off(t)] for t in T if off(t) is not None]
    print(f"{k}: {len(v)} writes, {len(T)} targets {min(T):08X}-{max(T):08X}; initial byte zero at {p.count(0)}/{len(p)}; read elsewhere {sum(1 for t in T if rd[t])}")
    for g, ts in sorted(hit.items()):
        q = func(int(g, 16)); print(f"    in lifted {g}-{q['end']} by {q['detection_method']} conf {q['confidence']} callers {len(q['called_by'])} targets {len(ts)}")
