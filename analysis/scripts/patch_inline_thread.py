"""Tenth toolkit patch: a guest thread run inside PsCreateSystemThreadEx starts at call depth 0, so it reaches the scheduling points."""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/kernel/kernel_bridge.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
for a, c in (("static void bridge_run_thread_inline(recomp_func_t fn, uint32_t ctx1,\n", """/* The title's main thread runs inside the kernel call that created it, but its
 * own code is not nested in one. */
static int dispatch_depth_swap(int depth);

static void bridge_run_thread_inline(recomp_func_t fn, uint32_t ctx1,
"""),
("    g_seh_ebp = g_esp;\n    fn();\n    g_esp += 12;\n", "    g_seh_ebp = g_esp;\n    {\n        int depth = dispatch_depth_swap(0);\n        fn();\n        dispatch_depth_swap(depth);\n    }\n    g_esp += 12;\n"),
("static RECOMP_TLS int t_dispatch_depth;\n", "static RECOMP_TLS int t_dispatch_depth;\n\nstatic int dispatch_depth_swap(int depth)\n{\n    int old = t_dispatch_depth;\n    t_dispatch_depth = depth;\n    return old;\n}\n")):
    assert s.count(a) == 1, a[:60]; s = s.replace(a, c)
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
