"""Toolkit patch (nv2a_pgraph_d3d11.c): the anisotropic filter's level can be set by the host program.
It was read from RECOMP_ANISO the first time a mip-mapped texture was bound. A launcher that lets the player choose
calls pgraph_d3d11_set_aniso(1, 4, 8 or 16) before the title draws; without a call the variable still decides (8).
Usage: patch_aniso_setting.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/nv2a/nv2a_pgraph_d3d11.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
def one(a, c):
    global s
    assert s.count(a) == 1, (s.count(a), a[:80]); s = s.replace(a, c)
one("""        static int aniso = -1;
        if (aniso < 0) {
            const char *e = getenv("RECOMP_ANISO");
            aniso = e && *e ? atoi(e) : 8;
        }
""", """        int aniso = s_aniso;
        if (aniso < 0) {
            const char *e = getenv("RECOMP_ANISO");
            aniso = s_aniso = e && *e ? atoi(e) : 8;
        }
""")
a = "/* Which texture stage the next set_texture_ready / set_texture_address"
assert s.count(a) == 1
i = s.rindex("\nstatic ", 0, s.index("        int aniso = s_aniso;"))    # the function this is in
j = s.rindex("\n", 0, i) + 1
k = s.rindex("\n/*", 0, i) if s.rindex("\n/*", 0, i) > s.rindex("\n}\n", 0, i) else i
s = s[:k] + "\n/* [aniso setting] The anisotropic level: -1 until RECOMP_ANISO is read or the host sets it. */\nstatic int s_aniso = -1;\nvoid pgraph_d3d11_set_aniso(int level) { s_aniso = level < 1 ? 1 : level > 16 ? 16 : level; }\n" + s[k:]
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
print("patched")
