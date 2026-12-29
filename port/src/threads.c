/* PORT_THREADS=SECS: what every thread is doing, SECS after start and again
 * five seconds later. Translated calls are host calls, so the host stack is the
 * guest's call chain, exactly. */
#include "host.h"
#include <dbghelp.h>
#include <tlhelp32.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { MAX_FRAMES = 40 };

/* Into a file of its own (threads.txt beside the frames): the log's lock may be
 * held by a thread that is not running. */
static HANDLE s_out = INVALID_HANDLE_VALUE;
static char s_line[8192];
static int s_len;
#define PUT(...) (s_len += _snprintf_s(s_line + s_len, sizeof(s_line) - s_len, _TRUNCATE, __VA_ARGS__) > 0 \
                           ? (int)strlen(s_line + s_len) : 0)
static void put_line(void)
{
    DWORD done;
    WriteFile(s_out, s_line, (DWORD)s_len, &done, NULL);
    s_len = 0;
}

static int walk(HANDLE th, DWORD64 *pc)
{
    CONTEXT c;
    int n = 0;
    memset(&c, 0, sizeof(c));
    c.ContextFlags = CONTEXT_FULL;
    /* Nothing between suspend and resume may take a lock the thread could hold. */
    if (SuspendThread(th) == (DWORD)-1)
        return 0;
    if (GetThreadContext(th, &c)) {
        while (n < MAX_FRAMES && c.Rip) {
            DWORD64 base, est;
            void *hd;
            PRUNTIME_FUNCTION f = RtlLookupFunctionEntry(c.Rip, &base, NULL);
            pc[n++] = c.Rip;
            if (f) {
                RtlVirtualUnwind(UNW_FLAG_NHANDLER, base, c.Rip, f, &c, &hd, &est, NULL);
            } else {
                c.Rip = *(DWORD64 *)c.Rsp;
                c.Rsp += 8;
            }
        }
    }
    ResumeThread(th);
    return n;
}

static void dump_all(void)
{
    THREADENTRY32 te = { sizeof(te) };
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
    DWORD self = GetCurrentThreadId(), pid = GetCurrentProcessId();
    if (snap == INVALID_HANDLE_VALUE)
        return;
    if (Thread32First(snap, &te)) do {
        DWORD64 pc[MAX_FRAMES];
        FILETIME a, b, k, u;
        ULONGLONG ms;
        HANDLE th;
        int n, i, prio;
        if (te.th32OwnerProcessID != pid || te.th32ThreadID == self)
            continue;
        th = OpenThread(THREAD_ALL_ACCESS, FALSE, te.th32ThreadID);
        if (!th)
            continue;
        prio = GetThreadPriority(th);
        GetThreadTimes(th, &a, &b, &k, &u);
        ms = (((ULONGLONG)k.dwHighDateTime << 32 | k.dwLowDateTime)
              + ((ULONGLONG)u.dwHighDateTime << 32 | u.dwLowDateTime)) / 10000;
        n = walk(th, pc);
        CloseHandle(th);
        PUT("[THREAD] %lu priority %d cpu %llu ms:", te.th32ThreadID, prio, ms);
        for (i = 0; i < n; i++) {
            char buf[sizeof(SYMBOL_INFO) + 128];
            SYMBOL_INFO *s = (SYMBOL_INFO *)buf;
            DWORD64 disp = 0;
            memset(buf, 0, sizeof(buf));
            s->SizeOfStruct = sizeof(SYMBOL_INFO);
            s->MaxNameLen = 127;
            if (SymFromAddr(GetCurrentProcess(), pc[i], &disp, s))
                PUT(" %s", s->Name);
            else
                PUT(" %llX", (unsigned long long)pc[i]);
        }
        PUT("\n");
        put_line();
    } while (Thread32Next(snap, &te));
    CloseHandle(snap);
    PUT("\n");
    put_line();
}

