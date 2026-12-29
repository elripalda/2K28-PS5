"""Toolkit patch: the one-CPU model (guest_cpu.c) and real suspension of guest threads on the PS5 as well as on Windows.
Both were behind _WIN32. ESPN NFL 2K5 needs them: its audio code makes a section atomic by raising its thread's priority,
and suspends threads (SuspendThread off Windows only counts). XBOX_HAVE_GUEST_CPU says where they are; the Windows calls
they use exist in win32_compat, which gains GetThreadId.
Apply after patch_guest_cpu_nt, _ring and _preempt. Usage: patch_guest_cpu_ps5.py <toolkit>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1])
def patch(rel, pairs):
    p = root / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, s.count(a), a[:70]); s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
patch("src/kernel/guest_cpu.h", [
    ("#define XBOX_GUEST_CPU_H\n\n#if defined(_WIN32)\n", "#define XBOX_GUEST_CPU_H\n\n#if defined(_WIN32) || defined(__PROSPERO__) || defined(XBOX_GUEST_CPU_POSIX)\n#define XBOX_HAVE_GUEST_CPU 1\n#endif\n#if defined(XBOX_HAVE_GUEST_CPU)\n"),
])
patch("src/kernel/guest_cpu.c", [
    ("#if defined(_WIN32)\nenum { MAX_WAITERS", "#if defined(XBOX_HAVE_GUEST_CPU)\nenum { MAX_WAITERS"),
    ("    SetThreadPriorityBoost(GetCurrentThread(), TRUE);       /* TRUE = no boost */\n",
     "#if defined(_WIN32)\n    SetThreadPriorityBoost(GetCurrentThread(), TRUE);       /* TRUE = no boost */\n#endif\n"),
])
patch("src/kernel/kernel_thread.c", [
    ("#if defined(_WIN32)\nenum { SUSPEND_SLOTS = 64 };", "#if defined(XBOX_HAVE_GUEST_CPU)\nenum { SUSPEND_SLOTS = 64 };"),
])
patch("src/kernel/kernel_bridge.c", [
    ("    SetThreadPriority(host, want);\n#if defined(_WIN32)\n", "    SetThreadPriority(host, want);\n#if defined(XBOX_HAVE_GUEST_CPU)\n"),
    ("#if defined(_WIN32)\n    /* Nor a thread the title has raised to the top:", "#if defined(XBOX_HAVE_GUEST_CPU)\n    /* Nor a thread the title has raised to the top:"),
])
patch("src/platform/win32_compat.h", [("DWORD  GetCurrentThreadId(void);\n", "DWORD  GetCurrentThreadId(void);\nDWORD  GetThreadId(HANDLE h);\n")])
patch("src/platform/win32_compat.c", [
    ("DWORD GetCurrentProcessId(void) { return (DWORD)getpid(); }\n",
     "DWORD GetThreadId(HANDLE h)\n{\n    w32_object *o = (w32_object *)h;\n    if (h == PSEUDO_CURRENT_THREAD)\n        return GetCurrentThreadId();\n"
     "    return o && o->kind == K_THREAD ? o->tid : 0;\n}\n\nDWORD GetCurrentProcessId(void) { return (DWORD)getpid(); }\n"),
])
