"""Read one root file from an XDVDFS image (read-only). usage: iso name out"""
import struct, sys, hashlib
MAGIC = b"MICROSOFT*XBOX*MEDIA"
iso, name, out = sys.argv[1:4]
with open(iso, "rb") as f:
    for base in (0, 0x18300000, 0xFD90000, 0x2080000, 0x89D80000):
        f.seek(base + 0x10000)
        vd = f.read(0x800)
        if vd[:20] == MAGIC and vd[0x7EC:0x800] == MAGIC:
            break
    else:
        sys.exit("no XDVDFS volume found")
    sec, size = struct.unpack_from("<II", vd, 20)
    f.seek(base + sec * 0x800)
    d = f.read(size)
    print(f"volume base 0x{base:X}, root dir sector {sec} size {size}")
    found, seen, stack = None, set(), [0]
    while stack:
        o = stack.pop()
        if o in seen or o + 14 > len(d):
            continue
        seen.add(o)
        l, r, s, n, attr, ln = struct.unpack_from("<HHIIBB", d, o)
        if l == 0xFFFF:
            continue
        nm = d[o + 14:o + 14 + ln].decode("latin1")
        print(f"  {nm:32} sector {s:8} size {n:12} attr {attr:02X}")
        if nm.lower() == name.lower():
            found = (s, n)
        for c in (l, r):
            if c:
                stack.append(c * 4)
    if not found:
        sys.exit("file not found")
    f.seek(base + found[0] * 0x800)
    data = f.read(found[1])
assert len(data) == found[1]
with open(out, "xb") as g:
    g.write(data)
print("sha256", hashlib.sha256(data).hexdigest(), "size", len(data))
