"""Toolkit patch: `push K; jmp [table]` with K in the same function is an indirect call whose arms return to K
(0x1BDDC7: hand-written code that dispatches through the table at 0x1BDDD3 and comes back to its own epilogue at
0x1BDDFB). It was lifted as a jump that never came back, so the epilogue did not run. Now: the push, an indirect call,
then on to K; and K, which lies behind the table's bytes, is decoded and labelled.
Apply after patch_detour_calls.py. Usage: patch_push_jmp_table.py <toolkit>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1])


def patch(rel, pairs):
    p = root / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, s.count(a), a[:70])
        s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))


patch("tools/recomp/lifter.py", [
    ("""    def _lift_push_jmp(self, k, f):
""", """    @staticmethod
    def push_jmp_returns(insns, start, end):
        \"\"\"Every K in [start, end) of a `push K; jmp <indirect>` pair: where the arms of that jump return to.\"\"\"
        out = set()
        for push, jump in zip(insns, insns[1:]):
            if (push.mnemonic == "push" and push.operands and push.operands[0].type == "imm"
                    and push.end_address == jump.address
                    and jump.mnemonic == "jmp" and not jump.jump_target and jump.operands
                    and jump.operands[0].type in ("mem", "reg")):
                k = push.operands[0].imm & 0xFFFFFFFF
                if start <= k < end:
                    out.add(k)
        return out

    def _lift_push_jmp_indirect(self, k, jump):
        target = _fmt_operand_read(jump.operands[0])
        return [
            "g_ebp = ebp; g_seh_ebp = ebp; /* the arms read this frame */",
            f"{{ uint32_t _icall_target = {target}; PUSH32(esp, 0x{k:08X}u); "
            f"RECOMP_ICALL_SAFE_AT(_icall_target, _icall_esp, 0x{jump.address:08X}u); }}"
            f" /* push 0x{k:08X}; jmp {jump.op_str}: an indirect call that returns there */",
            f"goto loc_{k:08X};",
        ]

    def _lift_push_jmp(self, k, f):
"""),
    ("""        called = lifter.push_jmp_call(insns, i)
""", """        if i + 1 < len(insns):
            back = lifter.push_jmp_returns(insns[i:i + 2], lifter.func_start, lifter.func_end)
            if back:
                stmts.extend(lifter._lift_push_jmp_indirect(back.pop(), insns[i + 1]))
                i += 2
                continue
        called = lifter.push_jmp_call(insns, i)
"""),
])
patch("tools/recomp/translator.py", [
    ("""        (imm_refs, computed_jump_edges, debug_slide_int3s,
         debug_slide_bypasses, switch_leaders) = self._control_flow_census(
             instructions, start, end, coalesced,
             jump_table_targets=authoritative_jump_tables)
""", """        (imm_refs, computed_jump_edges, debug_slide_int3s,
         debug_slide_bypasses, switch_leaders) = self._control_flow_census(
             instructions, start, end, coalesced,
             jump_table_targets=authoritative_jump_tables)
        # `push K; jmp [table]`: the arms return to K, which gets a label and,
        # where it lies behind the table's bytes, a decode of its own.
        switch_leaders = set(switch_leaders) | self.lifter.push_jmp_returns(instructions, start, end)
"""),
    ("""                (imm_refs, computed_jump_edges, debug_slide_int3s,
                 debug_slide_bypasses,
                 switch_leaders) = self._control_flow_census(
                     instructions, start, end, coalesced)
""", """                (imm_refs, computed_jump_edges, debug_slide_int3s,
                 debug_slide_bypasses,
                 switch_leaders) = self._control_flow_census(
                     instructions, start, end, coalesced)
                switch_leaders = set(switch_leaders) | self.lifter.push_jmp_returns(instructions, start, end)
"""),
    # the census that decides which addresses get a label
    ('''        (_, _, debug_slide_int3s,
         debug_slide_bypasses, switch_leaders) = self._control_flow_census(
             instructions, start, end, coalesced,
             jump_table_targets=(self.lifter.jump_table_targets
                                 if coalesced and start in self._recovered_cfg
                                 else None))
''', '''        (_, _, debug_slide_int3s,
         debug_slide_bypasses, switch_leaders) = self._control_flow_census(
             instructions, start, end, coalesced,
             jump_table_targets=(self.lifter.jump_table_targets
                                 if coalesced and start in self._recovered_cfg
                                 else None))
        switch_leaders = set(switch_leaders) | self.lifter.push_jmp_returns(instructions, start, end)
'''),
])
