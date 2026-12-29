"""Flags as a return value, and flags live through a jump to a jump."""
import unittest

from tools.recomp import config
from tools.recomp.translator import FunctionTranslator

BASE = 0x10000
PACK = "g_eflags = RECOMP_EFLAGS_PACK"


def translate(*bodies):
    """Lift functions placed 0x40 apart from BASE; returns their texts."""
    image = b"".join(b.ljust(0x40, b"\xcc") for b in map(bytes.fromhex, bodies))
    config._install([config.Section(".text", BASE, len(image), 0, len(image), True)],
                    entry_point=BASE, kernel_thunk_addr=BASE, origin="flag-return-test")
    db = {}
    for i, b in enumerate(bodies):
        a = BASE + 0x40 * i
        n = len(bytes.fromhex(b))
        db[a] = {"start": hex(a), "end": a + n, "_addr": a, "size": n}
    t = FunctionTranslator(image, db)
    return [t.translate_function(a, db[a]) for a in db]


class FlagReturnTest(unittest.TestCase):
    def test_callee_publishes_and_caller_reads(self):
        # call +0x40; je; ret; ret  /  cmp eax, 5; ret
        caller, callee = translate("e83b0000007401c3c3", "83f805c3")
        self.assertRegex(callee, r"(?s)cmp eax, 5.*" + PACK + r".*esp \+= 4; return;")
        after = caller[caller.index("RECOMP_ABI_CALL"):]
        self.assertIn("_flags = (g_eflags >> 6) & 1u", after)
        self.assertLess(after.index("g_eflags >> 6"), after.index("je:"))

    def test_carry_comes_back(self):
        caller, callee = translate("e83b0000007201c3c3", "39d0c3")      # jb after the call
        self.assertIn("_cf = g_eflags & 1u", caller)
        self.assertIn("_cf = (int)(_fa < _fb)", callee)

    def test_old_comparison_is_not_reused(self):
        # cmp ecx, edx; call; je: the branch is on the callee's flags
        caller, _ = translate("39d1e8390000007401c3c3", "83f805c3")
        after = caller[caller.index("flags returned by"):]
        self.assertNotIn("CMP_EQ(_fa, _fb)", after)

    def test_flags_of_a_tail_jump_and_of_a_last_call(self):
        # caller -> A (jmp B); B (call C; ret); C (test eax, eax; ret)
        _, a, b, c = translate("e83b0000007501c3c3", "e93b000000", "e83b000000c3", "85c0c3")
        self.assertIn("flags returned by", b)
        self.assertIn("flags are part of the result", b)
        self.assertIn("flags are part of the result", c)

    def test_callee_that_keeps_the_flags_gets_them(self):
        # cmp eax, 5; call (mov ecx, edx; ret); je
        caller, callee = translate("83f805e8380000007401c3c3", "8bcac3")
        self.assertIn("flags into 0x00010040", caller)
        self.assertIn("flags live on entry", callee)

    def test_ordinary_calls_are_left_alone(self):
        # call; test eax, eax; je
        for text in translate("e83b00000085c07401c3c3", "83f805c3"):
            self.assertNotIn("g_eflags", text)

    def test_flags_pass_through_a_jump_to_a_jump(self):
        # cmp eax, 0x20; jmp A  /  A: jmp B  /  B: pushfd; popfd; jl; ret
        first, hop, last = translate("83f820e938000000", "e93b000000", "9c9d7c01c3c3")
        self.assertIn(PACK, first)
        self.assertIn("flags live on entry", hop)
        self.assertIn(PACK, hop)
        self.assertIn("flags live on entry", last)


if __name__ == "__main__":
    unittest.main()
