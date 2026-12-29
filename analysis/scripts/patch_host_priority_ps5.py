"""Toolkit patch (win32_compat.c, PS5): a title thread's host priority follows the priority the title gave it.

Every title thread ran round robin at 700 on one core, except a time-critical one (668). ESPN NFL 2K5 keeps a thread at
the idle priority (-15) that loops over its background jobs without ever waiting: on the console it gets the CPU only
when nothing else wants it. Here it had the main thread's priority, so when the main thread came back from a wait it
queued behind that loop until the host's time slice ended. Now: 15 -> 668, above normal -> 680..695, normal -> 700,
below -> 705..720, idle -> 732, so the host preempts as the console's scheduler would.
Apply after patch_self_thread.py. Usage: patch_host_priority_ps5.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/platform/win32_compat.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
def one(a, c):
    global s
    assert s.count(a) == 1, (s.count(a), a[:80]); s = s.replace(a, c)
one("""            if (priority >= THREAD_PRIORITY_TIME_CRITICAL)
                want = 668;
            else if (sp.sched_priority == 668)
                want = 700;             /* taken back down: back with the title */
""", """            /* [host priority] ...and every other priority in its place around the title's 700 (a smaller number
             * runs first): a thread the title keeps at idle priority, looping without a wait, must not hold the
             * core against the main thread coming back from one. */
            want = priority >= THREAD_PRIORITY_TIME_CRITICAL ? 668
                 : priority >= 3 ? 680 : priority == 2 ? 690 : priority == 1 ? 695
                 : priority == 0 ? 700
                 : priority == -1 ? 705 : priority == -2 ? 710
                 : priority > THREAD_PRIORITY_IDLE ? 720 : 732;
""")
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
print("patched")
