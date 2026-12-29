/*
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
 *   - between two kernel calls: at once to a waiter of higher priority that
 *     has just woken; after a short slice to one of its own priority; after a
 *     quantum to any waiter that is not lower,
 *   - when it lowers its priority below, or to that of, a waiter,
 *   - when it yields, to a waiter that is not lower. The audio code above
 *     yields when it enters its section a second time; a lower thread let in
 *     there enters the section too, and the swap follows.
 * It then goes to the waiter of highest priority, first come first served
 * among equals. A thread at DISPATCH_LEVEL keeps it.
 *
 * A thread that makes no kernel call reaches none of these points, where the
 * console's timer would interrupt it. A waiter entitled to the CPU therefore
 * takes it over after a moment. Every guest thread is on one host core with its
 * priority boost off, so the host runs the new owner and not the old one, as
 * the console would; the old one finds out at its next kernel call and queues.
 *
 * Interrupts and deferred routines do not take part: they preempt.
 */
#define XBOX_GUEST_CPU_IMPLEMENTATION
#include "kernel.h"
#include "xbox_memory_layout.h"
#include <stdio.h>
#include <stdlib.h>

#if defined(XBOX_HAVE_GUEST_CPU)
enum { MAX_WAITERS = 64, SLICE_US = 2000, QUANTUM_US = 20000, BESIDE_HIGHER_MS = 1, BESIDE_EQUAL_MS = 20, LOCK_US = 3000 };
enum { NONE, OWNER, BESIDE };

typedef struct { DWORD tid; int priority; unsigned order; HANDLE wake; int woke; } Waiter;

extern int xbox_IrqlPreemptible(void);

static SRWLOCK s_lock = SRWLOCK_INIT;
static DWORD s_owner;                            /* thread id, 0 = free */
static int s_owner_priority;
static Waiter s_waiters[MAX_WAITERS];
static volatile LONG s_waiting;
static volatile LONG s_best = -1000;             /* highest priority waiting */
static volatile LONG s_best_woke = -1000;        /* the same, of those that woke from a wait */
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
            fprintf(stderr, "  [KERNEL] one guest CPU: threads run one at a time, by priority\n");
    }
    return on;
}

extern ptrdiff_t g_xbox_mem_offset;
static uint32_t s_section_va;
static int stats_on(void);
static LONGLONG now(void) { LARGE_INTEGER t; QueryPerformanceCounter(&t); return t.QuadPart; }

/* The last events, for working out how a thread came by its priority:
 * P priority set, G gave way, A got the CPU, B runs beside, R let go to wait,
 * Z parked by a suspend, z resumed. */
static struct { LONGLONG t; DWORD tid; int what, value, section; } s_ring[8192];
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
    i = (InterlockedIncrement(&s_ring_n) - 1) & 8191;
    s_ring[i].t = now(); s_ring[i].tid = GetCurrentThreadId();
    s_ring[i].what = what; s_ring[i].value = value; s_ring[i].section = section_count();
}
static RECOMP_TLS int t_points_top;              /* since this thread's priority was last set */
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
    fprintf(stderr, "  [GCPU] thread %lu stays at the top priority outside the section; events before:\n",
            GetCurrentThreadId());
#define FOLD(k) ((k) > 0 && s_ring[(k) & 8191].what == 'P' && s_ring[((k) - 1) & 8191].what == 'P' \
                 && s_ring[((k) + 1) & 8191].what == 'P' \
                 && s_ring[(k) & 8191].tid == s_ring[((k) - 1) & 8191].tid \
                 && s_ring[(k) & 8191].tid == s_ring[((k) + 1) & 8191].tid)
    for (from = n; from > 0 && n - from < 8000 && shown < 90; from--)
        shown += !FOLD(from - 1);
    for (k = from; k < n; k++)
        if (!FOLD(k))
            fprintf(stderr, "  [RING] %8.3f ms %lu %c %d section %d\n",
                    (double)(s_ring[k & 8191].t - t) * 1000 / s_freq, s_ring[k & 8191].tid,
                    s_ring[k & 8191].what, s_ring[k & 8191].value, s_ring[k & 8191].section);
}

