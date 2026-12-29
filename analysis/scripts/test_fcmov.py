"""FCMOVcc copies st(i) to st(0) on its condition, and FICOM compares st(0) with an integer.
Run: python -m tools.recomp.test_fcmov"""
from types import SimpleNamespace

from tools.recomp.disasm import Disassembler
from tools.recomp.lifter import Lifter, lift_basic_block
from tools.recomp.translator import FunctionTranslator


def lift(code, dynamic=False):
    insns = Disassembler().disassemble_function(bytes.fromhex(code), 0x1000, 0x1000 + len(code) // 2)
    lifter = Lifter()
    lifter.needs_dynamic_flags = dynamic
    lifter.needs_cf = FunctionTranslator._function_needs_cf(insns)
    return "\n".join(lift_basic_block(lifter, SimpleNamespace(instructions=insns))[0]), insns


def test_conditions():
    # fcomi st(1); fcmovcc st(0), st(2)
    for op, want in (("dac2", "g_fp_cmp < 0 || g_fp_cmp == 2"), ("daca", "g_fp_cmp == 0 || g_fp_cmp == 2"),
                     ("dad2", "g_fp_cmp != 1"), ("dada", "g_fp_cmp == 2"),
                     ("dbc2", "g_fp_cmp == 0 || g_fp_cmp == 1"), ("dbca", "g_fp_cmp == -1 || g_fp_cmp == 1"),
                     ("dbd2", "g_fp_cmp == 1"), ("dbda", "g_fp_cmp != 2")):
        out, _ = lift("dbf1" + op)
        line = [x for x in out.splitlines() if "fcmov" in x]
        assert len(line) == 1 and want in line[0] and "fp_top() = " in line[0] and "fp_pop" not in line[0], (op, out)
        assert line[0].count("fp_top()") == 1 and "st1" not in line[0], line


def test_integer_flags_and_carry():
    out, insns = lift("3bc1" "dac1")                      # cmp eax, ecx; fcmovb st(0), st(1)
    assert "fp_top() = fp_st1()" in out and "FPU:" not in out
    assert FunctionTranslator._function_needs_cf(insns)
    out, _ = lift("dbf1" "dac1", dynamic=True)
    assert "if (_cf) fp_top() = fp_st1();" in out, out


def test_ficom():
    out, _ = lift("da10" "da18" "de10")                   # ficom dword [eax]; ficomp dword [eax]; ficom word [eax]
    a, b, c = out.splitlines()
    assert "(double)SMEM32(eax)" in a and "fp_pop" not in a and "g_fp_cc" in a
    assert "(double)SMEM32(eax)" in b and "fp_pop();" in b
    assert "(double)SMEM16(eax)" in c


if __name__ == "__main__":
    test_conditions(); test_integer_flags_and_carry(); test_ficom()
    print("fcmov: ALL PASS")
