"""Eleventh toolkit patch: guest_cpu.c - no overflow in the slice test; RECOMP_GUEST_CPU_STATS=1 reports every 5 s why threads kept the CPU."""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/kernel/guest_cpu.c"; s = p.read_text(encoding="utf8")
for a, c in (("""void xbox_GuestCpuPoint(void)
{
    LONG best = s_best;
    if (!t_member)
        return;
""", """/* Why scheduling points kept the CPU, per 5 s, with a waiter present. */
enum { ST_POINTS, ST_LOWER, ST_TOP, ST_IRQL, ST_SLICE, ST_GAVE, ST_BESIDE, ST_N };
static volatile LONG s_stat[ST_N];
static int stats_on(void)
{
    static int on = -1;
    if (on < 0) {
        const char *e = getenv("RECOMP_GUEST_CPU_STATS");
        on = e && *e == '1';
    }
    return on;
}
static void stat_add(int which)
{
    static volatile LONGLONG next;
    LONGLONG t;
    if (!stats_on())
        return;
    InterlockedIncrement(&s_stat[which]);
    if (which != ST_POINTS)
        return;
    t = now();
    if (t < next)
        return;
    next = t + s_freq * 5;
    fprintf(stderr, "  [GCPU] points %ld | waiter lower %ld, at top %ld, irql %ld, in slice %ld, gave %ld,"
                    " from beside %ld | me %lu pri %d state %d; owner %lu pri %d; waiting %ld best %ld\\n",
            s_stat[ST_POINTS], s_stat[ST_LOWER], s_stat[ST_TOP], s_stat[ST_IRQL], s_stat[ST_SLICE],
            s_stat[ST_GAVE], s_stat[ST_BESIDE], GetCurrentThreadId(), t_priority, t_state,
            s_owner, s_owner_priority, s_waiting, s_best);
    for (which = 0; which < ST_N; which++)
        InterlockedExchange(&s_stat[which], 0);
}

void xbox_GuestCpuPoint(void)
{
    LONG best = s_best;
    if (!t_member)
        return;
    stat_add(ST_POINTS);
"""),
("        t_state = NONE;\n        acquire();\n        return;\n    }\n    if (!s_waiting", "        stat_add(ST_BESIDE);\n        t_state = NONE;\n        acquire();\n        return;\n    }\n    if (!s_waiting"),
("""    if (!s_waiting || best < t_priority || t_priority >= THREAD_PRIORITY_TIME_CRITICAL
            || !xbox_IrqlPreemptible())
        return;
    if (best == t_priority && (now() - s_slice_start) * 1000000 < s_freq * SLICE_US)
        return;
""", """    if (!s_waiting)
        return;
    if (best < t_priority) { stat_add(ST_LOWER); return; }
    if (t_priority >= THREAD_PRIORITY_TIME_CRITICAL) { stat_add(ST_TOP); return; }
    if (!xbox_IrqlPreemptible()) { stat_add(ST_IRQL); return; }
    if (best == t_priority && now() - s_slice_start < s_freq * SLICE_US / 1000000) {
        stat_add(ST_SLICE);
        return;
    }
    stat_add(ST_GAVE);
""")):
    assert s.count(a) == 1, a[:60]; s = s.replace(a, c)
p.write_text(s, encoding="utf8", newline="\n")
