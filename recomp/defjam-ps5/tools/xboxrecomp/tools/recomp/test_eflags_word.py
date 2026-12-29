"""pushfd/popfd, push-imm/ret jumps, and flags carried between functions."""
import unittest
from unittest import mock

from . import lifter as L
from .disasm import BasicBlock, Disassembler
from .lifter import Lifter, lift_basic_block


def _lift(code, at=0x20000, live=(), tracked=True):
    insns = Disassembler().disassemble_function(code, at, at + len(code))
    lf = Lifter()
    lf.func_start, lf.func_end = at, at + len(code)
    lf.needs_cf = lf.needs_dynamic_flags = tracked
    lf._flag_reads = dict.fromkeys(live, True)
    lf.code_reader = lambda addr: []
    with mock.patch.object(L, "is_code_address", lambda a: 0x10000 <= a < 0x100000):
        out, _ = lift_basic_block(lf, BasicBlock(start=at, instructions=insns))
    return "\n".join(out)


class EflagsWordTest(unittest.TestCase):
    def test_pushfd_popfd_balance_the_stack(self):
        for tracked in (True, False):
            text = _lift(b"\x9c\x9d", tracked=tracked)
            self.assertEqual(text.count("PUSH32(esp"), 1)
            self.assertEqual(text.count("POP32(esp"), 1)
            self.assertNotIn("UNIMPL", text)

    def test_branch_after_popfd_reads_the_restored_word(self):
        # cmp eax, ebx / pushfd / test ecx, ecx / popfd / je +0
        text = _lift(b"\x39\xd8\x9c\x85\xc9\x9d\x74\x00")
        after = text[text.index("popfd"):]
        self.assertNotIn("_fv = 0", after)
        self.assertRegex(after, r"if \(.*_flags.*\)")

    def test_push_ret_is_a_tail_jump(self):
        text = _lift(b"\x68\x00\x00\x03\x00\xc3")           # push 0x30000 / ret
        self.assertIn("sub_00030000(); return;", text)
        self.assertNotIn("PUSH32", text)

    def test_push_data_then_ret_is_left_alone(self):
        text = _lift(b"\x68\x05\x00\x00\x00\xc3")
        self.assertIn("PUSH32", text)

    def test_flags_go_with_a_jump_only_when_the_target_reads_them(self):
        code = b"\x39\xd8\xe9\xf9\xff\x00\x00"               # cmp / jmp 0x30000
        self.assertIn("g_eflags = RECOMP_EFLAGS_PACK", _lift(code, live=[0x30000]))
        self.assertNotIn("g_eflags", _lift(code))


if __name__ == "__main__":
    unittest.main()
