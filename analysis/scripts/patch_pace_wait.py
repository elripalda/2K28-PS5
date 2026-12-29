"""Toolkit patch: xbox_Nv2aPaceWaitMs() -- milliseconds flip_pace() has waited since it was last asked, for a frame
counter that shows the work in a frame apart from the wait for the next one. Usage: patch_pace_wait.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/kernel/nv2a_pb_exec.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
def one(a, c):
    global s
    assert s.count(a) == 1, (s.count(a), a[:60]); s = s.replace(a, c)
one("static void flip_pace(void)\n{\n", """static double s_pace_wait_ms;
double xbox_Nv2aPaceWaitMs(void) { double w = s_pace_wait_ms; s_pace_wait_ms = 0; return w; }

static void flip_pace(void)
{
""")
one("""    if (next.QuadPart && now.QuadPart < next.QuadPart) {
        LONGLONG left_ms""", """    if (next.QuadPart && now.QuadPart < next.QuadPart) {
        LONGLONG began = now.QuadPart;
        LONGLONG left_ms""")
one("""        do {
            QueryPerformanceCounter(&now);
        } while (now.QuadPart < next.QuadPart);
""", """        do {
            QueryPerformanceCounter(&now);
        } while (now.QuadPart < next.QuadPart);
        s_pace_wait_ms += (double)(now.QuadPart - began) * 1000.0 / (double)freq.QuadPart;
""")
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
