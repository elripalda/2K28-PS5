"""Fifth toolkit patch: a thread that lowers its own priority gives way to a ready thread of the priority it drops to."""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/kernel/kernel_bridge.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
a = "    prev = GetThreadPriority(host);\n    SetThreadPriority(host, want);\n"
assert s.count(a) == 1
s = s.replace(a, a + """#if defined(_WIN32)
    /* The console's scheduler looks for another ready thread at or above the
     * new priority when a running thread lowers its own; Windows only looks
     * above it, and starts the quantum afresh. A main loop that raises and
     * restores its priority once a frame then never reaches the end of a
     * quantum, and a loader thread of equal priority on the same core does not
     * run: ESPN NFL 2K5 waited for its first file for ever. */
    if (want < prev && GetThreadId(host) == GetCurrentThreadId())
        Sleep(0);
#endif
""")
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
