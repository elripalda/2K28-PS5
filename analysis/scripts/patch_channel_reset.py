"""Fourth toolkit patch: a title that re-creates its Direct3D device restarts the GPU's channel."""
import sys, pathlib
R = pathlib.Path(sys.argv[1])
def sub(rel, *pairs):
    p = R / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, a[:80], s.count(a)); s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
sub("src/kernel/xbox_memory_layout.c",
("static uint32_t s_run_pos;\nstatic volatile uint32_t *s_put_reg;\n", """static uint32_t s_run_pos;
static volatile uint32_t *s_put_reg;

/* Direct3D (re)initialised the hardware.
 *
 * Its initialisation puts the channel's GET and PUT at 0, writes a jump to the
 * new ring at physical address 0 and then sets PUT to the ring's base; the GPU
 * follows the jump. The registers it clears here (CACHE1's) are not the ones
 * the executor polls, so a title that releases its device and creates another
 * left the executor in the old ring, reading freed memory as commands. */
static volatile LONG s_channel_reset;

void xbox_Nv2aChannelReset(void)
{
    int i;
    if (!s_put_reg)
        return;
    InterlockedExchange(&s_channel_reset, 1);
    /* Until the executor has let go of the old ring, the caller must not go on
     * to submit in the new one. */
    for (i = 0; i < 200 && s_channel_reset; i++)
        Sleep(1);
    if (s_channel_reset)
        fprintf(stderr, "  [PB] channel reset not taken within 200 ms\\n");
}

/* Where the executor starts once PUT leaves 0: through the jump at physical 0. */
static uint32_t channel_start(uint32_t put)
{
    uint32_t w;
    if (!put)
        return 0;
    w = *(volatile uint32_t *)((uintptr_t)XBOX_CONTIG_BASE + g_memory_offset);
    if ((w & 3u) == 1u && (w & 0x0FFFFFFCu) && (w & 0x0FFFFFFCu) <= put)
        return w & 0x0FFFFFFCu;
    return put;
}
"""),
("""            {
                uint32_t g = *get & 0x0FFFFFFFu;
                if (s_get_written && g != s_get_written) {""", """            if (s_channel_reset) {
                extern void nv2a_pb_leave_subroutine(void);
                extern void kernel_nv2a_swm_reset(void);
                fprintf(stderr, "  [PB] channel reset: executor leaves 0x%08X, PUT was 0x%08X\\n",
                        s_run_pos, p);
                nv2a_pb_leave_subroutine();
                kernel_nv2a_swm_reset();
                *put = *get = 0;
                p = s_run_pos = s_last_put = s_get_written = 0;
                s_waiting = 0;
                InterlockedExchange(&s_channel_reset, 0);
            }
            {
                uint32_t g = *get & 0x0FFFFFFFu;
                if (s_get_written && g != s_get_written) {"""),
("""            if (!s_run_pos) {
                s_run_pos = p;
            } else if (s_run_pos != p""", """            if (!s_run_pos)
                s_run_pos = channel_start(p);
            if (s_run_pos && s_run_pos != p"""))
sub("src/kernel/kernel_bridge.c",
("""            g_connected_isr[vector] = interrupt_va;
""", """            /* The GPU's interrupt connected a second time: Direct3D is being set
             * up again, before it points the channel at its new ring. */
            if (vector == 3 && g_connected_isr[vector]) {
                extern void xbox_Nv2aChannelReset(void);
                xbox_Nv2aChannelReset();
            }
            g_connected_isr[vector] = interrupt_va;
"""),
("/* Present the next software method if the last one has been acknowledged.\n", """/* The channel restarted: software methods still queued belong to the old one. */
void kernel_nv2a_swm_reset(void)
{
    g_swm_head = g_swm_tail;
}

/* Present the next software method if the last one has been acknowledged.
"""))
