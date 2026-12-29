"""Toolkit patch (diagnostic): RECOMP_PB_SKIP_PRIM=2,3 leaves out batches of those NV2A primitive types
(1 points, 2 lines, 3 line loop, 4 line strip, 5 triangles, 6 strip, 7 fan, 8 quads) to find which pass spoils a picture.
Usage: patch_skip_prim.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/kernel/nv2a_pb_exec.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
a = """                /* RECOMP_PB_SKIP_TEX=0xA,0xB: leave out batches that sample
"""
c = """                {
                    /* RECOMP_PB_SKIP_PRIM=2,3: leave out batches of those primitive types. */
                    static uint32_t skip_prim;
                    static int skip_set;
                    if (!skip_set) {
                        const char *e = getenv("RECOMP_PB_SKIP_PRIM");
                        skip_set = 1;
                        while (e && *e) {
                            char *end;
                            skip_prim |= 1u << (strtoul(e, &end, 0) & 31);
                            e = (*end == ',') ? end + 1 : "";
                        }
                    }
                    if (skip_prim & (1u << (s_gpu.prim & 31)))
                        n = 0;
                }
""" + a
assert s.count(a) == 1
p.write_bytes((s.replace(a, c).replace("\n", "\r\n") if crlf else s.replace(a, c)).encode("utf8"))
