"""A jump over text inside a function: the code after the text is decoded from the jump's target.
Run: python -m tools.recomp.test_jump_over_data"""
from tools.recomp.disasm import Disassembler
from tools.recomp.translator import FunctionTranslator

S = 0x1000
# jmp +7 over seven bytes that swallow what follows; mov eax, 5; ret
CODE = bytes.fromhex("eb07" "25006400200080" "b805000000" "c3")


def test_target_after_text_is_found():
    d = Disassembler()
    plain = d.disassemble_function(CODE, S, S + len(CODE))
    assert S + 9 not in {i.address for i in plain}
    missing = FunctionTranslator._offbeat_targets(plain, S, S + len(CODE), set())
    assert missing == {S + 9}
    fixed = d.disassemble_function(CODE, S, S + len(CODE), resync=missing)
    assert [i.mnemonic for i in fixed if i.address >= S + 9] == ["mov", "ret"]
    assert not FunctionTranslator._offbeat_targets(fixed, S, S + len(CODE), set())


def test_jumps_inside_the_data_do_not_count():
    # ret; then bytes that decode as a jump into the middle of an instruction
    code = bytes.fromhex("c3" "7403" "b805000000" "90")
    d = Disassembler()
    ins = d.disassemble_function(code, S, S + len(code))
    assert FunctionTranslator._offbeat_targets(ins, S, S + len(code), set()) == set()


if __name__ == "__main__":
    test_target_after_text_is_found()
    test_jumps_inside_the_data_do_not_count()
    print("jump_over_data: ALL PASS")
