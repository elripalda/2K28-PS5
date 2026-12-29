"""Compare two XBEs. Prints addresses/sizes/hashes only."""
import struct, sys, hashlib
KEY = 0xA8FC57AB
KT = 0x5B6D40B6

def load(p):
    d = open(p, "rb").read()
    assert d[:4] == b"XBEH"
    u = lambda o: struct.unpack_from("<I", d, o)[0]
    base = u(0x104)
    x = dict(d=d, base=base, hsize=u(0x108), isize=u(0x10C), cert=u(0x118) - base,
             nsec=u(0x11C), secs=u(0x120) - base, flags=u(0x124), entry=u(0x128) ^ KEY,
             tls=u(0x12C), kt=u(0x158) ^ KT, stack=u(0x130), heapr=u(0x134), heapc=u(0x138))
    S = []
    for i in range(x["nsec"]):
        o = x["secs"] + i * 56
        fl, va, vs, ra, rs, na = struct.unpack_from("<6I", d, o)
        n = d[na - base:].split(b"\0", 1)[0][:32].decode("latin1")
        S.append(dict(name=n, fl=fl, va=va, vs=vs, ra=ra, rs=rs, data=d[ra:ra + rs]))
    x["S"] = S
    return x

def fl(f):
    return "".join(c if f & b else "-" for c, b in (("W", 1), ("P", 2), ("X", 4), ("I", 8), ("H", 16), ("T", 32)))

A, B = load(sys.argv[1]), load(sys.argv[2])
gap = 16
for t, x in (("original", A), ("modded", B)):
    print(f"## {t}: size {len(x['d'])} sha256 {hashlib.sha256(x['d']).hexdigest()}")
    print("  " + " ".join(f"{k}=0x{x[k]:X}" for k in ("base", "hsize", "isize", "flags", "entry", "tls", "kt", "stack", "heapr", "heapc", "nsec")))
    c = x["cert"]
    print("  title id %08X version %08X" % (struct.unpack_from("<I", x["d"], c + 8)[0], struct.unpack_from("<I", x["d"], c + 0xAC)[0]))
    for s in x["S"]:
        print(f"  {s['name']:12} va {s['va']:08X}-{s['va']+s['vs']:08X} vs {s['vs']:8X} raw {s['ra']:8X}+{s['rs']:8X} {fl(s['fl'])} {hashlib.sha256(s['data']).hexdigest()[:16]}")
    e = [s["name"] for s in x["S"] if s["va"] <= x["entry"] < s["va"] + s["vs"]]
    print("  entry in", e)

print("## per-section diff")
bv = {s["va"]: s for s in B["S"]}
av = {s["va"] for s in A["S"]}
for s in A["S"]:
    t = bv.get(s["va"])
    if not t:
        print("REMOVED/MOVED", s["name"], hex(s["va"])); continue
    m = [k for k in ("name", "fl", "vs", "rs") if s[k] != t[k]]
    p, q = s["data"], t["data"]
    n = max(len(p), len(q)); p = p.ljust(n, b"\0"); q = q.ljust(n, b"\0")
    idx = [i for i in range(n) if p[i] != q[i]] if p != q else []
    R = []
    for i in idx:
        if R and i - R[-1][1] < gap: R[-1][1] = i + 1
        else: R.append([i, i + 1])
    print(f"{s['name']:12} {fl(s['fl'])} changed bytes {len(idx):7} ranges {len(R):5} meta {[(k, hex(s[k]) if k!='name' else s[k], hex(t[k]) if k!='name' else t[k]) for k in m]}")
    if "-v" in sys.argv:
        for a, b in R: print(f"    {s['va']+a:08X}-{s['va']+b:08X} {b-a}")
for s in B["S"]:
    if s["va"] not in av:
        nz = sum(1 for c in s["data"] if c)
        print(f"ADDED {s['name']} va {s['va']:08X} vs {s['vs']:X} rs {s['rs']:X} {fl(s['fl'])} nonzero {nz}")
