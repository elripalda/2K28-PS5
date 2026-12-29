"""Toolkit patch: return tracking and two checks a project can turn on.
RECOMP_RET_TRACK: every lifted `ret` notes the return address it took (g_ret_va, which the project defines). A detour that
drops its return address returns past its call site; the code after such a call asks RECOMP_RET_ELSEWHERE().
RECOMP_ESP_CHECK: after every call the guest stack pointer must be at or just above where it was, and after a direct call
the callee must have returned to the call site. Anything else is reported once per callee by recomp_esp_violation_log() (project).
RECOMP_FELL_OFF_LOG: a function whose code runs off its end with nothing to go on to reports itself through
recomp_fell_off() (project). Without the defines all of it compiles to nothing.
Usage: patch_stack_check.py <toolkit>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1])


def patch(rel, pairs):
    p = root / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, s.count(a), a)
        s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))


patch("templates/runtime/recomp_types.h", [
    ("""#ifdef RECOMP_ABI_CHECK
void recomp_abi_violation_log(""", """/* Where the last guest `ret` returned to. */
#ifdef RECOMP_RET_TRACK
extern RECOMP_TLS uint32_t g_ret_va;
#define RECOMP_RET_NOTE() (g_ret_va = MEM32(g_esp))
#define RECOMP_RET_CLEAR() (g_ret_va = 0)
/* Set after each call made through RECOMP_ABI_CALL: the stack pointer came back at or below the slot of the return
 * address, so the callee never took it (it ran off its end, or ended in a stub) and the note is that of some call
 * inside it. A callee that really returned elsewhere took a slot above this one. */
extern RECOMP_TLS int g_ret_low;
#define RECOMP_RET_SLOT(ap) (g_ret_low = (g_esp <= (uint32_t)(ap)))
#define RECOMP_RET_ELSEWHERE(k) (!g_ret_low && g_ret_va != 0 && g_ret_va != (uint32_t)(k))
#else
#define RECOMP_RET_NOTE() ((void)0)
#define RECOMP_RET_CLEAR() ((void)0)
#define RECOMP_RET_SLOT(ap) ((void)0)
#define RECOMP_RET_ELSEWHERE(k) 0
#endif

#ifdef RECOMP_ABI_CHECK
void recomp_abi_violation_log("""),
    ("""#elif defined(RECOMP_CALL_PROFILE)
""", """#elif defined(RECOMP_ESP_CHECK)
/* The stack pointer comes back 4 to 0x204 above where the call left it. */
void recomp_esp_violation_log(uint32_t va, uint32_t esp0, uint32_t esp1, uint32_t want, uint32_t got);
extern RECOMP_TLS uint32_t g_itail_site;
#define RECOMP_ABI_CALL(va, fn) do { \\
    uint32_t _ap = g_esp, _tail = g_itail_site; \\
    g_itail_site = 0;           /* set by RECOMP_ITAIL_AT: a tail jump, the frame under it goes with it */ \\
    (fn)(); \\
    if (!_tail && (uint32_t)(g_esp - _ap - 4u) > 0x200u) \\
        recomp_esp_violation_log((va), _ap, g_esp, 0, 0); \\
} while(0)
#elif defined(RECOMP_CALL_PROFILE)
"""),
    ("""#define RECOMP_ABI_CALL(va, fn) (fn)()
#endif
""", """#define RECOMP_ABI_CALL(va, fn) (fn)()
#endif
/* Around a direct call, where the lifter knows the return address: did the callee return to it? */
#if defined(RECOMP_ESP_CHECK) && defined(RECOMP_RET_TRACK)
#define RECOMP_RET_ARM() (g_ret_va = 0)
#define RECOMP_RET_CHECK(va, k) do { \\
    if (RECOMP_RET_ELSEWHERE(k)) recomp_esp_violation_log((va), 0, 0, (k), g_ret_va); \\
} while(0)
#else
#define RECOMP_RET_ARM() ((void)0)
#define RECOMP_RET_CHECK(va, k) ((void)0)
#endif

/* A function whose code runs off its end, with no function there to go on to. */
#ifdef RECOMP_FELL_OFF_LOG
void recomp_fell_off(uint32_t start, uint32_t end);
#define RECOMP_FELL_OFF(start, end) recomp_fell_off((start), (end))
#else
#define RECOMP_FELL_OFF(start, end) ((void)0)
#endif
"""),
])
patch("tools/recomp/translator.py", [
    ("""            lines.append(f"    g_seh_ebp = ebp; {ft_name}(); return;"
                         f" /* fallthrough 0x{fallthrough_target:08X} */")
            lines.append(f"")
""", """            lines.append(f"    g_seh_ebp = ebp; {ft_name}(); return;"
                         f" /* fallthrough 0x{fallthrough_target:08X} */")
            lines.append(f"")
        elif continues_past_end:
            # Nothing to continue into: the C function would return here with
            # its frame still on the guest stack. Say so where it happens.
            lines.append(f"    RECOMP_FELL_OFF(0x{start:08X}u, 0x{end:08X}u);"
                         f" /* runs off its end */")
"""),
])
