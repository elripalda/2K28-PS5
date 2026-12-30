"""`push K` that ends its block in front of a `ret` other branches share is a jump to K.
Run: python -m tools.recomp.test_push_ret_split"""
from types import SimpleNamespace
from tools.recomp.disasm import Disassembler
from tools.recomp.lifter import Lifter, lift_basic_block, push_ret_target

S = 0x01577F0B
#   test ecx, ecx / je +0x14 / cmp dword [0x14FF750], 0 / jne +0xB / mov eax, [ecx+0x100] / push 0x6C08A / ret
CODE = "85c9" "7414" "833d50f74f0100" "750b" "8b8100010000" "688ac00600" "c3"


def blocks():
    ins = Disassembler().disassemble_function(bytes.fromhex(CODE), S, S + len(CODE) // 2)
    assert [i.mnemonic for i in ins] == ["test", "je", "cmp", "jne", "mov", "push", "ret"]
    assert ins[1].jump_target == ins[3].jump_target == ins[6].address == 0x01577F23
    return ins


def lifter(ins, split):
    lf = Lifter(); lf.func_start, lf.func_end = S, S + len(CODE) // 2
    if split:  # what the translator hands over for each function
        lf.push_ret_split = {ins[i].address: t for i in range(len(ins) - 1)
                             for t in [push_ret_target(ins, i)] if t is not None}
    return lf


def test_the_push_is_the_jump():
    ins = blocks(); lf = lifter(ins, True)
    assert lf.push_ret_split == {0x01577F1E: 0x0006C08A}
    out = lift_basic_block(lf, SimpleNamespace(instructions=ins[4:6]))[0]       # mov; push  (the `ret` is the next block)
    assert out[0] == "eax = MEM32(ecx + 0x100);"
    assert "PUSH32" not in "\n".join(out) and "0x0006C08A" in out[-1] and "return;" in out[-1], out
    # the other branches still return through the `ret`
    ret = "\n".join(lift_basic_block(lf, SimpleNamespace(instructions=ins[6:]))[0])
    assert "esp += 4; return; /* ret */" in ret


def test_a_push_in_the_middle_of_a_block_is_a_push():
    ins = blocks(); lf = lifter(ins, True)
    lf.push_ret_split[ins[4].address] = 0x0006C08A                             # not the block's last instruction
    out = "\n".join(lift_basic_block(lf, SimpleNamespace(instructions=ins[4:6] + ins[4:5]))[0])
    assert "PUSH32(esp, 0x6C08A);" in out


def test_without_the_table_nothing_changes():
    ins = blocks(); lf = lifter(ins, False)
    out = lift_basic_block(lf, SimpleNamespace(instructions=ins[4:6]))[0]
    assert out == ["eax = MEM32(ecx + 0x100);", "PUSH32(esp, 0x6C08A);"]


if __name__ == "__main__":
    test_the_push_is_the_jump(); test_a_push_in_the_middle_of_a_block_is_a_push()
    test_without_the_table_nothing_changes(); print("push_ret_split: ALL PASS")
