"""Sixteenth toolkit patch: guest_cpu.c - xbox_GuestCpuSetSection(va): counter of a section the title protects by raising its priority.
Also RECOMP_NET_LINK=0: the network cable is not plugged in."""
import sys, pathlib
R = pathlib.Path(sys.argv[1])
def sub(rel, *pairs):
    p = R / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, a[:80], s.count(a)); s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
sub("src/kernel/guest_cpu.h",
("void  xbox_GuestCpuPriority(DWORD tid, int priority);   /* after SetThreadPriority */\n", "void  xbox_GuestCpuPriority(DWORD tid, int priority);   /* after SetThreadPriority */\nvoid  xbox_GuestCpuSetSection(uint32_t counter_va);     /* see guest_cpu.c */\n"),
("static inline void xbox_GuestCpuPoint(void) { }\n", "static inline void xbox_GuestCpuPoint(void) { }\nstatic inline void xbox_GuestCpuSetSection(uint32_t va) { (void)va; }\n"))
sub("src/kernel/guest_cpu.c",
("/* woke: back from a wait,", """/* A section the title makes atomic by raising its priority, by the address of
 * the counter it keeps of the threads inside. ESPN NFL 2K5 counts itself in and
 * then makes four kernel calls before the priority is up. A switch there is
 * very unlikely on the console, where any instruction may be the last one; here
 * kernel calls are the only places to switch, and it happened all the time. The
 * other thread then entered as the second, and the first left without putting
 * its priority back. So while the counter is up a thread keeps the CPU against
 * waiters below the top priority, for as long as those calls can take. */
extern ptrdiff_t g_xbox_mem_offset;
static uint32_t s_section_va;
void xbox_GuestCpuSetSection(uint32_t counter_va) { s_section_va = counter_va; }

static int entering_section(void)
{
    static RECOMP_TLS LONGLONG since;
    LONGLONG t;
    if (!s_section_va || !*(volatile uint32_t *)((uintptr_t)s_section_va + g_xbox_mem_offset)) {
        since = 0;
        return 0;
    }
    if (s_best >= THREAD_PRIORITY_TIME_CRITICAL)
        return 0;
    t = now();
    if (!since)
        since = t;
    return t - since < s_freq * SLICE_US / 1000000;
}

/* woke: back from a wait,"""),
("    stat_add(ST_GAVE);\n", "    if (entering_section())\n        return;\n    stat_add(ST_GAVE);\n"),
("    if (!s_waiting)\n        return;\n    if (best < t_priority)", "    if (!s_waiting) {\n        entering_section();                      /* restarts its clock */\n        return;\n    }\n    if (best < t_priority)"))
b = (R / "src/kernel/kernel_bridge.c").read_text(encoding="utf8")
sub("src/kernel/kernel_bridge.c", ("    g_eax = (uint32_t)xbox_PhyGetLinkState((BOOLEAN)STACK_ARG(0));\n", """    /* RECOMP_NET_LINK=0: no cable. With one, a title waits for an address that
     * no DHCP server will give it (ESPN NFL 2K5: 20 s before its first file). */
    static int link = -1;
    if (link < 0) {
        const char *e = getenv("RECOMP_NET_LINK");
        link = !(e && *e == '0');
    }
    g_eax = link ? (uint32_t)xbox_PhyGetLinkState((BOOLEAN)STACK_ARG(0)) : 0;
"""))
