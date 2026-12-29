/**
 * Manual function overrides and ICALL diagnostics
 *
 * This file provides:
 *   - recomp_lookup_manual()  : intercept specific Xbox VAs with hand-written code
 *   - recomp_icall_fail_log() : log when an indirect call target can't be resolved
 *   - ICALL trace ring buffer  : globals used by the RECOMP_ICALL macro
 *
 * The recomp pipeline generates an auto-dispatch table (recomp_lookup) that
 * resolves most function addresses. recomp_lookup_manual() is called FIRST,
 * giving you a chance to override any function with a custom implementation.
 *
 * Common reasons to add manual overrides:
 *   - Trace a function to understand call flow (wrap the generated version)
 *   - Fix a function the lifter translated incorrectly
 *   - Stub out a function that crashes (return early, set eax to a safe value)
 *   - Redirect a function to a native implementation (e.g., skip CRT init)
 *   - Intercept D3D/audio calls for custom rendering or sound
 */

#include <stdio.h>
#include <stdint.h>
#include <stddef.h>
#include "host.h"

/* ── ICALL trace ring buffer ───────────────────────────────── */

/*
 * These globals are written by the RECOMP_ICALL macro (defined in
 * recomp_types.h) every time an indirect call is dispatched. When a
 * crash occurs, the VEH handler or recomp_icall_fail_log() can dump
 * the last 16 call targets to help you trace what happened.
 *
 * The runtime owns them: xbox_kernel defines all three in
 * src/kernel/xbox_memory_layout.c, and recomp_types.h declares them extern.
 * Declare, do not define -- a definition here as well is a duplicate symbol,
 * and a project copied from this template failed to link on all three:
 *
 *   xbox_memory_layout.obj : error LNK2005: g_icall_count already defined
 *                            in recomp_manual.obj
 */
extern volatile uint32_t g_icall_trace[16];
extern volatile uint32_t g_icall_trace_idx;
extern volatile uint64_t g_icall_count;
extern ptrdiff_t g_xbox_mem_offset;
#ifdef RECOMP_REG_BLOCK
#define RECOMP_TLS HOST_TLS
#include "recomp_regs.h"
#else
extern HOST_TLS uint32_t g_ecx, g_edx, g_esp;
#define RECOMP_PARAM void
#define RECOMP_CALL_GUEST(fn) ((fn)())
#endif

typedef void (*recomp_func_t)(void);

/* ── Register state (defined in xbox_memory_layout.c) ──────── */

#ifndef RECOMP_REG_BLOCK
extern HOST_TLS uint32_t g_eax;
#endif

/* ── Fixes to the game's own code ──────────────────────────── */

/*
 * The audio code's atomic section: enter (0x003CB1C0) and leave (0x003CB1F0).
 *
 * The game makes the section atomic by raising the thread to the top priority.
 * It counts the threads inside at 0x00AF5888; the first one in saves its
 * priority at 0x00CC7934, and the last one out restores it. When two threads
 * overlap, one goes back to the other's priority and the other stays at the
 * top: the sound worker then keeps the CPU for good and the game stops. On the
 * console the overlap needs a switch within a few instructions; here it came up
 * in most runs. So each thread keeps its own depth and its own priority.
 */
/* Translated functions take the thread's registers: call them through RECOMP_CALL_GUEST only. */
extern void sub_00016CFF(RECOMP_PARAM);     /* GetThreadPriority(thread) */
extern void sub_00016CAD(RECOMP_PARAM);     /* SetThreadPriority(thread, priority) */
#define GUEST32(va) (*(volatile uint32_t *)((uintptr_t)(uint32_t)(va) + g_xbox_mem_offset))
#define GUEST_PUSH(v) (g_esp -= 4, GUEST32(g_esp) = (uint32_t)(v))
static HOST_TLS int t_section_depth;
static HOST_TLS uint32_t t_section_priority;

void sub_003CB1C0(void)
{
    uint32_t sp = g_esp;
    InterlockedIncrement((volatile LONG *)&GUEST32(0x00AF5888));
    if (t_section_depth++ == 0) {
        GUEST_PUSH(-2); GUEST_PUSH(0x003CB1D6);
        RECOMP_CALL_GUEST(sub_00016CFF);
        t_section_priority = g_eax;
        g_esp = sp;
        GUEST_PUSH(15); GUEST_PUSH(-2); GUEST_PUSH(0x003CB1E4);
        RECOMP_CALL_GUEST(sub_00016CAD);
    }
    g_esp = sp + 4;                 /* ret */
}

void sub_003CB1F0(void)
{
    uint32_t sp = g_esp;
    InterlockedDecrement((volatile LONG *)&GUEST32(0x00AF5888));
    if (t_section_depth > 0 && --t_section_depth == 0) {
        GUEST_PUSH(t_section_priority); GUEST_PUSH(-2); GUEST_PUSH(0x003CB20B);
        RECOMP_CALL_GUEST(sub_00016CAD);
    }
    g_esp = sp + 4;                 /* ret */
}

