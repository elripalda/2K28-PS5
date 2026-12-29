"""Fourteenth toolkit patch (Windows): RECOMP_GUEST_CORE=N picks the host CPU the guest threads share, so test runs can go side by side."""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/kernel/kernel_bridge.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
a = """            mask = (proc & ((DWORD_PTR)1 << 2)) ? ((DWORD_PTR)1 << 2)
                                                : (proc & (~proc + 1));   /* lowest */
"""
assert s.count(a) == 1
s = s.replace(a, """            const char *c = getenv("RECOMP_GUEST_CORE");      /* another than 2 */
            DWORD_PTR want = (DWORD_PTR)1 << (c && *c ? atoi(c) & 63 : 2);
            mask = (proc & want) ? want : (proc & (~proc + 1));           /* lowest */
""")
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
