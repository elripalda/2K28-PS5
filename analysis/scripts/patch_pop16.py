"""Toolkit patch: `pop cx` (and the other 16-bit registers) was lifted as POP32 into a name that does not exist in C, and
`push cx` moved four bytes. Both move two. Usage: patch_pop16.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "tools/recomp/lifter.py"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
for a, c in [
    ("""        val = _fmt_operand_read(ops[0])
        return [f"PUSH32(esp, {val});"]
""", """        val = _fmt_operand_read(ops[0])
        if ops[0].type == "reg" and ops[0].reg in _REG16:
            return [f"esp -= 2; MEM16(esp) = (uint16_t)({val}); /* push {ops[0].reg} */"]
        return [f"PUSH32(esp, {val});"]
"""),
    ("""            if r in ("fs", "gs", "cs", "ds", "es", "ss"):
                return [f"{{ uint32_t _tmp; POP32(esp, _tmp); }} /* pop {r} - segment register */"]
""", """            if r in ("fs", "gs", "cs", "ds", "es", "ss"):
                return [f"{{ uint32_t _tmp; POP32(esp, _tmp); }} /* pop {r} - segment register */"]
            if r in _REG16:
                return [f"{{ uint16_t _tmp = MEM16(esp); esp += 2; {_fmt_operand_write(ops[0], '_tmp')} }} /* pop {r} */"]
"""),
    ("""# Detour code starts here (0 = none): a call into it may return past its call site.
""", """_REG16 = ("ax", "cx", "dx", "bx", "sp", "bp", "si", "di")

# Detour code starts here (0 = none): a call into it may return past its call site.
"""),
]:
    assert s.count(a) == 1, a[:60]
    s = s.replace(a, c)
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
