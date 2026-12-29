"""`push K; jmp [table]` is an indirect call that comes back to K. Run: python -m tools.recomp.test_push_jmp_table"""
from types import SimpleNamespace
from tools.recomp.disasm import Disassembler
from tools.recomp.lifter import Lifter, lift_basic_block

S = 0x1BDDC7
#   push 0x1BDDFB; jmp [eax*4 + 0x1BDDD3]
CODE = "68fbdd1b00" "ff2485d3dd1b00"


def test_lifted_as_a_call_that_goes_on_at_k():
    insns = Disassembler().disassemble_function(bytes.fromhex(CODE), S, S + 12)
    lf = Lifter(); lf.func_start, lf.func_end = 0x1BDDA3, 0x1BDE83
    assert lf.push_jmp_returns(insns, lf.func_start, lf.func_end) == {0x1BDDFB}
    out = lift_basic_block(lf, SimpleNamespace(instructions=insns))[0]
    assert out[0].startswith("g_ebp = ebp; g_seh_ebp = ebp;")
    assert "uint32_t _icall_target = MEM32(eax * 4 + 0x1BDDD3); PUSH32(esp, 0x001BDDFBu); RECOMP_ICALL_SAFE_AT(_icall_target, _icall_esp, 0x001BDDCCu);" in out[1], out[1]
    assert out[2] == "goto loc_001BDDFB;" and len(out) == 3


def test_k_outside_the_function_is_left_alone():
    insns = Disassembler().disassemble_function(bytes.fromhex(CODE), S, S + 12)
    lf = Lifter(); lf.func_start, lf.func_end = S, S + 12
    assert not lf.push_jmp_returns(insns, lf.func_start, lf.func_end)
    out = "\n".join(lift_basic_block(lf, SimpleNamespace(instructions=insns))[0])
    assert "PUSH32(esp, 0x1BDDFB)" in out and "goto loc_001BDDFB" not in out


if __name__ == "__main__":
    test_lifted_as_a_call_that_goes_on_at_k(); test_k_outside_the_function_is_left_alone(); print("push_jmp_table: ALL PASS")