static DWORD WINAPI watcher(LPVOID p)
{
    const char *dir = getenv("PORT_SHOT");
    char path[MAX_PATH];
    int i;
    snprintf(path, sizeof(path), "%s\\threads.txt", dir ? dir : ".");
    s_out = CreateFileA(path, GENERIC_WRITE, FILE_SHARE_READ, NULL, CREATE_ALWAYS, 0, NULL);
    if (s_out == INVALID_HANDLE_VALUE)
        return 0;
    Sleep((DWORD)(uintptr_t)p * 1000);
    for (i = 0; i < 3; i++) {
        dump_all();
        Sleep(5000);
    }
    return 0;
}

/* PORT_SAMPLE=SECS[,N]: a sampling profile. From SECS after start, N samples (default 3000) of every thread, 2 ms
 * apart, into samples.txt beside the frames: for each busy thread the functions found most often on top of its stack
 * (self) and anywhere on it (with callees). Translated calls are host calls, so guest functions show by address. */
enum { S_MAX_THREADS = 48, S_DEPTH = 28 };
typedef struct { DWORD64 fn; unsigned self, incl; char name[72]; } SFn;
typedef struct { DWORD id; unsigned samples, n; SFn fn[4096]; } SThread;
static SThread *s_st;
static int s_st_n;

static SFn *sfn(SThread *t, DWORD64 pc)
{
    char buf[sizeof(SYMBOL_INFO) + 128];
    SYMBOL_INFO *sy = (SYMBOL_INFO *)buf;
    DWORD64 disp = 0, start = pc;
    unsigned i;
    memset(buf, 0, sizeof(buf));
    sy->SizeOfStruct = sizeof(SYMBOL_INFO);
    sy->MaxNameLen = 127;
    if (SymFromAddr(GetCurrentProcess(), pc, &disp, sy))
        start = sy->Address;
    for (i = 0; i < t->n; i++)
        if (t->fn[i].fn == start)
            return &t->fn[i];
    if (t->n == 4096)
        return &t->fn[4095];
    t->fn[t->n].fn = start;
    t->fn[t->n].self = t->fn[t->n].incl = 0;
    if (start != pc)
        snprintf(t->fn[t->n].name, sizeof(t->fn[t->n].name), "%s", sy->Name);
    else
        snprintf(t->fn[t->n].name, sizeof(t->fn[t->n].name), "%llX", (unsigned long long)pc);
    return &t->fn[t->n++];
}

static int by_self(const void *a, const void *b) { return (int)((const SFn *)b)->self - (int)((const SFn *)a)->self; }
static int by_incl(const void *a, const void *b) { return (int)((const SFn *)b)->incl - (int)((const SFn *)a)->incl; }

