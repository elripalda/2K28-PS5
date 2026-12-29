"""Fifteenth toolkit patch: guest_cpu.c - a yield goes to a thread of the same or higher priority only,
and a runtime lock held by the interrupt thread does not let a lower guest thread in."""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/kernel/guest_cpu.c"; s = p.read_text(encoding="utf8")
def r(a, c):
    global s
    assert s.count(a) == 1, (a[:70], s.count(a)); s = s.replace(a, c)
r(""" *   - when it yields: then even to a waiter of lower priority, which keeps the
 *     CPU for a quantum. The audio code above yields when it finds the section
 *     taken, for the other thread to leave it; taking the CPU back at that
 *     thread's next kernel call caught it halfway, and the swap followed.
""", """ *   - when it yields, to a waiter that is not lower. The audio code above
 *     yields when it enters its section a second time; a lower thread let in
 *     there enters the section too, and the swap follows.
""")
r("""    if (t_state == OWNER && !s_waiting)          /* nobody to yield to */
        return SwitchToThread();
""", """    if (t_state == OWNER && (!s_waiting || s_best < t_priority)) {   /* nobody to yield to */
        SwitchToThread();                        /* the runtime's own threads */
        return FALSE;
    }
""")
r("""        YieldProcessor();
    }
    away = release();
""", """        YieldProcessor();
    }
    /* Then, most likely, the interrupt thread has it, which on the console
     * would have interrupted this one: no other guest thread would run. Only
     * if that lasts is the holder a guest thread waiting for the CPU. */
    if (t_state == OWNER) {
        LONGLONG until = now() + s_freq * QUANTUM_US / 1000000;
        while (now() < until) {
            if (TryEnterCriticalSection(cs))
                return;
            SwitchToThread();
        }
    }
    away = release();
""")
p.write_text(s, encoding="utf8", newline="\n")
