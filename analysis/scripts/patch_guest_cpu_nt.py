"""Thirteenth toolkit patch: guest_cpu.c follows the console kernel's rules more closely.
- a thread that yielded or used up its slice does not preempt; only one that woke from a wait does
- a yield hands over to the best waiter whatever its priority, for a full quantum
- threads of the top priority share it by quantum
- a wait that is already satisfied, or a host lock held for an instant, does not give the CPU up"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/kernel/guest_cpu.c"; s = p.read_text(encoding="utf8")
def r(a, c):
    global s
    assert s.count(a) == 1, (a[:70], s.count(a)); s = s.replace(a, c)
r("""enum { MAX_WAITERS = 64, SLICE_US = 2000, BESIDE_HIGHER_MS = 2, BESIDE_EQUAL_MS = 20 };
""", """enum { MAX_WAITERS = 64, SLICE_US = 2000, QUANTUM_US = 20000, BESIDE_HIGHER_MS = 2, BESIDE_EQUAL_MS = 20 };
""")
r("unsigned order; HANDLE wake; } Waiter;", "unsigned order; HANDLE wake; int woke; } Waiter;")
r("""static volatile LONG s_best = -1000;             /* highest priority waiting */
""", """static volatile LONG s_best = -1000;             /* highest priority waiting */
static volatile LONG s_best_woke = -1000;        /* the same, of those that woke from a wait */
""")
r(""" *   - between two kernel calls, at once to a waiter of higher priority, and
 *     after a time slice to one of its own,
 *   - when it lowers its priority below, or to that of, a waiter.
 * It then goes to the waiter of highest priority, first come first served
 * among equals. A thread at the top priority or at DISPATCH_LEVEL keeps it.
""", """ *   - between two kernel calls: at once to a waiter of higher priority that
 *     has just woken; after a short slice to one of its own priority; after a
 *     quantum to any waiter that is not lower,
 *   - when it lowers its priority below, or to that of, a waiter,
 *   - when it yields: then even to a waiter of lower priority, which keeps the
 *     CPU for a quantum. The audio code above yields when it finds the section
 *     taken, for the other thread to leave it; taking the CPU back at that
 *     thread's next kernel call caught it halfway, and the swap followed.
 * It then goes to the waiter of highest priority, first come first served
 * among equals. A thread at DISPATCH_LEVEL keeps it.
""")
r("    LONG best = -1000, i;\n    for (i = 0; i < s_waiting; i++)\n        if (s_waiters[i].priority > best)\n            best = s_waiters[i].priority;\n    s_best = best;\n",
"""    LONG best = -1000, woke = -1000, i;
    for (i = 0; i < s_waiting; i++) {
        if (s_waiters[i].priority > best)
            best = s_waiters[i].priority;
        if (s_waiters[i].woke && s_waiters[i].priority > woke)
            woke = s_waiters[i].priority;
    }
    s_best = best;
    s_best_woke = woke;
""")
r("static void acquire(void)\n{", "/* woke: back from a wait, so entitled to preempt a lower thread. */\nstatic void acquire_as(int woke)\n{")
r("    s_waiters[s_waiting].wake = t_wake;\n", "    s_waiters[s_waiting].wake = t_wake;\n    s_waiters[s_waiting].woke = woke;\n")
r("&& (mine > s_owner_priority || (mine == s_owner_priority && waited >= BESIDE_EQUAL_MS))) {",
  "&& ((woke && mine > s_owner_priority) || (mine >= s_owner_priority && waited >= BESIDE_EQUAL_MS))) {")
r("static int release(void) ", "static void acquire(void) { acquire_as(1); }\n\nstatic int release(void) ")
r("    if (best < t_priority) { stat_add(ST_LOWER); return; }\n    if (t_priority >= THREAD_PRIORITY_TIME_CRITICAL) { stat_add(ST_TOP); return; }\n",
  "    if (best < t_priority) { stat_add(ST_LOWER); return; }\n")
i = s.index("    if (best == t_priority && now() - s_slice_start"); j = s.index("    stat_add(ST_GAVE);\n", i)
s = s[:i] + """    if (s_best_woke <= t_priority) {
        int top = t_priority >= THREAD_PRIORITY_TIME_CRITICAL;
        LONGLONG slice = best == t_priority && !top ? SLICE_US : QUANTUM_US;
        if (now() - s_slice_start < s_freq * slice / 1000000) {
            stat_add(top ? ST_TOP : ST_SLICE);
            return;
        }
    }
""" + s[j:]
r("    stat_add(ST_GAVE);\n    release();\n    acquire();\n", "    stat_add(ST_GAVE);\n    release();\n    acquire_as(0);\n")
r("        if (s_waiters[i].tid == tid)\n            s_waiters[i].priority = priority;\n", "        if (s_waiters[i].tid == tid) {\n            if (priority > s_waiters[i].priority)\n                s_waiters[i].woke = 1;\n            s_waiters[i].priority = priority;\n        }\n")
r("BOOL  WINAPI xbox_gc_SwitchToThread(void) { AWAY(BOOL, SwitchToThread()); }", """BOOL  WINAPI xbox_gc_SwitchToThread(void)
{
    if (t_state == OWNER && !s_waiting)          /* nobody to yield to */
        return SwitchToThread();
    if (release())
        acquire_as(0);
    return TRUE;
}""")
for f, args in (("WaitForSingleObject", "h"), ("WaitForMultipleObjects", "n, h, all")):
    r("    AWAY(DWORD, %s(%s, ms));" % (f, args), "    {\n        DWORD ready = %s(%s, 0);\n        if (ready != WAIT_TIMEOUT)\n            return ready;\n    }\n    AWAY(DWORD, %s(%s, ms));" % (f, args, f, args))
    r("    AWAY(DWORD, %sEx(%s, ms, a));" % (f, args), "    {\n        DWORD ready = %sEx(%s, 0, a);\n        if (ready != WAIT_TIMEOUT || !ms)\n            return ready;\n    }\n    AWAY(DWORD, %sEx(%s, ms, a));" % (f, args, f, args))
r("""    int away;
    if (TryEnterCriticalSection(cs))
        return;
    away = release();
""", """    int away, i;
    /* Most are the runtime's own, held for an instant. */
    for (i = 0; i < 200; i++) {
        if (TryEnterCriticalSection(cs))
            return;
        YieldProcessor();
    }
    away = release();
""")
p.write_text(s, encoding="utf8", newline="\n")
