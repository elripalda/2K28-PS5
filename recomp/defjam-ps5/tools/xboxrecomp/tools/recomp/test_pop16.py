"""`push cx` / `pop cx` move two bytes and compile. Run: python -m tools.recomp.test_pop16"""
from types import SimpleNamespace
from tools.recomp.disasm import Disassembler
from tools.recomp.lifter import Lifter, lift_basic_block


def test_sixteen_bit_push_and_pop():
    ins = Disassembler().disassemble_function(bytes.fromhex("6651" "6659" "51" "59"), 0x1000, 0x1006)
    lf = Lifter(); lf.func_start, lf.func_end = 0x1000, 0x1006
    a, b, c, d = lift_basic_block(lf, SimpleNamespace(instructions=ins))[0]
    assert a.startswith("esp -= 2; MEM16(esp) = (uint16_t)(LO16(ecx));")
    assert b.startswith("{ uint16_t _tmp = MEM16(esp); esp += 2; SET_LO16(ecx, _tmp); }")
    assert c == "PUSH32(esp, ecx);" and d == "POP32(esp, ecx);"


if __name__ == "__main__":
    test_sixteen_bit_push_and_pop(); print("pop16: ALL PASS")
