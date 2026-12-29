"""Ninth toolkit patch (Windows, RECOMP_GUEST_CPU=1): one guest thread runs at a time, chosen as the console's kernel does.
Apply after patch_priority_yield.py and patch_suspend.py."""
import sys, pathlib
R = pathlib.Path(sys.argv[1])
def sub(rel, *pairs):
    p = R / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, a[:80], s.count(a)); s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
(R / "src/kernel/guest_cpu.h").write_text('''/*
 * guest_cpu.h - the console's one CPU (RECOMP_GUEST_CPU=1; see guest_cpu.c)
 *
 * Included from kernel.h. The macros at the end send this directory's blocking
 * host calls through versions that give the guest CPU up while they wait.
 */
#ifndef XBOX_GUEST_CPU_H
#define XBOX_GUEST_CPU_H

#if defined(_WIN32)
int   xbox_GuestCpuOn(void);
void  xbox_GuestCpuJoin(void);                          /* this host thread now runs a guest thread */
void  xbox_GuestCpuPart(void);
void  xbox_GuestCpuPoint(void);                         /* between two kernel calls: give way if due */
void  xbox_GuestCpuPriority(DWORD tid, int priority);   /* after SetThreadPriority */

void  WINAPI xbox_gc_Sleep(DWORD ms);
DWORD WINAPI xbox_gc_SleepEx(DWORD ms, BOOL alertable);
BOOL  WINAPI xbox_gc_SwitchToThread(void);
DWORD WINAPI xbox_gc_WaitForSingleObject(HANDLE h, DWORD ms);
DWORD WINAPI xbox_gc_WaitForSingleObjectEx(HANDLE h, DWORD ms, BOOL alertable);
DWORD WINAPI xbox_gc_WaitForMultipleObjects(DWORD n, const HANDLE *h, BOOL all, DWORD ms);
DWORD WINAPI xbox_gc_WaitForMultipleObjectsEx(DWORD n, const HANDLE *h, BOOL all, DWORD ms, BOOL alertable);
void  WINAPI xbox_gc_EnterCriticalSection(CRITICAL_SECTION *cs);
void  WINAPI xbox_gc_ExitThread(DWORD code);

#if !defined(XBOX_GUEST_CPU_IMPLEMENTATION)
#define Sleep(ms)                                xbox_gc_Sleep(ms)
#define SleepEx(ms, a)                           xbox_gc_SleepEx(ms, a)
#define SwitchToThread()                         xbox_gc_SwitchToThread()
#define WaitForSingleObject(h, ms)               xbox_gc_WaitForSingleObject(h, ms)
#define WaitForSingleObjectEx(h, ms, a)          xbox_gc_WaitForSingleObjectEx(h, ms, a)
#define WaitForMultipleObjects(n, h, all, ms)    xbox_gc_WaitForMultipleObjects(n, h, all, ms)
#define WaitForMultipleObjectsEx(n, h, all, ms, a) xbox_gc_WaitForMultipleObjectsEx(n, h, all, ms, a)
#define EnterCriticalSection(cs)                 xbox_gc_EnterCriticalSection(cs)
#define ExitThread(code)                         xbox_gc_ExitThread(code)
#endif
#else
static inline int  xbox_GuestCpuOn(void) { return 0; }
static inline void xbox_GuestCpuJoin(void) { }
static inline void xbox_GuestCpuPart(void) { }
static inline void xbox_GuestCpuPoint(void) { }
#endif

#endif
''', encoding="utf8", newline="\n")
(R / "src/kernel/guest_cpu.c").write_text('''/*
 * guest_cpu.c - the console's one CPU
 *
 * The Xbox runs one guest thread at a time, the one of highest priority, and
 * titles depend on it without saying so. ESPN NFL 2K5's audio code makes a
 * section atomic by raising itself to the top priority, and keeps the priority
 * to go back to in a single global: two threads in that section at once leave
 * each with the other's priority, and the game stops.
 *
 * Pinning the guest threads to one host core comes close, but the host
 * schedules by its own rules: it boosts starved threads, and lets another in
 * whenever a thread touches a lock of the runtime's.
 *
 * So a guest thread owns the CPU while it runs and gives it up
 *   - while it blocks in the host (the wrappers in guest_cpu.h),
 *   - between two kernel calls, at once to a waiter of higher priority, and
 *     after a time slice to one of its own,
 *   - when it lowers its priority below, or to that of, a waiter.
 * It then goes to the waiter of highest priority, first come first served
 * among equals. A thread at the top priority or at DISPATCH_LEVEL keeps it.
 *
 * A thread that makes no kernel call reaches none of these points, where the
 * console's timer would interrupt it. A waiter entitled to the CPU therefore
 * stops waiting after a while and runs beside it ("beside"); with every guest
 * thread on one host core that is an ordinary preemption.
 *
 * Interrupts and deferred routines do not take part: they preempt.
 */
#define XBOX_GUEST_CPU_IMPLEMENTATION
#include "kernel.h"
#include "xbox_memory_layout.h"
#include <stdio.h>
#include <stdlib.h>

#if defined(_WIN32)
enum { MAX_WAITERS = 64, SLICE_US = 2000, BESIDE_HIGHER_MS = 2, BESIDE_EQUAL_MS = 20 };
enum { NONE, OWNER, BESIDE };

typedef struct { DWORD tid; int priority; unsigned order; HANDLE wake; } Waiter;

extern int xbox_IrqlPreemptible(void);

static SRWLOCK s_lock = SRWLOCK_INIT;
static DWORD s_owner;                            /* thread id, 0 = free */
static int s_owner_priority;
static Waiter s_waiters[MAX_WAITERS];
static volatile LONG s_waiting;
static volatile LONG s_best = -1000;             /* highest priority waiting */
static unsigned s_order;
static LONGLONG s_slice_start, s_freq;
static volatile LONG s_beside_count;

static RECOMP_TLS int t_member, t_state, t_priority;
static RECOMP_TLS HANDLE t_wake;

int xbox_GuestCpuOn(void)
{
    static int on = -1;
    if (on < 0) {
        const char *e = getenv("RECOMP_GUEST_CPU");
        on = e && *e == '1';
        if (on)
            fprintf(stderr, "  [KERNEL] one guest CPU: threads run one at a time, by priority\\n");
    }
    return on;
}

static LONGLONG now(void) { LARGE_INTEGER t; QueryPerformanceCounter(&t); return t.QuadPart; }

static void find_best(void)                      /* lock held */
{
    LONG best = -1000, i;
    for (i = 0; i < s_waiting; i++)
        if (s_waiters[i].priority > best)
            best = s_waiters[i].priority;
    s_best = best;
}

static void remove_waiter(int i)                 /* lock held */
{
    s_waiters[i] = s_waiters[s_waiting - 1];
    InterlockedDecrement(&s_waiting);
    find_best();
}

static void hand_over(void)                      /* lock held; the caller gives it up */
{
    int i, pick = -1;
    for (i = 0; i < s_waiting; i++)
        if (pick < 0 || s_waiters[i].priority > s_waiters[pick].priority
                || (s_waiters[i].priority == s_waiters[pick].priority
                    && (int)(s_waiters[i].order - s_waiters[pick].order) < 0))
            pick = i;
    if (pick < 0) {
        s_owner = 0;
        return;
    }
    s_owner = s_waiters[pick].tid;
    s_owner_priority = s_waiters[pick].priority;
    s_slice_start = now();
    SetEvent(s_waiters[pick].wake);
    remove_waiter(pick);
}

static void acquire(void)
{
    DWORD me = GetCurrentThreadId(), waited = 0;
    if (!t_member || t_state != NONE)
        return;
    t_priority = GetThreadPriority(GetCurrentThread());
    AcquireSRWLockExclusive(&s_lock);
    if (!s_owner) {
        s_owner = me;
        s_owner_priority = t_priority;
        s_slice_start = now();
        t_state = OWNER;
        ReleaseSRWLockExclusive(&s_lock);
        return;
    }
    if (s_waiting == MAX_WAITERS) {
        ReleaseSRWLockExclusive(&s_lock);
        t_state = BESIDE;
        return;
    }
    s_waiters[s_waiting].tid = me;
    s_waiters[s_waiting].priority = t_priority;
    s_waiters[s_waiting].order = s_order++;
    s_waiters[s_waiting].wake = t_wake;
    InterlockedIncrement(&s_waiting);
    find_best();
    ReleaseSRWLockExclusive(&s_lock);

    while (WaitForSingleObject(t_wake, BESIDE_HIGHER_MS) != WAIT_OBJECT_0) {
        int i, mine;
        waited += BESIDE_HIGHER_MS;
        AcquireSRWLockExclusive(&s_lock);
        if (s_owner == me) {                     /* handed over just now */
            ReleaseSRWLockExclusive(&s_lock);
            WaitForSingleObject(t_wake, INFINITE);
            break;
        }
        for (i = 0; i < s_waiting && s_waiters[i].tid != me; i++)
            ;
        mine = i < s_waiting ? s_waiters[i].priority : t_priority;
        if (i < s_waiting && s_owner_priority < THREAD_PRIORITY_TIME_CRITICAL
                && (mine > s_owner_priority || (mine == s_owner_priority && waited >= BESIDE_EQUAL_MS))) {
            LONG n;
            remove_waiter(i);
            t_priority = mine;
            t_state = BESIDE;
            ReleaseSRWLockExclusive(&s_lock);
            n = InterlockedIncrement(&s_beside_count);
            if (n <= 3 || n % 5000 == 0)
                fprintf(stderr, "  [KERNEL] guest thread %lu (priority %d) ran beside %lu (priority %d),"
                                " which makes no kernel call (#%ld)\\n",
                        me, mine, s_owner, s_owner_priority, n);
            return;
        }
        ReleaseSRWLockExclusive(&s_lock);
    }
    t_priority = GetThreadPriority(GetCurrentThread());
    t_state = OWNER;
}

static int release(void)                         /* 1 if there is something to take back */
{
    if (t_state == NONE)
        return 0;
    if (t_state == OWNER) {
        AcquireSRWLockExclusive(&s_lock);
        hand_over();
        ReleaseSRWLockExclusive(&s_lock);
    }
    t_state = NONE;
    return 1;
}

void xbox_GuestCpuJoin(void)
{
    if (!xbox_GuestCpuOn() || t_member)
        return;
    if (!s_freq) {
        LARGE_INTEGER f;
        QueryPerformanceFrequency(&f);
        s_freq = f.QuadPart;
    }
    t_wake = CreateEventW(NULL, FALSE, FALSE, NULL);
    if (!t_wake)
        return;
    t_member = 1;
    acquire();
}

void xbox_GuestCpuPart(void)
{
    release();
    if (t_member) {
        t_member = 0;
        CloseHandle(t_wake);
        t_wake = NULL;
    }
}

void xbox_GuestCpuPoint(void)
{
    LONG best = s_best;
    if (!t_member)
        return;
    if (t_state == BESIDE) {                     /* a turn of its own from here on */
        t_state = NONE;
        acquire();
        return;
    }
    if (!s_waiting || best < t_priority || t_priority >= THREAD_PRIORITY_TIME_CRITICAL
            || !xbox_IrqlPreemptible())
        return;
    if (best == t_priority && (now() - s_slice_start) * 1000000 < s_freq * SLICE_US)
        return;
    release();
    acquire();
}

void xbox_GuestCpuPriority(DWORD tid, int priority)
{
    int i;
    if (!xbox_GuestCpuOn())
        return;
    AcquireSRWLockExclusive(&s_lock);
    if (s_owner == tid)
        s_owner_priority = priority;
    for (i = 0; i < s_waiting; i++)
        if (s_waiters[i].tid == tid)
            s_waiters[i].priority = priority;
    find_best();
    ReleaseSRWLockExclusive(&s_lock);
    if (t_member && tid == GetCurrentThreadId()) {
        int lowered = priority < t_priority;
        t_priority = priority;
        if (lowered)                             /* the slice is over for an equal, too */
            s_slice_start = 0;
    }
}

#define AWAY(type, call) do { int away_ = release(); type r_ = (call); \\
        DWORD e_ = GetLastError(); if (away_) acquire(); SetLastError(e_); return r_; } while (0)

void WINAPI xbox_gc_Sleep(DWORD ms)
{
    int away = release();
    Sleep(ms);
    if (away)
        acquire();
}
DWORD WINAPI xbox_gc_SleepEx(DWORD ms, BOOL a) { AWAY(DWORD, SleepEx(ms, a)); }
BOOL  WINAPI xbox_gc_SwitchToThread(void) { AWAY(BOOL, SwitchToThread()); }
DWORD WINAPI xbox_gc_WaitForSingleObject(HANDLE h, DWORD ms)
{
    if (!ms)
        return WaitForSingleObject(h, 0);
    AWAY(DWORD, WaitForSingleObject(h, ms));
}
DWORD WINAPI xbox_gc_WaitForSingleObjectEx(HANDLE h, DWORD ms, BOOL a)
{
    if (!ms && !a)
        return WaitForSingleObject(h, 0);
    AWAY(DWORD, WaitForSingleObjectEx(h, ms, a));
}
DWORD WINAPI xbox_gc_WaitForMultipleObjects(DWORD n, const HANDLE *h, BOOL all, DWORD ms)
{
    if (!ms)
        return WaitForMultipleObjects(n, h, all, 0);
    AWAY(DWORD, WaitForMultipleObjects(n, h, all, ms));
}
DWORD WINAPI xbox_gc_WaitForMultipleObjectsEx(DWORD n, const HANDLE *h, BOOL all, DWORD ms, BOOL a)
{
    if (!ms && !a)
        return WaitForMultipleObjects(n, h, all, 0);
    AWAY(DWORD, WaitForMultipleObjectsEx(n, h, all, ms, a));
}
void WINAPI xbox_gc_EnterCriticalSection(CRITICAL_SECTION *cs)
{
    int away;
    if (TryEnterCriticalSection(cs))
        return;
    away = release();
    EnterCriticalSection(cs);
    if (away)
        acquire();
}
void WINAPI xbox_gc_ExitThread(DWORD code)
{
    xbox_GuestCpuPart();
    xbox_ForgetSuspendCount();
    ExitThread(code);
}
#endif
''', encoding="utf8", newline="\n")
sub("src/kernel/CMakeLists.txt", ("    kernel_thread.c\n", "    kernel_thread.c\n    guest_cpu.c\n"))
sub("src/kernel/kernel.h", ("#ifdef __cplusplus\n}\n#endif\n\n#endif /* XBOX_KERNEL_H */", "#ifdef __cplusplus\n}\n#endif\n\n#include \"guest_cpu.h\"\n\n#endif /* XBOX_KERNEL_H */"))
s = (R / "src/kernel/kernel_bridge.c").read_text(encoding="utf8")
i = s.index("    /* The console's scheduler looks for another ready thread at or above the"); i = s.rindex("#if defined(_WIN32)", 0, i); j = s.index("#endif\n", i)
yielding = s[i:j]
sub("src/kernel/kernel_bridge.c",
(yielding, yielding.replace("        Sleep(0);\n", "        if (!xbox_GuestCpuOn())\n            (Sleep)(0);\n    xbox_GuestCpuPriority(GetThreadId(host), want);\n").replace("if (want < prev && GetThreadId(host) == GetCurrentThreadId())\n", "if (want < prev && GetThreadId(host) == GetCurrentThreadId()) {\n").replace("            (Sleep)(0);\n", "            (Sleep)(0);\n    }\n")),
("void guest_cpu_join(void)\n{\n    t_guest_thread = 1;\n", "void guest_cpu_join(void)\n{\n    if (xbox_GuestCpuOn()) {           /* guest_cpu.c does it instead */\n        xbox_GuestCpuJoin();\n        return;\n    }\n    t_guest_thread = 1;\n"),
("void guest_cpu_part(void)\n{\n", "void guest_cpu_part(void)\n{\n    xbox_GuestCpuPart();\n"),
("        xbox_ThreadSafePoint();\n", "        xbox_ThreadSafePoint();\n    if (t_dispatch_depth == 0)\n        xbox_GuestCpuPoint();\n"),
("            SetEvent(g_timer_wake);\n        SwitchToThread();", "            SetEvent(g_timer_wake);\n        /* Keeping the guest CPU: an interrupt holds every guest thread. */\n        (SwitchToThread)();"))
