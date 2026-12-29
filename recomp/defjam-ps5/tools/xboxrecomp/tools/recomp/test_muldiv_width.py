"""mul, div, idiv and one-operand imul by operand width (8, 16 and 32 bits), and cwd: lifted, compiled and run.
Run: python -m tools.recomp.test_muldiv_width"""
import os, shutil, subprocess, tempfile
from pathlib import Path
from types import SimpleNamespace
from tools.recomp.disasm import Disassembler
from tools.recomp.lifter import Lifter, lift_basic_block

ROOT = Path(__file__).resolve().parents[2]


def lift(hexbytes):
    code = bytes.fromhex(hexbytes)
    ins = Disassembler().disassemble_function(code, 0x1000, 0x1000 + len(code))
    lf = Lifter(); lf.func_start, lf.func_end = 0x1000, 0x1000 + len(code)
    return lift_basic_block(lf, SimpleNamespace(instructions=ins))[0]


# bytes, registers before (eax, edx, ebx, ecx), registers after (eax, edx)
CASES = [
    ("f6f3", (0xAAAA0055, 0x12345678, 0x0A, 0), (0xAAAA0508, 0x12345678)),         # div bl: 85 / 10 -> AL 8, AH 5
    ("f6f3", (0x000001FF, 0xDEADBEEF, 0x02, 0), (0x000001FF, 0xDEADBEEF)),         # div bl: 511 / 2 -> AL 255, AH 1
    ("f6fb", (0x0000FFF9, 7, 0x02, 0), (0x0000FFFD, 7)),                           # idiv bl: -7 / 2 -> AL -3, AH -1
    ("66f7f1", (0x11110001, 0x22220001, 0, 0x100), (0x11110100, 0x22220001)),      # div cx: 0x10001 / 0x100
    ("66f7f9", (0x0000FFF9, 0x0000FFFF, 0, 2), (0x0000FFFD, 0x0000FFFF)),          # idiv cx: -7 / 2
    ("f7f1", (0x00000001, 0x00000001, 0, 0x10), (0x10000000, 0x00000001)),         # div ecx: 0x100000001 / 16
    ("f6e3", (0xAAAA00FF, 0x12345678, 0xFF, 0), (0xAAAAFE01, 0x12345678)),         # mul bl: 255 * 255 -> AX
    ("66f7e1", (0x1111FFFF, 0x2222AAAA, 0, 0xFFFF), (0x11110001, 0x2222FFFE)),     # mul cx: DX:AX
    ("f6eb", (0x000000FF, 5, 0x02, 0), (0x0000FFFE, 5)),                           # imul bl: -1 * 2 -> AX -2
    ("66f7e9", (0x0000FFFF, 0x00010000, 0, 3), (0x0000FFFD, 0x0001FFFF)),          # imul cx: -1 * 3 -> DX:AX -3
    ("d40a", (0xAAAA0055, 7, 0, 0), (0xAAAA0805, 7)),                              # aam: 85 -> AH 8, AL 5
    ("d50a", (0xAAAA0805, 7, 0, 0), (0xAAAA0055, 7)),                              # aad: 8, 5 -> 85
    ("d50a", (0x00000109, 7, 0, 0), (0x00000013, 7)),                              # aad: 1, 9 -> 19
    ("6699", (0x00008000, 0x12340000, 0, 0), (0x00008000, 0x1234FFFF)),            # cwd
    ("6699", (0x00007FFF, 0x1234FFFF, 0, 0), (0x00007FFF, 0x12340000)),
]


def test_lifted_text():
    assert "8-bit" in lift("f6f3")[0] and "LO16(eax)" in lift("f6f3")[0]
    assert "16-bit" in lift("66f7f1")[0]
    assert "_dividend" in "".join(lift("f7f1"))                                    # the 32-bit form is unchanged


def test_compiled():
    from tools.recomp.c_fixture import compiler, command
    cc = compiler()
    if not cc:
        print("  (no C compiler: runtime part skipped)")
        return
    body = []
    for i, (hx, (a, d, b, c), (ea, ed)) in enumerate(CASES):
        lines = " ".join(lift(hx))
        body.append("    eax = 0x%Xu; edx = 0x%Xu; ebx = 0x%Xu; ecx = 0x%Xu; { %s }\n"
                    "    if (eax != 0x%Xu || edx != 0x%Xu) return %d;" % (a, d, b, c, lines, ea, ed, i + 1))
    src = ('#define RECOMP_GENERATED_CODE 1\n#include <stdint.h>\n#include <string.h>\n#include <math.h>\n#include "recomp_types.h"\n'
           "ptrdiff_t g_xbox_mem_offset;\n"
           "RECOMP_TLS uint32_t g_eax, g_ecx, g_edx, g_esp, g_ebx, g_esi, g_edi, g_ebp, g_eflags;\n"
           "int main(void) {\n    unsigned _fv = 0; int _flags = 0, _sf = 0, _of = 0, _pf = 0, _cf = 0;"
           " uint32_t _fa = 0, _fb = 0; int32_t _fas = 0, _fbs = 0;\n"
           "    (void)_fv; (void)_flags; (void)_sf; (void)_of; (void)_pf; (void)_cf; (void)_fa; (void)_fb; (void)_fas; (void)_fbs;\n"
           + "\n".join(body) + "\n    return 0;\n}\n")
    d = tempfile.mkdtemp(prefix="muldiv-")
    try:
        c = os.path.join(d, "t.c"); exe = os.path.join(d, "t.exe")
        open(c, "w").write(src)
        r = subprocess.run(command(cc, [c], exe, include_dirs=[str(ROOT / "templates" / "runtime")]), capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        r = subprocess.run([exe])
        assert r.returncode == 0, "case %d gave the wrong registers (%s)" % (r.returncode, CASES[r.returncode - 1][0])
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    test_lifted_text(); test_compiled(); print("muldiv_width: ALL PASS")
