"""Nineteenth toolkit patch: guest_cpu.c - a waiter entitled to the CPU takes it over from a thread that makes no kernel call
(real preemption: one host core, strict host priorities) instead of running beside it and waiting again at its next kernel call."""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/kernel/guest_cpu.c"; s = p.read_text(encoding="utf8")
def r(a, c):
    global s
    assert s.count(a) == 1, (a[:70], s.count(a)); s = s.replace(a, c)
r(""" * console's timer would interrupt it. A waiter entitled to the CPU therefore
 * stops waiting after a while and runs beside it ("beside"); with every guest
 * thread on one host core that is an ordinary preemption.
""", """ * console's timer would interrupt it. A waiter entitled to the CPU therefore
 * takes it over after a moment. Every guest thread is on one host core with its
 * priority boost off, so the host runs the new owner and not the old one, as
 * the console would; the old one finds out at its next kernel call and queues.
""")
r("BESIDE_HIGHER_MS = 2, BESIDE_EQUAL_MS = 20 }", "BESIDE_HIGHER_MS = 1, BESIDE_EQUAL_MS = 20, LOCK_US = 3000 }")
r("            t_priority = mine;\n            t_state = BESIDE;\n", "            t_priority = mine;\n            t_state = OWNER;\n            s_owner = me;\n            s_owner_priority = mine;\n            s_slice_start = now();\n")
r("            LONG n;\n            remove_waiter(i);\n", "            LONG n;\n            DWORD from = s_owner;\n            int from_priority = s_owner_priority;\n            remove_waiter(i);\n")
r("guest thread %lu (priority %d) ran beside %lu (priority %d),", "guest thread %lu (priority %d) took the CPU from %lu (priority %d),")
r("                        me, mine, s_owner, s_owner_priority, n);", "                        me, mine, from, from_priority, n);")
r("        AcquireSRWLockExclusive(&s_lock);\n        hand_over();\n", "        AcquireSRWLockExclusive(&s_lock);\n        if (s_owner == GetCurrentThreadId())     /* not taken over meanwhile */\n            hand_over();\n")
r("        acquire();\n        return;\n    }\n    if (!s_waiting) {", "        acquire();\n        return;\n    }\n    if (s_owner != GetCurrentThreadId()) {       /* preempted some time ago */\n        stat_add(ST_BESIDE);\n        t_state = NONE;\n        acquire_as(0);\n        return;\n    }\n    if (!s_waiting) {")
r("    t_member = 1;\n    acquire();\n", "    t_member = 1;\n    SetThreadPriorityBoost(GetCurrentThread(), TRUE);       /* TRUE = no boost */\n    acquire();\n")
r("s_freq * QUANTUM_US / 1000000;\n        while", "s_freq * LOCK_US / 1000000;\n        while")
p.write_text(s, encoding="utf8", newline="\n")
