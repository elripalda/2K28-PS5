"""prof.py PROF_FILE PROGRAM [FRAMES] -- names the samples LX_PROF wrote: per thread, the busiest functions (self) and the
busiest callers into code outside the program. With FRAMES (pictures drawn while sampling), also ms per picture."""
import sys, struct, subprocess, bisect, collections
d = open(sys.argv[1], "rb").read(); base = struct.unpack_from("<Q", d)[0]; n = (len(d) - 8) // 24
frames = float(sys.argv[3]) if len(sys.argv) > 3 else 0
sym = []
for l in subprocess.run(["nm", "-n", "--defined-only", sys.argv[2]], capture_output=True, text=True).stdout.splitlines():
    p = l.split()
    if len(p) == 3 and p[1] in "tTwW": sym.append((int(p[0], 16), p[2]))
addr = [a for a, _ in sym]; end = sym[-1][0] + 0x100000
def name(a):
    a -= base
    if a < 0 or a >= end: return None
    i = bisect.bisect_right(addr, a) - 1
    return sym[i][1] if i >= 0 else None
th = collections.defaultdict(lambda: [0, collections.Counter(), collections.Counter()])
for i in range(n):
    pc, ca, tid = struct.unpack_from("<QQI", d, 8 + 24 * i); t = th[tid]; t[0] += 1
    s = name(pc)
    if s: t[1][s] += 1
    else: t[2][name(ca) or "?"] += 1; t[1]["(outside: driver, libc, kernel)"] += 1
print(f"{n} samples of 1 ms" + (f", {frames:.0f} pictures" if frames else ""))
for tid, (c, self_, out) in sorted(th.items(), key=lambda x: -x[1][0]):
    if c < n / 200: continue
    print(f"\n== thread {tid}: {c} ms" + (f" = {c / frames:.2f} ms a picture" if frames else ""))
    for s, k in self_.most_common(22): print(f"  {100 * k / c:5.1f}%  {s}")
    if out:
        print("  outside, by the function that called out:")
        for s, k in out.most_common(8): print(f"    {100 * k / c:5.1f}%  {s}")