static void find_best(void)                      /* lock held */
{
    LONG best = -1000, woke = -1000, i;
    for (i = 0; i < s_waiting; i++) {
        if (s_waiters[i].priority > best)
            best = s_waiters[i].priority;
        if (s_waiters[i].woke && s_waiters[i].priority > woke)
            woke = s_waiters[i].priority;
    }
    s_best = best;
    s_best_woke = woke;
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

/* A section the title makes atomic by raising its priority, by the address of
 * the counter it keeps of the threads inside. ESPN NFL 2K5 counts itself in and
 * then makes four kernel calls before the priority is up. A switch there is
 * very unlikely on the console, where any instruction may be the last one; here
 * kernel calls are the only places to switch, and it happened all the time. The
 * other thread then entered as the second, and the first left without putting
 * its priority back. So while the counter is up a thread keeps the CPU against
 * waiters below the top priority, for as long as those calls can take. */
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

int xbox_GuestCpuEntering(void)
{
    return t_member && t_priority < THREAD_PRIORITY_TIME_CRITICAL && entering_section();
}

/* woke: back from a wait, so entitled to preempt a lower thread. */
static void acquire_as(int woke)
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
        xbox_GuestCpuNote('A', t_priority);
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
    s_waiters[s_waiting].woke = woke;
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
                && ((woke && mine > s_owner_priority) || (mine >= s_owner_priority && waited >= BESIDE_EQUAL_MS))) {
            LONG n;
            DWORD from = s_owner;
            int from_priority = s_owner_priority;
            remove_waiter(i);
            t_priority = mine;
            t_state = OWNER;
            s_owner = me;
            s_owner_priority = mine;
            s_slice_start = now();
            ReleaseSRWLockExclusive(&s_lock);
            xbox_GuestCpuNote('B', mine);
            n = InterlockedIncrement(&s_beside_count);
            if (n <= 3 || n % 5000 == 0)
                fprintf(stderr, "  [KERNEL] guest thread %lu (priority %d) took the CPU from %lu (priority %d),"
                                " which makes no kernel call (#%ld)\n",
                        me, mine, from, from_priority, n);
            return;
        }
        ReleaseSRWLockExclusive(&s_lock);
    }
    t_priority = GetThreadPriority(GetCurrentThread());
    t_state = OWNER;
    xbox_GuestCpuNote('A', t_priority);
}

static void acquire(void) { acquire_as(1); }

static int release(void)                         /* 1 if there is something to take back */
{
    if (t_state == NONE)
        return 0;
    xbox_GuestCpuNote('R', t_priority);
    if (t_state == OWNER) {
        AcquireSRWLockExclusive(&s_lock);
        if (s_owner == GetCurrentThreadId())     /* not taken over meanwhile */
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
#if defined(_WIN32)
    SetThreadPriorityBoost(GetCurrentThread(), TRUE);       /* TRUE = no boost */
#endif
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

/* Why scheduling points kept the CPU, per 5 s, with a waiter present. */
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
                    " from beside %ld | me %lu pri %d state %d; owner %lu pri %d; waiting %ld best %ld\n",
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
    check_stuck_top();
    if (t_state == BESIDE) {                     /* a turn of its own from here on */
        stat_add(ST_BESIDE);
        t_state = NONE;
        acquire();
        return;
    }
    if (s_owner != GetCurrentThreadId()) {       /* preempted some time ago */
        stat_add(ST_BESIDE);
        t_state = NONE;
        acquire_as(0);
        return;
    }
    if (!s_waiting) {
        entering_section();                      /* restarts its clock */
        return;
    }
    if (best < t_priority) { stat_add(ST_LOWER); return; }
    if (!xbox_IrqlPreemptible()) { stat_add(ST_IRQL); return; }
    if (s_best_woke <= t_priority) {
        int top = t_priority >= THREAD_PRIORITY_TIME_CRITICAL;
        LONGLONG slice = best == t_priority && !top ? SLICE_US : QUANTUM_US;
        if (now() - s_slice_start < s_freq * slice / 1000000) {
            stat_add(top ? ST_TOP : ST_SLICE);
            return;
        }
    }
    if (entering_section())
        return;
    stat_add(ST_GAVE);
    xbox_GuestCpuNote('G', best);
    release();
    acquire_as(0);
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
        if (s_waiters[i].tid == tid) {
            if (priority > s_waiters[i].priority)
                s_waiters[i].woke = 1;
            s_waiters[i].priority = priority;
        }
    find_best();
    ReleaseSRWLockExclusive(&s_lock);
    if (t_member && tid == GetCurrentThreadId()) {
        int lowered = priority < t_priority;
        xbox_GuestCpuNote('P', priority);
        t_priority = priority;
        if (lowered)                             /* the slice is over for an equal, too */
            s_slice_start = 0;
    }
}

#define AWAY(type, call) do { int away_ = release(); type r_ = (call); \
        DWORD e_ = GetLastError(); if (away_) acquire(); SetLastError(e_); return r_; } while (0)

