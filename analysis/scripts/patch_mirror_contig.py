"""Toolkit patch: no RAM mirror over the contiguous window at 0x80000000.
28 mirrors of 64 MB end below it; of 128 MB (a title that needs the development kit's memory) the 16th covers it. The
window is mapped first. Windows refuses the mirror; with the reserved arena (Linux, PS5) the code released the slice and
mapped RAM over the title's graphics memory. Usage: patch_mirror_contig.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/kernel/xbox_memory_layout.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
a = """            /* Inside the reservation this hands back the slice we are about
             * to use; outside it"""
assert s.count(a) == 1
s = s.replace(a, """            if (guest_lo < (uint64_t)XBOX_CONTIG_BASE + XBOX_CONTIG_SIZE && XBOX_CONTIG_BASE < guest_hi) {
                fprintf(stderr, "  Mirror %d: skipped, the contiguous window is there (0x%08X)\\n",
                        m + 1, (unsigned)XBOX_CONTIG_BASE);
                continue;
            }
""" + a)
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
