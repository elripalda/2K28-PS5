"""Twelfth toolkit patch: the title's main thread (first PsCreateSystemThread[Ex]) also starts at call depth 0.
Without it no kernel call of the main thread was an outermost one, so it never reached a scheduling or suspension point."""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/kernel/kernel_bridge.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
a = "                g_esp -= 4; BRIDGE_MEM32(g_esp) = 0;\n                fn();\n                g_esp += 12;\n"
assert s.count(a) == 2, s.count(a)
s = s.replace(a, "                g_esp -= 4; BRIDGE_MEM32(g_esp) = 0;\n                {\n                    int depth = dispatch_depth_swap(0);\n                    fn();\n                    dispatch_depth_swap(depth);\n                }\n                g_esp += 12;\n")
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