/* ── Manual function overrides ─────────────────────────────── */

/*
 * Return a function pointer to override the given Xbox VA, or NULL
 * to fall through to the auto-generated dispatch table.
 *
 * This is called on every indirect call (RECOMP_ICALL) and every
 * direct call through the dispatch table, so keep it fast. A chain
 * of if-statements on uint32_t compiles to a simple comparison
 * sequence; for large override tables, consider a sorted array
 * with binary search.
 *
 * Examples of common override patterns:
 *
 *   // Trace wrapper: log entry/exit around the generated function
 *   extern void sub_00012345(void);
 *   static void traced_sub_00012345(void) {
 *       fprintf(stderr, "[TRACE] sub_00012345 entered, eax=0x%08X\n", g_eax);
 *       sub_00012345();
 *       fprintf(stderr, "[TRACE] sub_00012345 returned, eax=0x%08X\n", g_eax);
 *   }
 *
 *   // Stub: skip a function entirely (return 0 in eax)
 *   static void stub_00067890(void) {
 *       g_eax = 0;
 *   }
 *
 *   // Fix: replace a broken lifted function with correct C
 *   static void fixed_sub_000ABCDE(void) {
 *       // Read arguments from stack/registers per calling convention
 *       uint32_t arg1 = g_ecx;
 *       uint32_t arg2 = MEM32(g_esp + 4);
 *       // ... correct implementation ...
 *       g_eax = result;
 *   }
 */
recomp_func_t recomp_lookup_manual(uint32_t xbox_va)
{
    /*
     * TODO: Add your overrides here. Examples:
     *
     * if (xbox_va == 0x00012345) return traced_sub_00012345;
     * if (xbox_va == 0x00067890) return stub_00067890;
     * if (xbox_va == 0x000ABCDE) return fixed_sub_000ABCDE;
     */

    (void)xbox_va;
    return (recomp_func_t)0;
}

/* Who made a failed call: the top of the guest stack holds its return address,
 * and further return addresses follow among the locals. */
static void icall_log_callers(void)
{
    uint32_t sp = g_esp, k;
    if (sp < 0x10000u || sp > 0x07FFF000u)
        return;
    fprintf(stderr, "  thread %lu esp %08X ecx %08X edx %08X, stack:", GetCurrentThreadId(), sp, g_ecx, g_edx);
    for (k = 0; k < 48; k++)
        fprintf(stderr, " %08X", *(const uint32_t *)((uintptr_t)(sp + 4 * k) + g_xbox_mem_offset));
    fprintf(stderr, "\n");
}

/* ── ICALL failure logging ─────────────────────────────────── */

/*
 * Called when RECOMP_ICALL cannot resolve a target address.
 * This usually means one of:
 *   - A vtable dispatch to an address not in the dispatch table
 *   - A function pointer loaded from uninitialized or corrupt memory
 *   - A kernel thunk address that the bridge doesn't handle
 *
 * During early bring-up you will see many of these. Most are harmless
 * (the ICALL macro pops the dummy return address and continues).
 * Focus on the ones that cause crashes or incorrect behavior.
 */
void recomp_icall_fail_log(uint32_t va)
{
    /* Once per address: a miss inside the main loop repeats every frame. */
    static uint32_t seen[256];
    static int count;
    for (int i = 0; i < count; i++)
        if (seen[i] == va)
            return;
    if (count < 256)
        seen[count++] = va;
    fprintf(stderr, "[ICALL] Failed to resolve VA 0x%08X (total calls: %llu)\n",
            va, (unsigned long long)g_icall_count);
    icall_log_callers();
    {
        extern void host_stack_here(void);
        host_stack_here();
    }

    /* Dump last 16 call targets from the ring buffer */
    fprintf(stderr, "  Recent ICALL targets:\n");
    for (int i = 0; i < 16; i++) {
        int idx = (g_icall_trace_idx - 16 + i) & 15;
        if (g_icall_trace[idx])
            fprintf(stderr, "    [%2d] 0x%08X\n", i, g_icall_trace[idx]);
    }
    fflush(stderr);
}

/* An indirect call whose target is not code: a null or wild function pointer.
 *
 * Skipping these is right -- calling a data address is worse -- but skipping
 * them *silently* is not. They almost always arrive inside a loop, so the
 * symptom is a hang with no output rather than a diagnosable null vtable call.
 *
 * Rate-limited per address: a spin can produce millions of these, and the
 * useful information is which addresses occur, not how often.
 */
void recomp_icall_not_code_log(uint32_t va)
{
    enum { SLOTS = 16 };
    static uint32_t seen[SLOTS];
    static uint64_t hits[SLOTS];
    static int count;
    int i;

    for (i = 0; i < count; i++)
        if (seen[i] == va)
            break;
    if (i == count) {
        if (count == SLOTS)
            return;
        seen[count] = va;
        hits[count] = 0;
        count++;
    }
    hits[i]++;
    /* Report at 1, 10, 100, 1000 ... rather than once. A single line says a
     * wild pointer was skipped; the progression says it is being skipped in a
     * loop, which is the difference between a curiosity and the reason the
     * title is hung. */
    {
        uint64_t n = hits[i];
        while (n >= 10 && n % 10 == 0)
            n /= 10;
        if (n != 1)
            return;
    }
    fprintf(stderr, "[ICALL] target 0x%08X is not code -- skipped %llu time(s) "
                    "(null or wild function pointer, at call #%llu)\n",
            va, (unsigned long long)hits[i],
            (unsigned long long)g_icall_count);
    icall_log_callers();
    fflush(stderr);
}

