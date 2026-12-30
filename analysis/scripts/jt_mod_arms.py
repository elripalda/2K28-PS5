"""Arms of the game's own jump tables that the mod pointed at its code: is there a function at each? Also the arm after
them that is back in the game's code. Usage: jt_mod_arms.py GEN_DIR functions.json"""
import sys, re, glob, os, json, struct
d = open("analysis/modded.xbe", "rb").read(); base = struct.unpack_from("<I", d, 0x104)[0]; k, h = struct.unpack_from("<II", d, 0x11c)
S = [struct.unpack_from("<5I", d, h - base + i * 56)[1:5] for i in range(k)]
def at(va, n):
    for a, vs, raw, rs in S:
        if a <= va < a + rs: return d[raw + va - a: raw + va - a + n]
    return b""
starts = {int(f["start"], 16) for f in json.load(open(sys.argv[2]))}
pat = re.compile(r"uint32_t _jt = MEM32\((.*?)\); /\* switch: (\d+) entries")
bases = {}
for f in sorted(glob.glob(os.path.join(sys.argv[1], "recomp_0*.c"))):
    fn = None
    for s in open(f, encoding="latin-1"):
        if s.startswith("void sub_"): fn = s[5:17]
        m = pat.search(s)
        if m:
            t = re.search(r"(0x[0-9A-Fa-f]+)\s*$", m.group(1))
            if t: bases.setdefault(int(t.group(1), 16), (fn, int(m.group(2))))
n = 0
for T, (fn, cnt) in sorted(bases.items()):
    if T >= 0x4E3AE0: continue
    arms = []
    for o in range(256):
        b = at(T + 4 * o, 4)
        if len(b) < 4: break
        v = struct.unpack("<I", b)[0]
        if not (0x11000 <= v < 0x4E3AE0 or 0x14BA000 <= v < 0x1680000) or (o and T + 4 * o in bases): break
        arms.append(v)
    if any(v >= 0x14BA000 for v in arms):
        n += 1
        print("%s table %08X: %d arms, lifter took %d; %s" % (fn, T, len(arms), cnt, " ".join(("%08X" % v) + ("" if v in starts else "(NO FUNCTION)") for v in arms[cnt:])))
print(n, "of the game's tables have arms in the mod's code")
