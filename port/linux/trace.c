/* A trace of translated functions, for the Ubuntu copy: LX_TRACE_FN=sub_000E6780 prints every instrumented function
 * entered and left while that one runs, with the guest stack pointer and where the last guest `ret` went.
 * LX_TRACE_MAX=N stops after N runs of it (2). Only objects built with -finstrument-functions report:
 *   bash port/linux/trace.sh recomp_0024 [recomp_0113 ...]     (and again with "off" to put them back)
 * Without those objects, and without LX_TRACE_FN, this file does nothing. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include "../src/host.h"
#include <xbox/xboxrecomp.h>
#ifndef RECOMP_REG_BLOCK
extern RECOMP_TLS uint32_t g_esp, g_ret_va, g_ret_at;
#endif

#define QUIET __attribute__((no_instrument_function))
static void *s_root;
static int s_tried, s_runs, s_max = 2;
static __thread int t_in, t_depth;

QUIET static const char *name_of(void *fn)
{
    Dl_info i;
    return dladdr(fn, &i) && i.dli_sname ? i.dli_sname : "?";
}

QUIET void __cyg_profile_func_enter(void *fn, void *site)
{
    (void)site;
    if (!s_tried) {
        const char *n = getenv("LX_TRACE_FN"), *m = getenv("LX_TRACE_MAX");
        s_tried = 1;
        if (m && atoi(m) > 0) s_max = atoi(m);
        if (n && *n) s_root = dlsym(RTLD_DEFAULT, n);
        if (n && *n) fprintf(stderr, "[T] tracing %s: %s\n", n, s_root ? "found" : "NOT FOUND");
    }
    if (!s_root)
        return;
    if (fn == s_root)
        t_in++;
    if (t_in) {
        fprintf(stderr, "[T] %*s> %s esp %08X\n", t_depth, "", name_of(fn), g_esp);
        t_depth++;
    }
}

QUIET void __cyg_profile_func_exit(void *fn, void *site)
{
    (void)site;
    if (!s_root || !t_in)
        return;
    t_depth--;
    fprintf(stderr, "[T] %*s< %s esp %08X, last ret to %08X from %08X\n", t_depth, "", name_of(fn), g_esp, g_ret_va, g_ret_at);
    if (fn == s_root && --t_in == 0 && ++s_runs >= s_max) {
        s_root = NULL;
        fflush(stderr);
    }
}
