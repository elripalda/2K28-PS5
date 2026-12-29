"""Lifter coverage of the mod's code, stray branch targets, and static writes into code.
usage: coverage.py <run dir> <allocations.json>   (addresses/sizes/counts only)"""
import json, sys, struct, bisect
from collections import Counter, defaultdict
import capstone
from capstone import x86 as X
run, allocp = sys.argv[1:3]
out = run + "/toolkit/tools/disasm/output/"
F = json.load(open(out + "functions.json"))
xr = json.load(open(out + "xrefs.json"))
A = sorted(json.load(open(allocp)), key=lambda a: a["va"])
d = open(run + "/toolkit/game_files/default.xbe", "rb").read()
u = lambda o: struct.unpack_from("<I", d, o)[0]
S = []
for i in range(u(0x11C)):
    fl, va, vs, ra, rs, na = struct.unpack_from("<6I", d, u(0x120) - 0x10000 + i * 56)
    S.append((va, vs, ra, rs, fl, d[na - 0x10000:].split(b"\0", 1)[0].decode()))
S.sort()
def sec(v):
    for s in S:
        if s[0] <= v < s[0] + s[1]: return s
av = [a["va"] for a in A]
def alloc(v):
    i = bisect.bisect_right(av, v) - 1
    return A[i] if i >= 0 and v < A[i]["va"] + A[i]["size"] else None
iv = sorted((int(f["start"], 16), int(f["end"], 16)) for f in F)
starts = {s for s, _ in iv}
# merged coverage
M = []
for s, e in iv:
    if M and s <= M[-1][1]: M[-1][1] = max(M[-1][1], e)
    else: M.append([s, e])
ms = [m[0] for m in M]
def covered(a, b):
    i = max(0, bisect.bisect_right(ms, a) - 1); t = 0
    while i < len(M) and M[i][0] < b:
        t += max(0, min(b, M[i][1]) - max(a, M[i][0])); i += 1
    return t
tot = defaultdict(lambda: [0, 0, 0]); low = []
for a in A:
    if a["va"] < 0x14BA000: continue
    c = covered(a["va"], a["va"] + a["size"]); t = tot[a["kind"]]; t[0] += 1; t[1] += a["size"]; t[2] += c
    if a["kind"] == "code": low.append((c / a["size"], a["owner"], a["va"], a["size"], c))
print("coverage by declared kind (allocs, bytes, bytes inside lifted functions):", dict(tot))
low.sort(); print("code allocations with zero coverage:", sum(1 for x in low if x[0] == 0), "of", len(low))
for x in low[:15]: print("   %.2f %-42s %08X size %6X covered %6X" % x)
kinds = Counter()
for s, e in iv:
    if s >= 0x14BA000:
        a = alloc(s); kinds[a["kind"] if a else "unallocated"] += 1
print("lifted functions in mod sections by declared kind:", dict(kinds))
# branches to places with no function covering them
bad = Counter(); ex = defaultdict(list)
for x in xr:
    if x["type"] in ("call", "jump"):
        t, f = int(x["to"], 16), int(x["from"], 16)
        if t in starts or covered(t, t + 1): continue
        s = sec(t); k = (x["type"], s[5] if s else "outside image", "from mod" if f >= 0x14BA000 else "from " + (sec(f)[5]))
        bad[k] += 1; ex[k].append((f, t))
print("direct call/jump targets not inside any function:", sum(bad.values()))
for k, n in bad.most_common(25): print("  ", n, k, ["%08X->%08X" % e for e in ex[k][:3]])
# static writes into code
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32); md.detail = True
W = defaultdict(list); seen = set(); wbinvd = 0
for s, e in iv:
    q = sec(s)
    if not q or not (s >= 0x14BA000 or q[5] in (".text", "XONLINE", ".rdata")): continue
    o = q[2] + s - q[0]
    for i in md.disasm(d[o:o + e - s], s):
        if i.address in seen: continue
        seen.add(i.address)
        for op in i.operands:
            if op.type == X.X86_OP_MEM and op.access & capstone.CS_AC_WRITE and i.mnemonic not in ("lea",):
                t = op.mem.disp & 0xFFFFFFFF
                if t < 0x11000: continue
                z = sec(t)
                if not z: continue
                a = alloc(t)
                kind = a["kind"] if a and t >= 0x14BA000 else None
                iscode = kind == "code" or (t < 0x14BA000 and z[5] in (".text", "XONLINE"))
                if iscode: W[(a["owner"] if kind else z[5])].append((i.address, t, bool(covered(t, t + 1)), t in seen))
print("static writes whose target lies in a code section/allocation:", sum(map(len, W.values())))
for k, v in sorted(W.items(), key=lambda z: -len(z[1]))[:40]:
    ins = [w for w in v if w[2]]
    print("  %-42s writes %4d distinct targets %4d; into lifted function bytes %d %s" % (k, len(v), len({w[1] for w in v}), len(ins), ["%08X->%08X" % w[:2] for w in (ins or v)[:3]]))
