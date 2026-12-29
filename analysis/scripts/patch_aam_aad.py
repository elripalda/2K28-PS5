"""Toolkit patch: aam and aad, the two decimal-digit instructions, were left out. SOFTDRINK uses both: `aad 0xa` turns
a jersey number's two digits into the number (0x00117531), `aam 0xa` splits a number into digits for its icons
(0x01565707, 0x01566924); left out, the digits were whatever the registers held (wrong lookups, and a call through a null entry).
Flags: S, Z and P from AL, as the processor sets them. Usage: patch_aam_aad.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "tools/recomp/lifter.py"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
a = '        if m == "cdq":\n'
assert s.count(a) == 1
s = s.replace(a, '''        if m in ("aam", "aad"):
            base = (ops[0].imm & 0xFF) if ops and ops[0].type == "imm" else 10
            if base:
                if m == "aam":
                    work = f"uint32_t _a = LO8(eax); SET_LO16(eax, ((_a / {base}u) << 8) | (_a % {base}u));"
                else:
                    work = f"uint32_t _a = LO8(eax) + HI8(eax) * {base}u; SET_LO16(eax, _a & 0xFFu);"
                flags = (" _fa = LO8(eax); _fas = (int32_t)(int8_t)_fa; _flags = (_fa == 0); _sf = (_fas < 0); _of = 0;"
                         " _pf = RECOMP_PARITY8(_fa); _fv = 15;" if self.needs_dynamic_flags else "")
                return [f"{{ {work}{flags} }} /* {m} {base} */"]
''' + a)
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
