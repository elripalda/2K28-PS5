"""Toolkit patch (diagnostic): RECOMP_VSH_DUMP=<n> prints the first n vertex programs' HLSL, as RECOMP_COMBINER_DUMP does
for pixel shaders, so they can be compiled by another compiler (check_shaders.py). Usage: patch_vsh_dump.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/nv2a/nv2a_pgraph_d3d11.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
a = """        } else {
            r = d3d8_Nv2aProgramDraw(hash, hlsl, used,"""
assert s.count(a) == 1
s = s.replace(a, """        } else {
            {
                static int left = -1;
                if (left < 0) {
                    const char *env = getenv("RECOMP_VSH_DUMP");
                    left = env ? atoi(env) : 0;
                }
                if (left > 0) {
                    left--;
                    fprintf(stderr, "[VSHADER] %08X\\n%s\\n[VSHADER] end\\n", hash, hlsl);
                }
            }
            r = d3d8_Nv2aProgramDraw(hash, hlsl, used,""")
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
