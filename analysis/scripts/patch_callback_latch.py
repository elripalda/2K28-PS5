"""Eighth toolkit patch: a software method carries the clear values in force when the GPU reached it; a thread at the
title's top priority is never held for the GPU. Apply after patch_gpu_callback.py."""
import sys, pathlib
R = pathlib.Path(sys.argv[1])
def sub(rel, *pairs):
    p = R / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, a[:80], s.count(a)); s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
sub("src/kernel/nv2a_pb_exec.c", ("""    if (subch == 0 && method == 0x1D8C)
        xbox_Nv2aRegWrite(0xFD401A88u, param);      /* PGRAPH_ZSTENCILCLEARVALUE */
    if (subch == 0 && method == 0x1D90)
        xbox_Nv2aRegWrite(0xFD40186Cu, param);      /* PGRAPH_COLORCLEARVALUE */
""", """    if (subch == 0 && (method == 0x1D8C || method == 0x1D90)) {
        extern void kernel_nv2a_clear_value(int colour, uint32_t value);
        kernel_nv2a_clear_value(method == 0x1D90, param);
    }
"""))
sub("src/kernel/kernel_bridge.c",
("static struct { uint32_t method, data; } g_swm_queue[PGRAPH_SWM_QUEUE];\n", """static struct { uint32_t method, data, zclear, cclear; } g_swm_queue[PGRAPH_SWM_QUEUE];

/* The clear values as of the last command executed. They reach the registers
 * with the software method that follows them, not before: Direct3D restores the
 * real clear value right after the NOP, and a handler that ran a little late
 * called that instead of the title's callback. */
static uint32_t s_swm_zclear, s_swm_cclear;
void kernel_nv2a_clear_value(int colour, uint32_t value)
{
    if (colour)
        s_swm_cclear = value;
    else
        s_swm_zclear = value;
}
"""),
("    g_swm_queue[tail].data = data;\n", "    g_swm_queue[tail].data = data;\n    g_swm_queue[tail].zclear = s_swm_zclear;\n    g_swm_queue[tail].cclear = s_swm_cclear;\n"),
("    data = g_swm_queue[g_swm_head].data;\n", "    data = g_swm_queue[g_swm_head].data;\n    nv2a_wr(0x00401A88u, g_swm_queue[g_swm_head].zclear);     /* PGRAPH_ZSTENCILCLEARVALUE */\n    nv2a_wr(0x0040186Cu, g_swm_queue[g_swm_head].cclear);     /* PGRAPH_COLORCLEARVALUE */\n"),
("    QueryPerformanceCounter(&t0);\n    QueryPerformanceFrequency(&f);\n    if (t0.QuadPart < pause_until)\n", """#if defined(_WIN32)
    /* Nor a thread the title has raised to the top: on the console nothing of
     * the title's runs beside it until it lowers itself again, and ESPN NFL
     * 2K5's audio code keeps the priority to go back to in one global. */
    if (GetThreadPriority(GetCurrentThread()) == THREAD_PRIORITY_TIME_CRITICAL)
        return;
#endif
    QueryPerformanceCounter(&t0);
    QueryPerformanceFrequency(&f);
    if (t0.QuadPart < pause_until)
"""))
