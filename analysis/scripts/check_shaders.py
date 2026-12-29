"""Compile every shader a run printed (RECOMP_COMBINER_DUMP, RECOMP_VSH_DUMP) with glslang, the compiler inside the PS5
program. Run in Ubuntu: . ~/ps5/host/env.sh; python3 check_shaders.py <log> [more logs]. Prints what fails."""
import sys, re, os, subprocess, tempfile, concurrent.futures as cf
seen = {}
for p in sys.argv[1:]:
    s = open(p, errors="replace").read()
    for kind, pat in (("frag", r"\[COMBINER\] new shader[^\n]*\n(.*?)\n\[COMBINER\] end"), ("vert", r"\[VSHADER\] \w+\n(.*?)\n\[VSHADER\] end")):
        for m in re.finditer(pat, s, re.S):
            # lines other threads logged in between are dropped
            body = "\n".join(l for l in m.group(1).split("\n") if not re.match(r"\s*\[[A-Z0-9_-]+\]|\s+\[|  \w+\(", l) and not re.match(r"^\[", l))
            seen.setdefault((kind, body), len(seen))
d = tempfile.mkdtemp()
def one(it):
    (kind, body), n = it
    f = os.path.join(d, "%d.%s" % (n, kind)); open(f, "w").write(body)
    r = subprocess.run(["glslangValidator", "-D", "-V", "-S", kind, "-e", "main", "--auto-map-bindings", "--auto-map-locations", "-o", f + ".spv", f], capture_output=True, text=True)
    return kind, n, r.returncode, (r.stdout + r.stderr), body
bad = 0; count = {"frag": 0, "vert": 0}
with cf.ThreadPoolExecutor(12) as ex:
    for kind, n, rc, out, body in ex.map(one, seen.items()):
        count[kind] += 1
        if rc:
            bad += 1
            if bad <= 3:
                print("FAILED", kind, n, "\n".join([l for l in out.split("\n") if "ERROR" in l][:3])); open("/tmp/bad.%d.%s" % (bad, kind), "w").write(body)
print("%d pixel and %d vertex shaders, %d failed" % (count["frag"], count["vert"], bad))