void WINAPI xbox_gc_Sleep(DWORD ms)
{
    int away = release();
    Sleep(ms);
    if (away)
        acquire();
}
DWORD WINAPI xbox_gc_SleepEx(DWORD ms, BOOL a) { AWAY(DWORD, SleepEx(ms, a)); }
BOOL  WINAPI xbox_gc_SwitchToThread(void)
{
    if (t_state == OWNER && (!s_waiting || s_best < t_priority)) {   /* nobody to yield to */
        SwitchToThread();                        /* the runtime's own threads */
        return FALSE;
    }
    if (release())
        acquire_as(0);
    return TRUE;
}
DWORD WINAPI xbox_gc_WaitForSingleObject(HANDLE h, DWORD ms)
{
    if (!ms)
        return WaitForSingleObject(h, 0);
    {
        DWORD ready = WaitForSingleObject(h, 0);
        if (ready != WAIT_TIMEOUT)
            return ready;
    }
    AWAY(DWORD, WaitForSingleObject(h, ms));
}
DWORD WINAPI xbox_gc_WaitForSingleObjectEx(HANDLE h, DWORD ms, BOOL a)
{
    if (!ms && !a)
        return WaitForSingleObject(h, 0);
    {
        DWORD ready = WaitForSingleObjectEx(h, 0, a);
        if (ready != WAIT_TIMEOUT || !ms)
            return ready;
    }
    AWAY(DWORD, WaitForSingleObjectEx(h, ms, a));
}
DWORD WINAPI xbox_gc_WaitForMultipleObjects(DWORD n, const HANDLE *h, BOOL all, DWORD ms)
{
    if (!ms)
        return WaitForMultipleObjects(n, h, all, 0);
    {
        DWORD ready = WaitForMultipleObjects(n, h, all, 0);
        if (ready != WAIT_TIMEOUT)
            return ready;
    }
    AWAY(DWORD, WaitForMultipleObjects(n, h, all, ms));
}
DWORD WINAPI xbox_gc_WaitForMultipleObjectsEx(DWORD n, const HANDLE *h, BOOL all, DWORD ms, BOOL a)
{
    if (!ms && !a)
        return WaitForMultipleObjects(n, h, all, 0);
    {
        DWORD ready = WaitForMultipleObjectsEx(n, h, all, 0, a);
        if (ready != WAIT_TIMEOUT || !ms)
            return ready;
    }
    AWAY(DWORD, WaitForMultipleObjectsEx(n, h, all, ms, a));
}
void WINAPI xbox_gc_EnterCriticalSection(CRITICAL_SECTION *cs)
{
    int away, i;
    /* Most are the runtime's own, held for an instant. */
    for (i = 0; i < 200; i++) {
        if (TryEnterCriticalSection(cs))
            return;
        YieldProcessor();
    }
    /* Then, most likely, the interrupt thread has it, which on the console
     * would have interrupted this one: no other guest thread would run. Only
     * if that lasts is the holder a guest thread waiting for the CPU. */
    if (t_state == OWNER) {
        LONGLONG until = now() + s_freq * LOCK_US / 1000000;
        while (now() < until) {
            if (TryEnterCriticalSection(cs))
                return;
            SwitchToThread();
        }
    }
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
