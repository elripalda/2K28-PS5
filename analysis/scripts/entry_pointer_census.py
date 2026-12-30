"""Entries of the mod's code that only a pointer names. Every aligned word of every section, and every push/mov
immediate of every function, that points into one of the mod's code blocks where no function starts; kept when the
bytes before it end something (a return, a jump, padding) and the bytes there decode as code. The lines to read are
the ones whose owner is a guess of the gap sweep's (gap_code) or nobody: the player card's handler, 0x015EF418,
was one, two bytes into such a guess. Words that are text or numbers show up too; read the bytes.
Usage: entry_pointer_census.py <functions.json> [seeds-out.json]"""
import json, struct, bisect, collections, capstone, sys
d = open("analysis/modded.xbe", "rb").read(); base = struct.unpack_from("<I", d, 0x104)[0]; k, h = struct.unpack_from("<II", d, 0x11c)
S = [struct.unpack_from("<5I", d, h - base + i * 56)[1:5] for i in range(k)]
def at(va, n):
    for a, vs, raw, rs in S:
        if a <= va < a + rs: return d[raw + va - a: raw + min(rs, va - a + n)]
    return b""
A = json.load(open("analysis/mod-allocations.json"))
C = sorted((a["va"], a["va"] + a["size"]) for a in A if a["kind"] == "code"); cs = [c[0] for c in C]
def modcode(t):
    i = bisect.bisect_right(cs, t) - 1; return i >= 0 and t < C[i][1]
F = json.load(open(sys.argv[1])); fn = {int(f["start"], 16): f for f in F}; order = sorted(fn)
def owner(t):
    i = bisect.bisect_right(order, t) - 1
    return order[i] if i >= 0 and t < int(fn[order[i]]["end"], 16) else None
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
def entry_kind(v):
    b = at(v, 16)
    if b[:3] in (b"\x55\x89\xe5", b"\x55\x8b\xec"): return "push ebp; mov ebp, esp"
    if b[:8] == b"\x57\x8d\x7c\x24\x08\x83\xe4\xf0": return "realign (edi)"
    if b[:7] == b"\x8d\x4c\x24\x04\x83\xe4\xf0": return "realign (ecx)"
    if b[:1] in (b"\x53", b"\x56", b"\x57", b"\x55") and b[1:2] in (b"\x53", b"\x56", b"\x57", b"\x83", b"\x8b", b"\x89", b"\x81"): return "push reg ..."
    if b[:2] == b"\x83\xec" or b[:2] == b"\x81\xec": return "sub esp"
    return None
def ends_before(v):
    b = at(v - 8, 8)
    if len(b) < 8: return None
    if b[7] == 0xC3: return "ret"
    if b[5] == 0xC2 and b[7] == 0: return "ret n"
    if b[7] in (0x90, 0xCC): return "padding"
    if b[6:8] in (b"\xff\xe0", b"\xff\xe1", b"\xff\xe2") or b[3] == 0xE9 or b[6] == 0xEB: return "jmp"
    if b[5:8] == b"\x8d\x76\x00" or b[4:8] == b"\x8d\x74\x26\x00" or b[2:8] == b"\x8d\xb6\x00\x00\x00\x00" or b[1:8] == b"\x8d\xb4\x26\x00\x00\x00\x00" or b[1:8] == b"\x8d\xbc\x27\x00\x00\x00\x00" or b[6:8] == b"\x89\xf6": return "padding"
    return None
def decodes(v, n=24):
    c = 0
    for i in md.disasm(at(v, 96), v):
        c += 1
        if i.mnemonic in ("ret", "jmp") or c >= n: return True
        if i.mnemonic in ("int3", "hlt", "outsb", "outsd", "insb", "insd", "arpl", "aas", "daa", "das", "bound", "aaa", "into", "iretd", "in", "out", "les", "lds", "ljmp", "lcall", "salc"): return False
    return False
rows = collections.defaultdict(set)
for a, vs, raw, rs in S:
    for o in range(raw + (-a) % 4, raw + rs - 3, 4):
        v = struct.unpack_from("<I", d, o)[0]
        if v in fn or not modcode(v): continue
        rows[v].add(a + o - raw)
from capstone import x86 as X
mdd = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32); mdd.detail = True
for s0 in order:
    e0 = int(fn[s0]["end"], 16)
    for i in mdd.disasm(at(s0, e0 - s0), s0):
        if i.mnemonic in ("push", "mov") and i.operands and i.operands[-1].type == X.X86_OP_IMM:
            v = i.operands[-1].imm & 0xffffffff
            if v not in fn and modcode(v): rows[v].add(i.address)
c = collections.Counter(); out = []
for v, src in sorted(rows.items()):
    ek = entry_kind(v) or ('other: ' + at(v,6).hex())
    eb = ends_before(v)
    if not eb or not decodes(v): c["no clean boundary/decode"] += 1; continue
    if at(v,4) in (b"\0\0\0\0",) or at(v,1) in (b"\0",): continue
    o = owner(v); m = fn[o].get("detection_method", "?") if o is not None else "none"
    c["%s | owner %s" % (ek, m)] += 1; out.append((v, ek, eb, o, m, sorted(src)))
for kk, n in c.most_common(): print("%5d  %s" % (n, kk))
print(len(out), "candidates")
for v, ek, eb, o, m, src in out: print("  %08X  %-24s after %-8s owner %s %-16s <- %s" % (v, ek, eb, "%08X" % o if o is not None else "--------", m, " ".join("%08X" % s for s in src[:3])))
json.dump([{"start": "0x%08X" % v, "note": "pointer in the mod's data (%s, after %s)" % (ek, eb)} for v, ek, eb, o, m, src in out], open(sys.argv[2], "w"), indent=1) if len(sys.argv) > 2 else None
