"""Toolkit patch: mul, div, idiv and one-operand imul by their operand's width.
The lifter wrote every one as the 32-bit form (edx:eax). "div bl" divides AX and leaves the quotient in AL and the
remainder in AH; "div cx" divides DX:AX. SOFTDRINK's play-call screen splits a jersey number into its two digits with
"mov bl, 10 / div bl": lifted as edx:eax / 10 the digits were whatever edx held, different every frame (labels that
flickered between wrong texts). Also cwd, which had no case of its own.
Usage: patch_muldiv_width.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "tools/recomp/lifter.py"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")


def one(a, c):
    global s
    assert s.count(a) == 1, (s.count(a), a[:60])
    s = s.replace(a, c)


one('''        src = _fmt_operand_read(ops[0])
        if m == "mul":
            return [
''', '''        src = _fmt_operand_read(ops[0])
        w = _operand_width(ops[0]) or 4
        if w == 1:      # AX = AL * src; AL = AX / src, AH = AX % src
            if m == "mul":
                return [f"{{ uint32_t _r = (uint32_t)LO8(eax) * (uint32_t)(uint8_t)({src}); SET_LO16(eax, _r); }} /* mul, 8-bit */"]
            if m == "div":
                return [f"{{ uint32_t _n = LO16(eax), _d = (uint8_t)({src});"
                        f" SET_LO16(eax, ((_n % _d) << 8) | ((_n / _d) & 0xFFu)); }} /* div, 8-bit */"]
            if m == "idiv":
                return [f"{{ int32_t _n = (int16_t)LO16(eax), _d = (int8_t)({src});"
                        f" SET_LO16(eax, (((uint32_t)(_n % _d) & 0xFFu) << 8) | ((uint32_t)(_n / _d) & 0xFFu)); }} /* idiv, 8-bit */"]
        if w == 2:      # DX:AX = AX * src; AX = DX:AX / src, DX = DX:AX % src
            if m == "mul":
                return [f"{{ uint32_t _r = (uint32_t)LO16(eax) * (uint32_t)(uint16_t)({src});"
                        f" SET_LO16(eax, _r); SET_LO16(edx, _r >> 16); }} /* mul, 16-bit */"]
            if m == "div":
                return [f"{{ uint32_t _n = ((uint32_t)LO16(edx) << 16) | LO16(eax), _d = (uint16_t)({src});"
                        f" SET_LO16(eax, _n / _d); SET_LO16(edx, _n % _d); }} /* div, 16-bit */"]
            if m == "idiv":
                return [f"{{ int32_t _n = (int32_t)(((uint32_t)LO16(edx) << 16) | LO16(eax)), _d = (int16_t)({src});"
                        f" SET_LO16(eax, (uint32_t)(_n / _d)); SET_LO16(edx, (uint32_t)(_n % _d)); }} /* idiv, 16-bit */"]
        if m == "mul":
            return [
''')
one('''            # One operand: edx:eax = eax * ops[0]
            src = _fmt_operand_read(ops[0])
''', '''            # One operand: edx:eax = eax * ops[0]
            src = _fmt_operand_read(ops[0])
            w = _operand_width(ops[0]) or 4
            if w == 1:
                return [f"{{ int32_t _r = (int32_t)(int8_t)LO8(eax) * (int32_t)(int8_t)({src}); SET_LO16(eax, (uint32_t)_r); }} /* imul, 8-bit */"]
            if w == 2:
                return [f"{{ int32_t _r = (int32_t)(int16_t)LO16(eax) * (int32_t)(int16_t)({src});"
                        f" SET_LO16(eax, (uint32_t)_r); SET_LO16(edx, (uint32_t)_r >> 16); }} /* imul, 16-bit */"]
''')
if 'if m == "cwd":' not in s:
    one('''        if m == "cdq":
''', '''        if m == "cwd":
            return ["SET_LO16(edx, (LO16(eax) & 0x8000u) ? 0xFFFFu : 0u); /* cwd */"]
        if m == "cdq":
''')
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
