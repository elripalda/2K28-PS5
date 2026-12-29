"""Toolkit patch (templates/runtime/recomp_types.h): a `ret` that detour code sent somewhere else, in every shape.
patch_ret_jump.py made `push F; ... ret` in detour code work when the detour was called directly and had pushed
nothing else. SOFTDRINK does it in more ways, each of which left the code after the jump unrun, the stack wrong and
every caller up to the main loop returning early:

  0x002BF8A0  jmp 0x0150E638, and there  push 0x0150E643; push 0x002BEC20; ret   (a call of 0x002BEC20; MyNFL would
              not start: "starting a new game mode will lose any unsaved data" and back to the options)
  0x002BCF60  jmp 0x01528F4F, and there  push 0x01528F66; push 0x000E5FF0; ret   (a call of 0x000E5FF0)
  0x015E548E  push 0x015E549A; push esi; push 0x0031A4B8; ret                     (a call into the middle of a
              retail function from a detour with a frame of its own; MyCareer: the game asked to leave)
  0x01563035  mov dword ptr [esp], 0x01563041; jmp 0x0010B280                     (the return address replaced: the
              wrapped function returns into the wrapper's second half; the season simulated before the draft:
              "draft preparation failed"). Also 0x0152AF43 and 0x015638A1.

In the first two the function called is retail code whose first instruction jumps to the detour, so the call was not
"into detour code"; in the third the stack pointer comes back below the call's return address, not at it; in the
fourth the callee takes its return slot, with another address in it. See the comment the patch writes for the rule.
The targets must be entries: analysis/scripts/close_targets.py finds them.
Usage: patch_ret_jump_wide.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "templates/runtime/recomp_types.h"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")


def one(a, c, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:70])
    s = s.replace(a, c)


OLD = "/* After a call into detour code: back at the call's return address (ap), the last `ret` having taken the slot under\n * it, the detour pushed an address and returned into it -- a jump. Run that target; it returns for the call. Not when\n * it returned to the call site k itself: a helper that leaves a value on its caller's stack ends the same way. */\n#ifdef RECOMP_CAVE_BASE\n#define RECOMP_RET_JUMPED(va, ap, k) do { \\\n    while ((uint32_t)(va) >= (uint32_t)(RECOMP_CAVE_BASE) && g_esp == (uint32_t)(ap) \\\n           && g_ret_va != 0 && g_ret_va != (uint32_t)(k) && g_ret_at == (uint32_t)(ap) - 4u) { \\\n        recomp_func_t _jf = recomp_lookup(g_ret_va); \\\n        if (!_jf) break; \\\n        RECOMP_RET_CLEAR(); \\\n        _jf(RECOMP_ARG); \\\n    } } while (0)\n#else\n#define RECOMP_RET_JUMPED(va, ap, k) ((void)0)\n#endif\n#else\n#define RECOMP_RET_JUMPED(va, ap, k) ((void)0)\n"
NEW = "/* After a call, a `ret` that went somewhere else than the call site and whose target has not run: run the target; it\n * returns for the call. Two ways it happens, both in detour code (at or above RECOMP_CAVE_BASE), and in each the\n * callee or the target is detour code:\n *  - the callee came back without taking its return address (the stack pointer is at or below its slot, ap) and the\n *    last `ret` took a slot below that: detour code pushed an address and returned away from it, a jump or a call in\n *    disguise (push K; push F; ret);\n *  - the callee did take its return address, from the call's own slot, but detour code had written another over it\n *    (mov [esp], K; jmp F: F returns to K, the wrapper's second half, which jumps on to the call site). K is run\n *    with the frame pointer the caller published before the call (sebp), since it ends in the caller's own code.\n * Not when the `ret` went to the call site k itself: a helper that leaves a value on its caller's stack ends the same\n * way. The work is in a function of its own, so that a call site carries only the test. [patch_ret_jump_wide.py] */\n#if defined(RECOMP_CAVE_BASE) && !defined(RECOMP_DISPATCH_H)        /* (the dispatch table's own file has no calls) */\n#if defined(_MSC_VER)\n#define RECOMP_COLD __declspec(noinline)\n#else\n#define RECOMP_COLD __attribute__((noinline, cold, unused))\n#endif\nRECOMP_COLD static void recomp_ret_jumped(RECOMP_PARAM1 uint32_t va, uint32_t ap, uint32_t k, uint32_t sebp)\n{\n    while (g_ret_va != 0 && g_ret_va != k) {\n        recomp_func_t _jf;\n        if (g_esp <= ap && g_ret_at < ap\n                && (va >= (uint32_t)(RECOMP_CAVE_BASE) || g_ret_va >= (uint32_t)(RECOMP_CAVE_BASE)))\n            ;\n        else if (g_ret_at == ap && g_ret_va >= (uint32_t)(RECOMP_CAVE_BASE))\n            g_seh_ebp = sebp;\n        else\n            break;\n        _jf = recomp_lookup(g_ret_va);\n        if (!_jf)\n            break;\n        RECOMP_RET_CLEAR();\n        _jf(RECOMP_ARG);\n    }\n}\n#define RECOMP_RET_JUMPED(va, ap, k, sebp) do { \\\n    if (g_ret_va != 0 && g_ret_va != (uint32_t)(k)) \\\n        recomp_ret_jumped(RECOMP_ARG1 (uint32_t)(va), (uint32_t)(ap), (uint32_t)(k), (uint32_t)(sebp)); \\\n    } while (0)\n#else\n#define RECOMP_RET_JUMPED(va, ap, k, sebp) ((void)0)\n#endif\n#else\n#define RECOMP_RET_JUMPED(va, ap, k, sebp) ((void)0)\n"
one(OLD, NEW)
# the two forms of RECOMP_ABI_CALL that track returns hand the macro the frame pointer the caller published
one("    uint32_t _k = MEM32(_ap); \\\n    RECOMP_RET_CLEAR(); \\\n    (fn)(RECOMP_ARG); \\\n    RECOMP_RET_JUMPED((va), _ap, _k); \\\n",
    "    uint32_t _k = MEM32(_ap), _sebp = g_seh_ebp; \\\n    RECOMP_RET_CLEAR(); \\\n    (fn)(RECOMP_ARG); \\\n    RECOMP_RET_JUMPED((va), _ap, _k, _sebp); \\\n")
one("#define RECOMP_ABI_CALL(va, fn) do { uint32_t _ap = g_esp, _k = MEM32(_ap); RECOMP_RET_CLEAR(); (fn)(RECOMP_ARG); RECOMP_RET_JUMPED((va), _ap, _k); RECOMP_RET_SLOT(_ap); } while(0)",
    "#define RECOMP_ABI_CALL(va, fn) do { uint32_t _ap = g_esp, _k = MEM32(_ap), _sebp = g_seh_ebp; RECOMP_RET_CLEAR(); (fn)(RECOMP_ARG); RECOMP_RET_JUMPED((va), _ap, _k, _sebp); RECOMP_RET_SLOT(_ap); } while(0)")
assert "RECOMP_RET_JUMPED((va), _ap, _k);" not in s
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
print("patched")

# ---- the compiled test (tools/recomp/test_ret_jump.py) gets the new shapes
t = pathlib.Path(sys.argv[1]) / "tools/recomp/test_ret_jump.py"; tb = t.read_bytes(); tcrlf = b"\r\n" in tb
s = tb.decode("utf8").replace("\r\n", "\n")
one("RECOMP_TLS uint32_t g_ret_va, g_ret_at; RECOMP_TLS int g_ret_low;",
    "RECOMP_TLS uint32_t g_ret_va, g_ret_at, g_seh_ebp; RECOMP_TLS int g_ret_low;")
one("static int failed;\n", """/* [wide] a retail function whose first instruction jumps to a detour that calls in disguise: push K; push F; ret */
static int ran_after, ran_rest; static uint32_t seen_ebp;
static void sub_002BEC20(void) { ran_original++; RECOMP_RET_NOTE(); esp += 4; }
static void sub_0150E643(void) { ran_after++; RECOMP_RET_NOTE(); esp += 4; }
static void sub_0150E638(void) { PUSH32(esp, 0x0150E643u); sub_002BEC20(); }
static void sub_002BF8A0(void) { RECOMP_RET_CLEAR(); sub_0150E638(); }
/* [wide] a detour with a frame of its own that calls into the middle of a retail function: push K; push esi; push T; ret */
static void sub_0031A4B8(void) { esp += 4; RECOMP_RET_NOTE(); esp += 4; }
static void sub_015E549A(void) { esp += 16; ran_after++; RECOMP_RET_NOTE(); esp += 4; }
static void sub_015E53FC(void) { esp -= 16; PUSH32(esp, 0x015E549Au); PUSH32(esp, 1); sub_0031A4B8(); }
/* [wide] a wrapper that writes its second half over the return address and jumps to the function it wraps:
 * mov [esp], K; jmp F. K does its work and jumps to the call site, here the rest of the caller down to its own ret */