/* ── Untranslated instructions ───────────────────────────────────────────
 *
 * The lifter emits RECOMP_UNIMPL(text, va) at every instruction it has no
 * translation for, in place of the bare comment it used to leave. The
 * instruction is still a no-op; this only stops the omission being silent.
 * RECOMP_UNIMPL_TRAP=1 aborts at the first hit, at the guest address of the
 * cause rather than wherever the damage surfaces. */
#include <stdlib.h>
#include <string.h>

void recomp_unimpl(const char *text, uint32_t va)
{
    static int printed;
    const char *trap = getenv("RECOMP_UNIMPL_TRAP");
    int stop = trap && *trap && *trap != '0';

    /* Interrupt masking and cache write-back have nothing to act on here. */
    if (!strcmp(text, "cli") || !strcmp(text, "sti") || !strcmp(text, "wbinvd"))
        return;
    if (printed < 50 || stop) {
        printed++;
        fprintf(stderr,
                "[UNIMPL] untranslated instruction REACHED: `%s` at 0x%08X"
                " (a no-op; set RECOMP_UNIMPL_TRAP=1 to stop here)\n",
                text, va);
        fflush(stderr);
    }
    if (stop) abort();
}

#ifndef RECOMP_REG_BLOCK        /* else in the block */
/* RECOMP_RET_TRACK: the return address the last lifted `ret` took. */
HOST_TLS uint32_t g_ret_va;
HOST_TLS uint32_t g_ret_at;       /* and the stack slot it took it from */
/* 1 when the callee of the last call came back without taking its return address. */
HOST_TLS int g_ret_low;
#endif

/* RECOMP_ESP_CHECK: a callee came back with the guest stack pointer where it cannot be, or returned somewhere other than
 * its call site. Each callee is named once, with the chain of calls that led to it; __alloca_probe and the SEH prologue
 * move the stack pointer on purpose and show up here too. */
void recomp_esp_violation_log(uint32_t va, uint32_t esp0, uint32_t esp1, uint32_t want, uint32_t got)
{
    enum { SLOTS = 256 };
    static uint32_t seen[SLOTS];
    static int count;
    extern void host_stack_here(void);
    /* One line for each callee, and for a return elsewhere each pair of call site and place returned to. */
    uint32_t key = want ? va ^ (want * 2654435761u) ^ (got * 40503u) : va;
    int i;
    for (i = 0; i < count; i++)
        if (seen[i] == key)
            return;
    if (count == SLOTS)
        return;
    seen[count++] = key;
    if (want)
        fprintf(stderr, "[RET] sub_%08X returned to %08X, not to its call site %08X\n", va, got, want);
    else
        fprintf(stderr, "[ESP] after sub_%08X: esp %08X -> %08X (%+d beyond the return address); the last ret went to %08X"
                        " from the slot at %08X\n", va, esp0, esp1, (int)(esp1 - esp0 - 4u), g_ret_va, g_ret_at);
    host_stack_here();
    fflush(stderr);
}

/* A call or jump reached an address the translator has no code for (recomp_stubs_unresolved.c: targets it could not tell
 * were code). The stub only takes the return address off the stack, so whatever the game wanted to run there did not
 * run. Named once for each address, with the guest stack pointer, so that a player's log shows it. */
void recomp_stub_hit(uint32_t va)
{
    enum { SLOTS = 64 };
    static uint32_t seen[SLOTS];
    static int count;
    extern void host_stack_here(void);
    int i;
    for (i = 0; i < count; i++)
        if (seen[i] == va)
            return;
    if (count == SLOTS)
        return;
    seen[count++] = va;
    fprintf(stderr, "[STUB] the game went to 0x%08X, which was not translated: that code did not run (return address %08X)\n",
            va, g_xbox_mem_offset ? *(volatile uint32_t *)((uintptr_t)g_esp + (uintptr_t)g_xbox_mem_offset) : 0);
    host_stack_here();
    fflush(stderr);
}

/* RECOMP_FELL_OFF_LOG: translated code ran off the end of a function. */
void recomp_fell_off(uint32_t start, uint32_t end)
{
    static uint32_t seen[32];
    static int count;
    extern void host_stack_here(void);
    int i;
    for (i = 0; i < count; i++)
        if (seen[i] == start)
            return;
    if (count < 32)
        seen[count++] = start;
    fprintf(stderr, "[FELL OFF] sub_%08X ran off its end at 0x%08X\n", start, end);
    host_stack_here();
    fflush(stderr);
}
