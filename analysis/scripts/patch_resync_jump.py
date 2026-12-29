"""Toolkit patch: a jump over data inside a function (the mod stores text there) puts the straight decode out of step, and the
code after the data was lost. Decoding now restarts at every branch target the function's own flow reaches.
Usage: patch_resync_jump.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "tools/recomp/translator.py"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
a = """                missing = switch_leaders - {
                    insn.address for insn in instructions}
"""
c = """                missing = (switch_leaders | self._offbeat_targets(
                    instructions, start, end, switch_leaders)) - {
                    insn.address for insn in instructions}
"""
assert s.count(a) == 1; s = s.replace(a, c)
a = "    def discover_jump_table_entries(self):\n"
c = '''    @staticmethod
    def _offbeat_targets(instructions, start, end, leaders):
        """Branch targets reached from the entry that no decoded instruction
        starts at: data sits between the branch and its target. Only branches
        on a path from the entry count, since the data itself decodes to
        plausible jumps."""
        by_addr = {insn.address: insn for insn in instructions}
        work = [start, *leaders]
        seen, missing = set(), set()
        while work:
            addr = work.pop()
            while addr not in seen and addr in by_addr:
                seen.add(addr)
                insn = by_addr[addr]
                target = insn.jump_target
                if insn.is_branch and target is not None \\
                        and start <= target < end:
                    if target in by_addr:
                        work.append(target)
                    else:
                        missing.add(target)
                if insn.is_ret or (insn.is_jump and not insn.is_cond_jump):
                    break
                addr = insn.end_address
        return missing

''' + a
assert s.count(a) == 1; s = s.replace(a, c)
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
