"""Toolkit patch: xbox_Nv2aBusyMs() -- milliseconds since it was last asked that the push-buffer executor was at work:
inside nv2a_pb_run and not waiting for the next 1/60 s. Time spent with nothing to do (the title has not submitted
more yet) does not count. Apply after patch_pace_wait.py. Usage: patch_busy_ms.py <toolkit>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1])
def patch(rel, pairs):
    p = root / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, s.count(a), a[:70]); s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
patch("src/kernel/nv2a_pb_exec.c", [("""double xbox_Nv2aPaceWaitMs(void) { double w = s_pace_wait_ms; s_pace_wait_ms = 0; return w; }
""", """static LONGLONG s_run_from;             /* counter value since when the executor has been in a run, 0 = idle */
static double s_run_ms;
static void run_account(LONGLONG from_next)
{
    LARGE_INTEGER t, f;
    QueryPerformanceCounter(&t);
    if (s_run_from) {
        QueryPerformanceFrequency(&f);
        s_run_ms += (double)(t.QuadPart - s_run_from) * 1000.0 / (double)f.QuadPart;
    }
    s_run_from = from_next ? t.QuadPart : 0;
}
void xbox_Nv2aRunning(int on) { run_account(on); }
double xbox_Nv2aBusyMs(void)
{
    double w;
    if (s_run_from)
        run_account(1);
    w = s_run_ms - s_pace_wait_ms;
    s_run_ms = s_pace_wait_ms = 0;
    return w > 0 ? w : 0;
}
""")])
p = root / "src/kernel/xbox_memory_layout.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
i = s.index("                at = nv2a_pb_run(XBOX_CONTIG_BASE | s_run_pos,"); j = s.index(";\n", i) + 2
s = s[:i] + "                {\n                    extern void xbox_Nv2aRunning(int on);\n                    xbox_Nv2aRunning(1);\n" + s[i:j] + "                    xbox_Nv2aRunning(0);\n                }\n" + s[j:]
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
