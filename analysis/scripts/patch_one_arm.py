"""Toolkit patch: `jmp [reg*4 + table]` whose table has one arm (a byte map in front picks it). The emitted code compares
the loaded value, so one arm is as safe as many; without it the jump fell through to an unresolved tail call.
Usage: patch_one_arm.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "tools/recomp/lifter.py"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
a = """        if len(below) >= 2:
            return below
        return []
"""
c = """        if len(below) >= 2:
            return below
        if inside and op.mem_index and op.mem_scale == 4:
            return inside
        return []
"""
assert s.count(a) == 1; s = s.replace(a, c)
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
