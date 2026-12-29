"""Seventh toolkit patch (Windows): suspending a guest thread parks it between kernel calls, never inside host code."""
import sys, pathlib
R = pathlib.Path(sys.argv[1])
def sub(rel, *pairs):
    p = R / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, a[:80], s.count(a)); s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
sub("src/kernel/kernel_thread.c",
("/* ============================================================================\n * Thread Start Wrapper\n", """/* ============================================================================
 * Suspending guest threads
 *
 * SuspendThread stops a host thread wherever it is, and a guest thread is
 * often inside the runtime: holding the C heap's lock, the log's, or a loader
 * lock. Whatever needs that lock next stops too. ESPN NFL 2K5 suspends its
 * sound worker every frame, and one start in three hung there with the disc
 * loader waiting on a lock the frozen worker held.
 *
 * So a suspension is a request. A thread that suspends itself waits at once;
 * another thread is counted down and waits when it next leaves a kernel call
 * without holding a guest critical section (xbox_ThreadSafePoint). Counts work
 * as the kernel's do, and a resume that finds none falls through to the host's
 * for threads created suspended.
 * ============================================================================ */
#if defined(_WIN32)
enum { SUSPEND_SLOTS = 64 };
static struct { DWORD tid; LONG count; HANDLE go; } s_suspend[SUSPEND_SLOTS];
static SRWLOCK s_suspend_lock = SRWLOCK_INIT;
static volatile LONG s_suspend_requests;       /* threads with a count above 0 */

static int suspend_slot(DWORD tid, int create)     /* lock held */
{
    int i, unused = -1;
    for (i = 0; i < SUSPEND_SLOTS; i++) {
        if (s_suspend[i].tid == tid)
            return i;
        if (!s_suspend[i].tid && unused < 0)
            unused = i;
    }
    if (!create || unused < 0)
        return -1;
    if (!s_suspend[unused].go)
        s_suspend[unused].go = CreateEventW(NULL, TRUE, FALSE, NULL);
    if (!s_suspend[unused].go)
        return -1;
    s_suspend[unused].tid = tid;
    s_suspend[unused].count = 0;
    return unused;
}

static void suspend_wait(int i)
{
    for (;;) {
        LONG n;
        AcquireSRWLockShared(&s_suspend_lock);
        n = s_suspend[i].count;
        ReleaseSRWLockShared(&s_suspend_lock);
        if (n <= 0)
            return;
        WaitForSingleObject(s_suspend[i].go, INFINITE);
    }
}

/* The previous count, or (DWORD)-1. */
DWORD xbox_SuspendGuestThread(HANDLE thread)
{
    DWORD tid = GetThreadId(thread), prev = (DWORD)-1;
    int i;
    if (!tid)
        return prev;
    AcquireSRWLockExclusive(&s_suspend_lock);
    i = suspend_slot(tid, 1);
    if (i >= 0 && s_suspend[i].count < 127) {
        prev = (DWORD)s_suspend[i].count++;
        if (!prev) {
            ResetEvent(s_suspend[i].go);
            InterlockedIncrement(&s_suspend_requests);
        }
    }
    ReleaseSRWLockExclusive(&s_suspend_lock);
    if (prev != (DWORD)-1 && tid == GetCurrentThreadId())
        suspend_wait(i);
    return prev;
}

DWORD xbox_ResumeGuestThread(HANDLE thread)
{
    DWORD tid = GetThreadId(thread), prev = 0;
    int i;
    AcquireSRWLockExclusive(&s_suspend_lock);
    i = tid ? suspend_slot(tid, 0) : -1;
    if (i >= 0 && s_suspend[i].count > 0) {
        prev = (DWORD)s_suspend[i].count--;
        if (prev == 1) {
            InterlockedDecrement(&s_suspend_requests);
            SetEvent(s_suspend[i].go);
        }
    }
    ReleaseSRWLockExclusive(&s_suspend_lock);
    return prev ? prev : ResumeThread(thread);
}

void xbox_ThreadSafePoint(void)
{
    int i;
    if (!s_suspend_requests)
        return;
    AcquireSRWLockShared(&s_suspend_lock);
    i = suspend_slot(GetCurrentThreadId(), 0);
    ReleaseSRWLockShared(&s_suspend_lock);
    /* A thread the title has raised to the top cannot be suspended by another
     * on the console: nothing else of the title's runs until it lowers itself.
     * It parks at the first kernel call after that. */
    if (i >= 0 && GetThreadPriority(GetCurrentThread()) != THREAD_PRIORITY_TIME_CRITICAL)
        suspend_wait(i);
}

/* Thread ids are reused; an ended thread's count must not be. */
void xbox_ForgetSuspendCount(void)
{
    int i;
    AcquireSRWLockExclusive(&s_suspend_lock);
    i = suspend_slot(GetCurrentThreadId(), 0);
    if (i >= 0) {
        if (s_suspend[i].count > 0)
            InterlockedDecrement(&s_suspend_requests);
        s_suspend[i].tid = 0;
        s_suspend[i].count = 0;
    }
    ReleaseSRWLockExclusive(&s_suspend_lock);
}
#else
DWORD xbox_SuspendGuestThread(HANDLE thread) { return SuspendThread(thread); }
DWORD xbox_ResumeGuestThread(HANDLE thread) { return ResumeThread(thread); }
void xbox_ThreadSafePoint(void) { }
void xbox_ForgetSuspendCount(void) { }
#endif

/* ============================================================================
 * Thread Start Wrapper
"""),
("    prev = SuspendThread(ThreadHandle);", "    prev = xbox_SuspendGuestThread(ThreadHandle);"),
("    prev = ResumeThread(ThreadHandle);", "    prev = xbox_ResumeGuestThread(ThreadHandle);"))
sub("src/kernel/kernel_bridge.c",
("static void bridge_RtlEnterCriticalSection(void)\n{\n    uint32_t cs_va = STACK_ARG(0);\n    xbox_RtlEnterCriticalSection(XBOX_TO_NATIVE(cs_va));\n",
 "/* Guest critical sections this thread holds; it is not suspended meanwhile. */\nstatic RECOMP_TLS int t_guest_cs_held;\n\nstatic void bridge_RtlEnterCriticalSection(void)\n{\n    uint32_t cs_va = STACK_ARG(0);\n    xbox_RtlEnterCriticalSection(XBOX_TO_NATIVE(cs_va));\n    t_guest_cs_held++;\n"),
("    xbox_RtlLeaveCriticalSection(XBOX_TO_NATIVE(cs_va));\n", "    xbox_RtlLeaveCriticalSection(XBOX_TO_NATIVE(cs_va));\n    t_guest_cs_held--;\n"),
("    xbox_RtlEnterCriticalSection((PRTL_CRITICAL_SECTION)XBOX_TO_NATIVE(STACK_ARG(0)));\n", "    xbox_RtlEnterCriticalSection((PRTL_CRITICAL_SECTION)XBOX_TO_NATIVE(STACK_ARG(0)));\n    t_guest_cs_held++;\n"),
("    xbox_RtlLeaveCriticalSection((PRTL_CRITICAL_SECTION)XBOX_TO_NATIVE(STACK_ARG(0)));\n", "    xbox_RtlLeaveCriticalSection((PRTL_CRITICAL_SECTION)XBOX_TO_NATIVE(STACK_ARG(0)));\n    t_guest_cs_held--;\n"),
("    g_eax = TryEnterCriticalSection(cs) ? 1 : 0;\n", "    g_eax = TryEnterCriticalSection(cs) ? 1 : 0;\n    t_guest_cs_held += (int)g_eax;\n"),
("        g_eax = (uint32_t)ResumeThread(hThread);", "        g_eax = (uint32_t)xbox_ResumeGuestThread(hThread);"),
("        g_eax = (uint32_t)SuspendThread(hThread);", "        g_eax = (uint32_t)xbox_SuspendGuestThread(hThread);"),
("    t_dispatch_depth--;\n", "    t_dispatch_depth--;\n    if (t_dispatch_depth == 0 && t_guest_cs_held <= 0 && xbox_IrqlPreemptible())\n        xbox_ThreadSafePoint();\n"),
("    free(s);\n\n    guest_cpu_join();\n    bridge_run_thread_inline(fn, ctx1, ctx2);\n    guest_cpu_part();\n", "    free(s);\n\n    guest_cpu_join();\n    bridge_run_thread_inline(fn, ctx1, ctx2);\n    guest_cpu_part();\n    xbox_ForgetSuspendCount();\n"))
sub("src/kernel/kernel.h", ("NTSTATUS __stdcall xbox_NtSuspendThread(HANDLE ThreadHandle, PULONG PreviousSuspendCount);\n",
"""NTSTATUS __stdcall xbox_NtSuspendThread(HANDLE ThreadHandle, PULONG PreviousSuspendCount);
DWORD xbox_SuspendGuestThread(HANDLE thread);       /* previous count, or -1 (kernel_thread.c) */
DWORD xbox_ResumeGuestThread(HANDLE thread);
void  xbox_ThreadSafePoint(void);
void  xbox_ForgetSuspendCount(void);
"""))
