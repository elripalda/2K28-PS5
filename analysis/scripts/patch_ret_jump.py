"""Toolkit patch: a detour that ends in `push F; ... ret` is a jump to F.
SOFTDRINK replaces `call 0x002DAF10` with a call of 0x0150C01F, which pushes 0x002DAF10, runs its own code and returns:
into the original function, whose own `ret` then goes back to the call site. The lifted callee came back with the call's
return address still on the stack and F not run; the caller went on 4 bytes low and the game fell apart a few calls
later (crash after several plays). Every `ret` now also notes the slot it took its address from. After a direct call
into detour code (at or above RECOMP_CAVE_BASE, a build definition), if the stack pointer is back at the call's return
address and the last `ret` took the slot just below it, that `ret` was a jump: its target is run, and returns for the
call. Usage: patch_ret_jump.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "templates/runtime/recomp_types.h"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")


def one(a, c):
    global s
    assert s.count(a) == 1, (s.count(a), a[:70])
    s = s.replace(a, c)


one("""extern RECOMP_TLS uint32_t g_ret_va;
#define RECOMP_RET_NOTE() (g_ret_va = MEM32(g_esp))
""", """extern RECOMP_TLS uint32_t g_ret_va;
extern RECOMP_TLS uint32_t g_ret_at;       /* the stack slot that `ret` took its address from */
#define RECOMP_RET_NOTE() (g_ret_va = MEM32(g_esp), g_ret_at = g_esp)
""")
one("""#define RECOMP_RET_ELSEWHERE(k) (!g_ret_low && g_ret_va != 0 && g_ret_va != (uint32_t)(k))
#else
""", """#define RECOMP_RET_ELSEWHERE(k) (!g_ret_low && g_ret_va != 0 && g_ret_va != (uint32_t)(k))
/* After a call into detour code: back at the call's return address (ap), the last `ret` having taken the slot under
 * it, the detour pushed an address and returned into it -- a jump. Run that target; it returns for the call. Not when
 * it returned to the call site k itself: a helper that leaves a value on its caller's stack ends the same way. */
#ifdef RECOMP_CAVE_BASE
#define RECOMP_RET_JUMPED(va, ap, k) do { \\
    while ((uint32_t)(va) >= (uint32_t)(RECOMP_CAVE_BASE) && g_esp == (uint32_t)(ap) \\
           && g_ret_va != 0 && g_ret_va != (uint32_t)(k) && g_ret_at == (uint32_t)(ap) - 4u) { \\
        recomp_func_t _jf = recomp_lookup(g_ret_va); \\
        if (!_jf) break; \\
        RECOMP_RET_CLEAR(); \\
        _jf(); \\
    } } while (0)
#else
#define RECOMP_RET_JUMPED(va, ap, k) ((void)0)
#endif
#else
#define RECOMP_RET_JUMPED(va, ap, k) ((void)0)
""")
one("""    RECOMP_RET_CLEAR(); \\
    (fn)(); \\
    RECOMP_RET_SLOT(_ap); \\
""", """    uint32_t _k = MEM32(_ap); \\
    RECOMP_RET_CLEAR(); \\
    (fn)(); \\
    RECOMP_RET_JUMPED((va), _ap, _k); \\
    RECOMP_RET_SLOT(_ap); \\
""")
one("""#define RECOMP_ABI_CALL(va, fn) do { uint32_t _ap = g_esp; RECOMP_RET_CLEAR(); (fn)(); RECOMP_RET_SLOT(_ap); } while(0)
""", """#define RECOMP_ABI_CALL(va, fn) do { uint32_t _ap = g_esp, _k = MEM32(_ap); RECOMP_RET_CLEAR(); (fn)(); RECOMP_RET_JUMPED((va), _ap, _k); RECOMP_RET_SLOT(_ap); } while(0)
""")
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
