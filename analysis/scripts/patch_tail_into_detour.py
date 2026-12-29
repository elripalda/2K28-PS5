"""Toolkit patch: a jump into detour code that comes back inside the jumping function.
A hook the mod plants as "jmp cave" in the middle of a game function, where the cave pushes K (an address in that same
function) and ends in ret, is no tail call: the function goes on at K. Lifted as a tail call the function returned to
its caller with its frame still on the stack (ESPN NFL 2K5 with SOFTDRINK: 0x0023477A jumps to 0x0150C000, which
returns to 0x00234781; the caller got the stack pointer back 80 bytes low and the game stopped at a wild pointer).
Now: after a jump from game code into detour code (at or above RECOMP_CAVE_BASE), if the last `ret` went to an address
inside the jumping function, the function resumes there.
Apply after patch_ret_elsewhere.py. Usage: patch_tail_into_detour.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "tools/recomp/lifter.py"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
a = '''                name = self._call_target_name(insn.jump_target)
                tail = (f"g_seh_ebp = ebp; {name}(); return; "
                        f"/* tail jmp 0x{insn.jump_target:08X} */")
'''
c = '''                name = self._call_target_name(insn.jump_target)
                tail = (f"g_seh_ebp = ebp; {name}(); return; "
                        f"/* tail jmp 0x{insn.jump_target:08X} */")
                start, end = getattr(self, "func_start", 0), getattr(self, "func_end", 0)
                if CAVE_BASE and insn.jump_target >= CAVE_BASE and 0 < start < CAVE_BASE and end > start:
                    # Into detour code from game code: it may come back inside this function.
                    tail = (f"g_seh_ebp = ebp; RECOMP_RET_CLEAR(); {name}(); "
                            f"if (g_ret_va - 0x{start:08X}u < 0x{end - start:X}u) {{ "
                            f"g_seh_ebp = ebp; RECOMP_ITAIL(g_ret_va); }} return; "
                            f"/* jmp 0x{insn.jump_target:08X}: detour, resumes here if it returns into this function */")
'''
assert s.count(a) == 1
p.write_bytes((s.replace(a, c).replace("\n", "\r\n") if crlf else s.replace(a, c)).encode("utf8"))
