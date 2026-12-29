"""Third toolkit patch: the clear-value methods also land in PGRAPH registers, where Direct3D's InsertCallback reads them."""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/kernel/nv2a_pb_exec.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
a = "        xbox_Nv2aRegWrite(0xFD400B10u, param);\n"
assert s.count(a) == 1
s = s.replace(a, a + """    /* The two clear values, readable back as registers. Direct3D's
     * InsertCallback passes a function and its argument to the software-method
     * handler this way: clear-value methods, then NOP 6 or 7. */
    if (subch == 0 && method == 0x1D8C)
        xbox_Nv2aRegWrite(0xFD401A88u, param);      /* PGRAPH_ZSTENCILCLEARVALUE */
    if (subch == 0 && method == 0x1D90)
        xbox_Nv2aRegWrite(0xFD40186Cu, param);      /* PGRAPH_COLORCLEARVALUE */
""")
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
