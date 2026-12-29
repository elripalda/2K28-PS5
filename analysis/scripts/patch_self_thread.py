"""Toolkit patch (win32_compat, everything but Windows): the current-thread handle works in every thread function.
GetCurrentThread() is -2 on the Xbox and on Windows. GetExitCodeThread, ResumeThread, SuspendThread and TerminateThread
took it for an object and read address -2: ESPN NFL 2K5's audio code asks for its own thread by that handle and the
first PS5 build crashed there. And a thread not made by CreateThread (the title's main thread) had no object, so its
priority was never kept: GetThreadPriority always said normal. Now such a thread gets an object when first asked for.
Apply after patch_guest_cpu_ps5.py. Usage: patch_self_thread.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/platform/win32_compat.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
def one(a, c, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:80]); s = s.replace(a, c)
one("""DWORD GetThreadId(HANDLE h)
{
    w32_object *o = (w32_object *)h;
    if (h == PSEUDO_CURRENT_THREAD)
        return GetCurrentThreadId();
    return o && o->kind == K_THREAD ? o->tid : 0;
}
""", """static w32_object *obj_alloc(w32_kind kind);
/* The calling thread's object. A thread CreateThread did not make gets one here; it lives as long as the program. */
static w32_object *self_obj(void)
{
    if (!t_self_obj) {
        w32_object *o = obj_alloc(K_THREAD);
        o->tid = GetCurrentThreadId();
        o->thread = pthread_self();
        t_self_obj = o;
        if (t_gc)
            gc_bind_self(t_gc);
    }
    return t_self_obj;
}
/* The thread a handle names, NULL if it names none. */
static w32_object *thread_of(HANDLE h)
{
    if (h == PSEUDO_CURRENT_THREAD)
        return self_obj();
    if (!h || h == PSEUDO_CURRENT_PROCESS || ((w32_object *)h)->kind != K_THREAD)
        return NULL;
    return (w32_object *)h;
}

DWORD GetThreadId(HANDLE h)
{
    w32_object *o = thread_of(h);
    return o ? o->tid : 0;
}
""")
one("HANDLE GetCurrentThread(void)   { return t_self_obj ? (HANDLE)t_self_obj : PSEUDO_CURRENT_THREAD; }\n", "HANDLE GetCurrentThread(void)   { return (HANDLE)self_obj(); }\n")
one("    w32_object *o = (w32_object *)h;\n    if (!o || o->kind != K_THREAD || !exitCode) return FALSE;\n", "    w32_object *o = thread_of(h);\n    if (!o || !exitCode) return FALSE;\n")
one("    w32_object *o = (w32_object *)h;\n    if (!o || o->kind != K_THREAD) return (DWORD)-1;\n", "    w32_object *o = thread_of(h);\n    if (!o) return (DWORD)-1;\n", 2)
one("    w32_object *o = (w32_object *)h;\n    if (!o || o->kind != K_THREAD) return FALSE;\n    pthread_cancel", "    w32_object *o = thread_of(h);\n    if (!o) return FALSE;\n    pthread_cancel")
one("    w32_object *o = (h == PSEUDO_CURRENT_THREAD) ? t_self_obj : (w32_object *)h;\n", "    w32_object *o = thread_of(h);\n", 2)
one("    w32_object *o = (thread == PSEUDO_CURRENT_THREAD) ? t_self_obj : (w32_object *)thread;\n", "    w32_object *o = thread_of(thread);\n")
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
