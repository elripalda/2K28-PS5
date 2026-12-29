/*
 * guest_cpu.h - the console's one CPU (RECOMP_GUEST_CPU=1; see guest_cpu.c)
 *
 * Included from kernel.h. The macros at the end send this directory's blocking
 * host calls through versions that give the guest CPU up while they wait.
 */
#ifndef XBOX_GUEST_CPU_H
#define XBOX_GUEST_CPU_H

#if defined(_WIN32) || defined(__PROSPERO__) || defined(XBOX_GUEST_CPU_POSIX)
#define XBOX_HAVE_GUEST_CPU 1
#endif
#if defined(XBOX_HAVE_GUEST_CPU)
int   xbox_GuestCpuOn(void);
void  xbox_GuestCpuJoin(void);                          /* this host thread now runs a guest thread */
void  xbox_GuestCpuPart(void);
void  xbox_GuestCpuPoint(void);                         /* between two kernel calls: give way if due */
void  xbox_GuestCpuPriority(DWORD tid, int priority);   /* after SetThreadPriority */
void  xbox_GuestCpuSetSection(uint32_t counter_va);     /* see guest_cpu.c */
int   xbox_GuestCpuEntering(void);
void  xbox_GuestCpuNote(int what, int value);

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
static inline void xbox_GuestCpuSetSection(uint32_t va) { (void)va; }
static inline int  xbox_GuestCpuEntering(void) { return 0; }
static inline void xbox_GuestCpuNote(int what, int value) { (void)what; (void)value; }
#endif

#endif