static DWORD WINAPI sampler(LPVOID p)
{
    const char *dir = getenv("PORT_SHOT"), *e = getenv("PORT_SAMPLE"), *comma = strchr(e, ',');
    int secs = atoi(e), want = comma ? atoi(comma + 1) : 3000, round, i, k;
    DWORD self = GetCurrentThreadId(), pid = GetCurrentProcessId();
    typedef struct { DWORD id; int n; DWORD64 pc[S_DEPTH]; } Raw;
    Raw *raw;
    size_t raw_n = 0, raw_cap = (size_t)want * 24;
    char path[MAX_PATH];
    FILE *f;
    (void)p;
    Sleep((DWORD)secs * 1000);
    raw = (Raw *)malloc(raw_cap * sizeof(Raw));
    s_st = (SThread *)calloc(S_MAX_THREADS, sizeof(SThread));
    if (!raw || !s_st)
        return 0;
    {
        /* The thread list is taken now and then, not every round: a snapshot walks every thread in the system. */
        HANDLE ths[S_MAX_THREADS];
        DWORD ids[S_MAX_THREADS];
        int nth = 0;
        for (round = 0; round < want; round++) {
            if (round % 250 == 0) {
                THREADENTRY32 te = { sizeof(te) };
                HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
                for (k = 0; k < nth; k++)
                    CloseHandle(ths[k]);
                nth = 0;
                if (snap == INVALID_HANDLE_VALUE)
                    break;
                if (Thread32First(snap, &te)) do {
                    if (te.th32OwnerProcessID != pid || te.th32ThreadID == self || nth == S_MAX_THREADS)
                        continue;
                    ths[nth] = OpenThread(THREAD_ALL_ACCESS, FALSE, te.th32ThreadID);
                    if (ths[nth])
                        ids[nth++] = te.th32ThreadID;
                } while (Thread32Next(snap, &te));
                CloseHandle(snap);
            }
            for (k = 0; k < nth && raw_n < raw_cap; k++) {
                DWORD64 pc[MAX_FRAMES];
                int n = walk(ths[k], pc);
                raw[raw_n].id = ids[k];
                raw[raw_n].n = n > S_DEPTH ? S_DEPTH : n;
                memcpy(raw[raw_n].pc, pc, (size_t)raw[raw_n].n * sizeof(DWORD64));
                raw_n++;
            }
            Sleep(2);
        }
        for (k = 0; k < nth; k++)
            CloseHandle(ths[k]);
    }
    for (i = 0; i < (int)raw_n; i++) {
        SThread *t = NULL;
        SFn *seen[S_DEPTH];
        int ns = 0;
        for (k = 0; k < s_st_n; k++)
            if (s_st[k].id == raw[i].id)
                t = &s_st[k];
        if (!t) {
            if (s_st_n == S_MAX_THREADS)
                continue;
            t = &s_st[s_st_n++];
            t->id = raw[i].id;
        }
        t->samples++;
        for (k = 0; k < raw[i].n; k++) {
            SFn *fn = sfn(t, raw[i].pc[k]);
            int j, dup = 0;
            if (k == 0)
                fn->self++;
            for (j = 0; j < ns; j++)
                if (seen[j] == fn)
                    dup = 1;
            if (!dup) {
                fn->incl++;
                seen[ns++] = fn;
            }
        }
    }
    snprintf(path, sizeof(path), "%s\\samples.txt", dir ? dir : ".");
    f = fopen(path, "w");
    if (!f)
        return 0;
    fprintf(f, "%d rounds, %u samples\n", want, (unsigned)raw_n);
    for (k = 0; k < s_st_n; k++) {
        SThread *t = &s_st[k];
        unsigned idle = 0, j;
        for (j = 0; j < t->n; j++)
            if (strstr(t->fn[j].name, "WaitFor") || strstr(t->fn[j].name, "DelayExecution")
                    || strstr(t->fn[j].name, "RemoveIoCompletion") || strstr(t->fn[j].name, "WaitOnAddress")
                    || strstr(t->fn[j].name, "NtYieldExecution") || strstr(t->fn[j].name, "ZwYield"))
                idle += t->fn[j].self;
        fprintf(f, "\n== thread %lu: %u samples, %u%% busy\n", t->id, t->samples,
                t->samples ? 100 - idle * 100 / t->samples : 0);
        if (t->samples < 20 || idle * 100 / t->samples > 96)
            continue;
        qsort(t->fn, t->n, sizeof(SFn), by_self);
        fprintf(f, " self:\n");
        for (j = 0; j < t->n && j < 30; j++)
            fprintf(f, "  %5.1f%%  %s\n", t->fn[j].self * 100.0 / t->samples, t->fn[j].name);
        qsort(t->fn, t->n, sizeof(SFn), by_incl);
        fprintf(f, " with callees:\n");
        for (j = 0; j < t->n && j < 60; j++)
            fprintf(f, "  %5.1f%%  %s\n", t->fn[j].incl * 100.0 / t->samples, t->fn[j].name);
    }
    fclose(f);
    return 0;
}

void host_threads_start(void)
{
    if (getenv("PORT_SAMPLE") && atoi(getenv("PORT_SAMPLE")) > 0) {
        HANDLE sh = CreateThread(NULL, 0, sampler, NULL, 0, NULL);
        if (sh) {
            SetThreadPriority(sh, THREAD_PRIORITY_TIME_CRITICAL);
            CloseHandle(sh);
        }
    }
    const char *s = getenv("PORT_THREADS");
    HANDLE h;
    if (!s || atoi(s) <= 0)
        return;
    h = CreateThread(NULL, 0, watcher, (LPVOID)(uintptr_t)atoi(s), 0, NULL);
    if (h) {
        SetThreadPriority(h, THREAD_PRIORITY_TIME_CRITICAL);
        CloseHandle(h);
    }
}
