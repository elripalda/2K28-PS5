"""A jump table with an arm in another function keeps the arms after it.
Run: python -m tools.recomp.test_foreign_arm"""
from types import SimpleNamespace

from tools.recomp.lifter import Lifter

S, E, OTHER, TABLE = 0x20000, 0x20100, 0x30000, 0x200C0


def switch(entries, known=(OTHER,)):
    lf = Lifter()
    lf.func_start, lf.func_end, lf.func_db = S, E, {a: {} for a in known}
    table = {TABLE + 4 * i: v for i, v in enumerate(entries)}

    def read(va, max_entries=256):
        out = []
        while va in table and len(out) < max_entries:
            out.append(table[va]); va += 4
        return out
    lf._read_jump_table = read
    op = SimpleNamespace(type="mem", mem_disp=TABLE, mem_index="eax", mem_base=None, mem_scale=4, mem_size=4, mem_seg=None)
    arms = lf._analyze_switch_table([op])
    return arms, lf._switch_index_pairs(op, arms)


def test_arm_in_another_function():
    arms, pairs = switch([S + 8, S + 16, OTHER, S + 24])
    assert arms == [S + 8, S + 16, S + 24]
    assert pairs == [(0, S + 8), (1, S + 16), (3, S + 24)]


def test_first_arm_elsewhere():
    arms, pairs = switch([OTHER, S + 8, S + 16])
    assert arms == [S + 8, S + 16] and pairs == [(1, S + 8), (2, S + 16)]


def test_what_follows_the_table_is_not_read():
    assert switch([S + 8, S + 16, OTHER])[0] == [S + 8, S + 16]
    assert switch([S + 8, S + 16, 0x40000, S + 24])[0] == [S + 8, S + 16]      # nobody's start: the table is over


if __name__ == "__main__":
    test_arm_in_another_function(); test_first_arm_elsewhere(); test_what_follows_the_table_is_not_read()
    print("foreign_arm: ALL PASS")
