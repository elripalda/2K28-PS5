"""Sixth toolkit patch: internal resolution up to 6x (a 480-line title needs 4.5x for 2160 lines)."""
import sys, pathlib
R = pathlib.Path(sys.argv[1])
def sub(rel, *pairs):
    p = R / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, a[:80], s.count(a)); s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
sub("src/d3d/d3d8_device.c", ("(UINT)(n < 1 ? 1 : n > 4 ? 4 : n)", "(UINT)(n < 1 ? 1 : n > 6 ? 6 : n)"),
    ("RECOMP_RENDER_SCALE=N (1-4, default 2)", "RECOMP_RENDER_SCALE=N (1-6, default 2)"))
sub("src/d3d/d3d8_present.c", ("g_scale_override = scale > 4 ? 4 : scale;", "g_scale_override = scale > 6 ? 6 : scale;"))
sub("src/d3d/d3d8_present.h", ("create the device with (1-4)", "create the device with (1-6)"))
