"""Toolkit patch: detours that do not return where a call would.
1. Every lifted `ret` notes the address it returns to (RECOMP_RET_NOTE, see patch_stack_check.py).
2. `push K; jmp F` with F another function is a call of F that returns to K (the mod's QB spy hooks 0x2FDF30 this way:
   the wrapper at 0x14E29BC goes back to K, the moved original, or drops K and returns to the caller). It was lifted as
   a tail jump, so K never ran and the caller's return address stayed on the stack.
3. A call into detour code (RECOMP_CAVE_BASE=0x... in the environment, everything from there up) may return past its
   call site; the caller then returns too.
Usage: patch_detour_calls.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "tools/recomp/lifter.py"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
for a, c in [
    ("""        if len(ops) >= 1 and ops[0].type == "imm":
            n = ops[0].imm
            return [f"{prefix}esp += {4 + n}; return; /* ret {n} */"]
        return [f"{prefix}esp += 4; return; /* ret */"]
""", """        if len(ops) >= 1 and ops[0].type == "imm":
            n = ops[0].imm
            return NOTE_RET() + [f"{prefix}esp += {4 + n}; return; /* ret {n} */"]
        return NOTE_RET() + [f"{prefix}esp += 4; return; /* ret */"]

    def push_jmp_call(self, insns, i):
        \"\"\"(K, F) when insns[i], insns[i+1] are `push K; jmp F`, F and K both other functions.\"\"\"
        if i + 1 >= len(insns):
            return None
        push, jump = insns[i], insns[i + 1]
        if (push.mnemonic != "push" or not push.operands or push.operands[0].type != "imm"
                or jump.mnemonic != "jmp" or not jump.jump_target):
            return None
        k = push.operands[0].imm & 0xFFFFFFFF
        f = jump.jump_target
        if (k not in self.func_db or f not in self.func_db
                or not self._is_external_target(f) or not self._is_external_target(k)
                or f in self.manual_functions or k in self.manual_functions):
            return None
        return k, f

    def _lift_push_jmp(self, k, f):
        back = f"g_seh_ebp = ebp; {self._call_target_name(k)}();"
        return [
            f"PUSH32(esp, 0x{k:08X}u); g_seh_ebp = ebp; RECOMP_ABI_CALL(0x{f:08X}u, {self._call_target_name(f)});"
            f" /* push 0x{k:08X}; jmp 0x{f:08X}: a call that returns there */",
            f"if (!RECOMP_RET_ELSEWHERE(0x{k:08X}u)) {{ {back} }}" if CAVE_BASE else back,
            "return;",
        ]
"""),
    ("""                lines.append(
                    f"PUSH32(esp, 0x{ret_va:08X}u); "
                    f"RECOMP_ABI_CALL(0x{insn.call_target:08X}u, {name}); "
                    f"/* call 0x{insn.call_target:08X} */")
""", """                cave = bool(CAVE_BASE) and insn.call_target >= CAVE_BASE
                lines.append(
                    ("RECOMP_RET_CLEAR(); " if cave else "RECOMP_RET_ARM(); " if CAVE_BASE else "")
                    + f"PUSH32(esp, 0x{ret_va:08X}u); "
                    f"RECOMP_ABI_CALL(0x{insn.call_target:08X}u, {name}); "
                    f"/* call 0x{insn.call_target:08X} */")
                if cave:
                    lines.append(f"if (RECOMP_RET_ELSEWHERE(0x{ret_va:08X}u)) return;"
                                 " /* the detour returned past this call */")
                elif CAVE_BASE:
                    lines.append(f"RECOMP_RET_CHECK(0x{insn.call_target:08X}u, 0x{ret_va:08X}u);")
"""),
    ("""        if curr.is_jump or curr.is_cond_jump:
            stmts.extend(lifter.publish_flags_for(curr.jump_target))
""", """        called = lifter.push_jmp_call(insns, i)
        if called is not None:
            stmts.extend(lifter.publish_flags_for(called[1]))
            stmts.extend(lifter._lift_push_jmp(*called))
            i += 2
            continue
        if curr.is_jump or curr.is_cond_jump:
            stmts.extend(lifter.publish_flags_for(curr.jump_target))
"""),
    ("""def _make_cmovcc_cond(cmov_mnemonic, flag_setter, flag_ops):
""", """# Detour code starts here (0 = none): a call into it may return past its call site.
# With it set, every lifted `ret` notes where it returns (the runtime's RECOMP_RET_TRACK).
CAVE_BASE = int(os.environ.get("RECOMP_CAVE_BASE", "0"), 16)


def NOTE_RET():
    return ["RECOMP_RET_NOTE();"] if CAVE_BASE else []


def _make_cmovcc_cond(cmov_mnemonic, flag_setter, flag_ops):
"""),
]:
    assert s.count(a) == 1, a[:80]
    s = s.replace(a, c)
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
