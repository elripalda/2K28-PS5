"""Toolkit patch: a jump table with an arm in another function. Reading stopped at that arm, so every arm after it was lost
(0xB1574: 9 of 25 kept). An entry that is a known function's start is now passed over as long as an arm of this function
follows; it goes through the tail call that ends the switch. Usage: patch_foreign_arm.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "tools/recomp/lifter.py"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
for a, c in [
    ("""        \"\"\"Entries up to the first one outside the current function.\"\"\"
        inside = []
        for target in targets:
            if not (self.func_start <= target < self.func_end):
                break
            inside.append(target)
        return inside
""", """        \"\"\"Entries up to the first one outside the current function.\"\"\"
        return [t for t in self._arm_slots(targets) if t is not None]

    def _arm_slots(self, targets):
        \"\"\"The table's slots, None for an arm that is another function.

        Such an arm only counts when an arm of this function follows it;
        otherwise it belongs to whatever comes after the table.
        \"\"\"
        slots, length = [], 0
        for target in targets:
            if self.func_start <= target < self.func_end:
                slots.append(target)
                length = len(slots)
            elif target in self.func_db:
                slots.append(None)
            else:
                break
        return slots[:length]
"""),
    ("""        inside = self._leading_arms(self._read_jump_table(base, max_entries=1))
        possibilities = [
            (self._leading_arms(self._read_jump_table(base)), 0, 1),
            (self._leading_arms(self._read_jump_table(base + 4)), 1, 1),
            (inside + self._leading_arms(self._read_jump_table_backward(base - 4)),
""", """        inside = self._arm_slots(self._read_jump_table(base, max_entries=1))
        possibilities = [
            (self._arm_slots(self._read_jump_table(base)), 0, 1),
            (self._arm_slots(self._read_jump_table(base + 4)), 1, 1),
            (inside + self._arm_slots(self._read_jump_table_backward(base - 4)),
"""),
    ("""            if len(actual) >= 2:
                # Match the same first qualifying census that upstream used.
                if actual != targets:
                    return []
                return [(first + i * step, target) for i, target in enumerate(actual)]
""", """            arms = [t for t in actual if t is not None]
            if len(arms) >= 2:
                # Match the same first qualifying census that upstream used.
                if arms != targets:
                    return []
                return [(first + i * step, target) for i, target in enumerate(actual)
                        if target is not None]
"""),
]:
    assert s.count(a) == 1, a
    s = s.replace(a, c)
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
