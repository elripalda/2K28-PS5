"""Toolkit patch: nv2a_pb_request_dump_frames(n) -- the host asks for a per-batch dump of the next n frames at run
time (the port does it when a file named "burst" appears in its capture folder), so a screen reached by hand can be
dumped without knowing its frame number. Usage: patch_dump_trigger.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/kernel/nv2a_pb_exec.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
a = """    return s_dump_requested && flip == s_dump_requested;
}
"""
c = """    return s_dump_requested && flip >= s_dump_requested && flip - s_dump_requested < s_dump_frames;
}

void nv2a_pb_request_dump_frames(unsigned n)
{
    if (!n) return;
    s_dump_frames = n;
    s_dump_requested = s_gpu.flips + 1;
    fprintf(stderr, "  [BATCH] dumping %u flips from %u\\n", s_dump_frames, s_dump_requested);
}
"""
assert s.count(a) == 1
s = s.replace(a, c)
a = "static int batch_dump_flip(uint32_t flip)\n{"
assert s.count(a) == 1
s = s.replace(a, "static uint32_t s_dump_frames = 1;\n" + a)
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
