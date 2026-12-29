"""Seventeenth toolkit patch: a suspended thread parks where it lost the CPU, not while entering the title's section; event ring of the scheduler,
printed once if a thread stays at the top priority outside the section (RECOMP_GUEST_CPU_STATS=1)."""
import sys, pathlib
R = pathlib.Path(sys.argv[1])
def sub(rel, *pairs):
    p = R / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, a[:80], s.count(a)); s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
sub("src/kernel/kernel_bridge.c", ("""    if (t_dispatch_depth == 0 && t_guest_cs_held <= 0 && xbox_IrqlPreemptible())
        xbox_ThreadSafePoint();
    if (t_dispatch_depth == 0)
        xbox_GuestCpuPoint();
""", """    /* In this order: a thread suspended while it waited for the CPU parks here,
     * as if it had never got it, and not some way further on. */
    if (t_dispatch_depth == 0)
        xbox_GuestCpuPoint();
    if (t_dispatch_depth == 0 && t_guest_cs_held <= 0 && xbox_IrqlPreemptible()
            && !xbox_GuestCpuEntering())
        xbox_ThreadSafePoint();
"""))
sub("src/kernel/guest_cpu.h",
("void  xbox_GuestCpuSetSection(uint32_t counter_va);     /* see guest_cpu.c */\n", "void  xbox_GuestCpuSetSection(uint32_t counter_va);     /* see guest_cpu.c */\nint   xbox_GuestCpuEntering(void);\nvoid  xbox_GuestCpuNote(int what, int value);\n"),
("static inline void xbox_GuestCpuSetSection(uint32_t va) { (void)va; }\n", "static inline void xbox_GuestCpuSetSection(uint32_t va) { (void)va; }\nstatic inline int  xbox_GuestCpuEntering(void) { return 0; }\nstatic inline void xbox_GuestCpuNote(int what, int value) { (void)what; (void)value; }\n"))
sub("src/kernel/kernel_thread.c", ("        WaitForSingleObject(s_suspend[i].go, INFINITE);\n", "        xbox_GuestCpuNote('Z', n);\n        WaitForSingleObject(s_suspend[i].go, INFINITE);\n        xbox_GuestCpuNote('z', 0);\n"))
sub("src/kernel/guest_cpu.c",
("static LONGLONG now(void) {", "extern ptrdiff_t g_xbox_mem_offset;\nstatic uint32_t s_section_va;\nstatic int stats_on(void);\nstatic LONGLONG now(void) {"),
("extern ptrdiff_t g_xbox_mem_offset;\nstatic uint32_t s_section_va;\nvoid xbox_GuestCpuSetSection", "void xbox_GuestCpuSetSection"),
("static void find_best(void) ", """/* The last events, for working out how a thread came by its priority:
 * P priority set, G gave way, A got the CPU, B runs beside, R let go to wait,
 * Z parked by a suspend, z resumed. */
static struct { LONGLONG t; DWORD tid; int what, value, section; } s_ring[512];
static volatile LONG s_ring_n;
static int section_count(void)
{
    return s_section_va ? *(volatile int *)((uintptr_t)s_section_va + g_xbox_mem_offset) : 0;
}
void xbox_GuestCpuNote(int what, int value)
{
    LONG i;
    if (!stats_on() || !t_member)
        return;
    i = (InterlockedIncrement(&s_ring_n) - 1) & 511;
    s_ring[i].t = now(); s_ring[i].tid = GetCurrentThreadId();
    s_ring[i].what = what; s_ring[i].value = value; s_ring[i].section = section_count();
}
static void check_stuck_top(void)
{
    static RECOMP_TLS LONGLONG since;
    static volatile LONG told;
    static LONGLONG newest;
    LONG k, n;
    if (told || !stats_on())
        return;
    if (t_priority < THREAD_PRIORITY_TIME_CRITICAL || section_count()) {
        since = 0;
        return;
    }
    if (!since) {
        since = now();
        n = s_ring_n;
        newest = n;
        return;
    }
    if (now() - since < s_freq / 200 || InterlockedExchange(&told, 1))
        return;
    n = s_ring_n;
    fprintf(stderr, "  [GCPU] thread %lu stays at the top priority outside the section; events before:\\n",
            GetCurrentThreadId());
    for (k = n > 120 ? n - 120 : 0; k < n; k++)
        fprintf(stderr, "  [RING] %8.3f ms %lu %c %d section %d\\n",
                (double)(s_ring[k & 511].t - since) * 1000 / s_freq, s_ring[k & 511].tid,
                s_ring[k & 511].what, s_ring[k & 511].value, s_ring[k & 511].section);
}

static void find_best(void) """),
("/* woke: back from a wait,", """int xbox_GuestCpuEntering(void)
{
    return t_member && t_priority < THREAD_PRIORITY_TIME_CRITICAL && entering_section();
}

/* woke: back from a wait,"""),
("        s_slice_start = now();\n        t_state = OWNER;\n        ReleaseSRWLockExclusive(&s_lock);\n        return;\n", "        s_slice_start = now();\n        t_state = OWNER;\n        ReleaseSRWLockExclusive(&s_lock);\n        xbox_GuestCpuNote('A', t_priority);\n        return;\n"),
("            ReleaseSRWLockExclusive(&s_lock);\n            n = InterlockedIncrement(&s_beside_count);\n", "            ReleaseSRWLockExclusive(&s_lock);\n            xbox_GuestCpuNote('B', mine);\n            n = InterlockedIncrement(&s_beside_count);\n"),
("    t_priority = GetThreadPriority(GetCurrentThread());\n    t_state = OWNER;\n}", "    t_priority = GetThreadPriority(GetCurrentThread());\n    t_state = OWNER;\n    xbox_GuestCpuNote('A', t_priority);\n}"),
("    if (t_state == NONE)\n        return 0;\n", "    if (t_state == NONE)\n        return 0;\n    xbox_GuestCpuNote('R', t_priority);\n"),
("    stat_add(ST_GAVE);\n", "    stat_add(ST_GAVE);\n    xbox_GuestCpuNote('G', best);\n"),
("    stat_add(ST_POINTS);\n", "    stat_add(ST_POINTS);\n    check_stuck_top();\n"),
("        int lowered = priority < t_priority;\n", "        int lowered = priority < t_priority;\n        xbox_GuestCpuNote('P', priority);\n"))
