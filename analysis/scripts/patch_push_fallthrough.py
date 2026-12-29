"""Toolkit patch: `push K` as a function's last instruction, running on into the next function F.
That is `push K; jmp F` with the jump left out: F's `ret` goes to K. SOFTDRINK hooks 0x001A5090 with a jump to
0x014E29B7, which is `push 0x014E2DA9` and then the shared wrapper at 0x014E29BC; the wrapper returns to 0x014E2DA9,
which redoes the hooked function's first instructions and jumps back into it. Lifted as a plain fall-through nothing
ran K, so the hooked function never ran and its caller got the stack back 4 bytes low (crash some plays into a game).
Now F is called and, unless it returned somewhere else, K runs.
Apply after patch_ret_elsewhere.py. Usage: patch_push_fallthrough.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "tools/recomp/translator.py"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
a = '''            ft_name = self.lifter._call_target_name(fallthrough_target)
            lines.append(f"    g_seh_ebp = ebp; {ft_name}(); return;"
                         f" /* fallthrough 0x{fallthrough_target:08X} */")
'''
c = '''            ft_name = self.lifter._call_target_name(fallthrough_target)
            from . import lifter as _lifter_module
            pushed = None
            if (_lifter_module.CAVE_BASE and last_insn.mnemonic == "push" and last_insn.operands
                    and last_insn.operands[0].type == "imm" and not last_is_debug_slide):
                k = last_insn.operands[0].imm & 0xFFFFFFFF
                if k in self.func_db and k not in self.lifter.manual_functions:
                    pushed = k
            if pushed is not None:
                lines.append(f"    g_seh_ebp = ebp; RECOMP_ABI_CALL(0x{fallthrough_target:08X}u, {ft_name});"
                             f" if (!RECOMP_RET_ELSEWHERE(0x{pushed:08X}u)) {{ g_seh_ebp = ebp;"
                             f" {self.lifter._call_target_name(pushed)}(); }} return;"
                             f" /* push 0x{pushed:08X}, then 0x{fallthrough_target:08X}: a call that returns there */")
            else:
                lines.append(f"    g_seh_ebp = ebp; {ft_name}(); return;"
                             f" /* fallthrough 0x{fallthrough_target:08X} */")
'''
assert s.count(a) == 1
p.write_bytes((s.replace(a, c).replace("\n", "\r\n") if crlf else s.replace(a, c)).encode("utf8"))
