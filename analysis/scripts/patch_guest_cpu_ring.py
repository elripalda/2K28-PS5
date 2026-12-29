"""Eighteenth toolkit patch: the event ring of guest_cpu.c reports at once, and folds the priority pairs of one thread."""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/kernel/guest_cpu.c"; s = p.read_text(encoding="utf8")
s = s.replace("s_ring[512]", "s_ring[8192]").replace("& 511", "& 8191")
i = s.index("static void check_stuck_top(void)"); j = s.index("static void find_best(void) ")
s = s[:i] + """static RECOMP_TLS int t_points_top;              /* since this thread's priority was last set */
static void check_stuck_top(void)
{
    static volatile LONG told;
    LONG k, n, shown = 0, from;
    LONGLONG t;
    if (told || !stats_on())
        return;
    if (t_priority < THREAD_PRIORITY_TIME_CRITICAL || section_count()) {
        if (t_priority < THREAD_PRIORITY_TIME_CRITICAL)
            t_points_top = 0;
        return;
    }
    if (++t_points_top < 12 || InterlockedExchange(&told, 1))
        return;
    n = s_ring_n;
    t = now();
    fprintf(stderr, "  [GCPU] thread %lu stays at the top priority outside the section; events before:\\n",
            GetCurrentThreadId());
#define FOLD(k) ((k) > 0 && s_ring[(k) & 8191].what == 'P' && s_ring[((k) - 1) & 8191].what == 'P' \\
                 && s_ring[((k) + 1) & 8191].what == 'P' \\
                 && s_ring[(k) & 8191].tid == s_ring[((k) - 1) & 8191].tid \\
                 && s_ring[(k) & 8191].tid == s_ring[((k) + 1) & 8191].tid)
    for (from = n; from > 0 && n - from < 8000 && shown < 90; from--)
        shown += !FOLD(from - 1);
    for (k = from; k < n; k++)
        if (!FOLD(k))
            fprintf(stderr, "  [RING] %8.3f ms %lu %c %d section %d\\n",
                    (double)(s_ring[k & 8191].t - t) * 1000 / s_freq, s_ring[k & 8191].tid,
                    s_ring[k & 8191].what, s_ring[k & 8191].value, s_ring[k & 8191].section);
}

""" + s[j:]
p.write_text(s, encoding="utf8", newline="\n")