static void sub_0010B280(void) { ran_original++; RECOMP_RET_NOTE(); esp += 4; }
static void sub_0010B95F(void) { ran_rest++; RECOMP_RET_NOTE(); esp += 4; }
static void sub_01563041(void) { ran_after++; seen_ebp = g_seh_ebp; sub_0010B95F(); }
static void sub_01563760(void) { MEM32(esp) = 0x01563041u; g_seh_ebp = 7; sub_0010B280(); }
static int failed;
""")
one("recomp_func_t recomp_lookup(uint32_t va) { return va == 0x002DAF10u ? sub_002DAF10 :",
    "recomp_func_t recomp_lookup(uint32_t va) { return va == 0x0150E643u ? sub_0150E643 : va == 0x015E549Au ? sub_015E549A : va == 0x01563041u ? sub_01563041 : va == 0x002DAF10u ? sub_002DAF10 :")
one("""    if (failed != 1) return 8;
    return 0;
""", """    if (failed != 1) return 8;
    /* [wide] the call in disguise behind a retail function's first jump: its second half runs, the stack is whole */
    ran_original = 0; esp = 2048; PUSH32(esp, 0x00200005u); RECOMP_ABI_CALL(0x002BF8A0u, sub_002BF8A0);
    if (ran_original != 1 || ran_after != 1 || esp != 2048) return 9;
    if (RECOMP_RET_ELSEWHERE(0x00200005u)) return 10;
    /* [wide] ... and from under a frame: the detour's own end runs and takes the frame down */
    esp = 2048; PUSH32(esp, 0x00200005u); RECOMP_ABI_CALL(0x015E53FCu, sub_015E53FC);
    if (ran_after != 2 || esp != 2048) return 11;
    if (RECOMP_RET_ELSEWHERE(0x00200005u)) return 12;
    /* [wide] the return address written over: the second half runs with the caller's frame pointer, then the rest of
     * the caller, whose own ret is what the call is left with (the caller sees a return elsewhere and returns) */
    ran_original = 0; esp = 2048; PUSH32(esp, 0x00200005u);                 /* the caller's own return address */
    g_seh_ebp = 0x1234; PUSH32(esp, 0x0010B95Fu); RECOMP_ABI_CALL(0x01563760u, sub_01563760);
    if (ran_original != 1 || ran_after != 3 || ran_rest != 1 || seen_ebp != 0x1234 || esp != 2048) return 13;
    if (!RECOMP_RET_ELSEWHERE(0x0010B95Fu) || g_ret_va != 0x00200005u) return 14;
    return 0;
""")
t.write_bytes((s.replace("\n", "\r\n") if tcrlf else s).encode("utf8"))
print("test extended")
