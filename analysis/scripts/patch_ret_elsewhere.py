"""Toolkit patch: a call whose callee does not come back, and frames handed down.
1. With return tracking on (RECOMP_CAVE_BASE at lift time, RECOMP_RET_TRACK in the build) EVERY direct call asks afterwards
   whether the callee's last `ret` went to this call site. If it went elsewhere, the rest of the caller has already run
   inside the callee (0x372D6B: `call 0x3DDD78`, which pops its return address, builds a frame and jumps back to the
   code after the call with `jmp edx`; the function's own `ret` then returns to the caller's caller), so the caller
   returns too. Calls into detour code already did this (patch_detour_calls.py); the mod also keeps such code in gaps of
   the game's own code. The note is cleared before every call made through RECOMP_ABI_CALL, by stubs and where a
   function runs off its end, so that a callee ending in a kernel or hand-written function leaves "unknown", not the
   note of some call inside it.
2. A function that inherits its frame pointer and never builds a frame of its own now publishes it before each call, as
   a function with a frame does. Its callees may inherit it too (the same routine's pieces all address [ebp+N]), and a
   callee with a frame in between left the published value pointing at its dead frame.
Apply after patch_stack_check.py and patch_detour_calls.py. Usage: patch_ret_elsewhere.py <toolkit>"""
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
    ("""                cave = bool(CAVE_BASE) and insn.call_target >= CAVE_BASE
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
""", """                lines.append(
                    f"PUSH32(esp, 0x{ret_va:08X}u); "
                    f"RECOMP_ABI_CALL(0x{insn.call_target:08X}u, {name}); "
                    f"/* call 0x{insn.call_target:08X} */")
                if CAVE_BASE:
                    # The callee's last `ret` went somewhere else: the code
                    # after this call has run already, or is not meant to.
                    # Somewhere else in this same function (a detour that
                    # rewrites its return address to skip ahead): go on there,
                    # through that address's own entry.
                    here = (f"if (g_ret_va - 0x{self.func_start:08X}u < 0x{self.func_end - self.func_start:X}u) {{ "
                            + ("g_seh_ebp = ebp; " if self.publishes_ebp else "")
                            + "RECOMP_ITAIL(g_ret_va); } ")
                    lines.append(f"if (RECOMP_RET_ELSEWHERE(0x{ret_va:08X}u)) {{ "
                                 f"RECOMP_RET_CHECK(0x{insn.call_target:08X}u, 0x{ret_va:08X}u); {here}return; }}"
                                 " /* the callee did not come back here */")
"""),
])
patch("tools/recomp/translator.py", [
    ("""        if frame_type == "fpo_leaf" and "ebp" in used_regs and not has_prologue:
            lines.append(f"    ebp = g_seh_ebp; /* fpo_leaf: inherit caller's frame */")
""", """        if frame_type == "fpo_leaf" and "ebp" in used_regs and not has_prologue:
            lines.append(f"    ebp = g_seh_ebp; /* fpo_leaf: inherit caller's frame */")
            # ... and hand it on: its callees may inherit it as well.
            self.lifter.publishes_ebp = True
"""),
    ("""                    f"void {unresolved[addr]}(void) {{ g_esp += {4 + popped}; "
""", """                    f"void {unresolved[addr]}(void) {{ RECOMP_RET_CLEAR(); g_esp += {4 + popped}; "
"""),
])
patch("templates/runtime/recomp_types.h", [
    ("""    uint32_t _ap = g_esp, _tail = g_itail_site; \\
    g_itail_site = 0;           /* set by RECOMP_ITAIL_AT: a tail jump, the frame under it goes with it */ \\
    (fn)(); \\
""", """    uint32_t _ap = g_esp, _tail = g_itail_site; \\
    g_itail_site = 0;           /* set by RECOMP_ITAIL_AT: a tail jump, the frame under it goes with it */ \\
    RECOMP_RET_CLEAR(); \\
    (fn)(); \\
    RECOMP_RET_SLOT(_ap); \\
"""),
    ("""#define RECOMP_ABI_CALL(va, fn) (fn)()
#endif
""", """#ifdef RECOMP_RET_TRACK
#define RECOMP_ABI_CALL(va, fn) do { uint32_t _ap = g_esp; RECOMP_RET_CLEAR(); (fn)(); RECOMP_RET_SLOT(_ap); } while(0)
#else
#define RECOMP_ABI_CALL(va, fn) (fn)()
#endif
#endif
"""),
    ("""#define RECOMP_RET_ARM() (g_ret_va = 0)
#define RECOMP_RET_CHECK(va, k) do { \\
    if (RECOMP_RET_ELSEWHERE(k)) recomp_esp_violation_log((va), 0, 0, (k), g_ret_va); \\
} while(0)
#else
#define RECOMP_RET_ARM() ((void)0)
#define RECOMP_RET_CHECK(va, k) ((void)0)
#endif
""", """#define RECOMP_RET_CHECK(va, k) recomp_esp_violation_log((va), 0, 0, (k), g_ret_va)
#else
#define RECOMP_RET_CHECK(va, k) ((void)0)
#endif
"""),
    ("""#define RECOMP_FELL_OFF(start, end) recomp_fell_off((start), (end))
#else
#define RECOMP_FELL_OFF(start, end) ((void)0)
#endif
""", """#define RECOMP_FELL_OFF(start, end) (RECOMP_RET_CLEAR(), recomp_fell_off((start), (end)))
#else
#define RECOMP_FELL_OFF(start, end) RECOMP_RET_CLEAR()
#endif
"""),
])
