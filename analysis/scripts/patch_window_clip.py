"""Toolkit patch: the NV2A window clip (D3D8 SetScissors), so lists and panels are cut at their edges.
Usage: patch_window_clip.py <toolkit>"""
import sys, pathlib
R = pathlib.Path(sys.argv[1])
def sub(rel, *pairs):
    p = R / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, a[:80], s.count(a)); s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
sub("src/kernel/nv2a_pb_exec.c",
("static void note_unhandled(uint32_t method, uint32_t param)\n", '''/* The window clip: eight rectangles (min and max pixel, both inside) that
 * D3DDevice_SetScissors programs. Type 0 draws inside them, 1 outside. */
static uint32_t s_wclip_type, s_wclip_h[8], s_wclip_v[8];

static int window_clip_method(uint32_t method, uint32_t param)
{
    if (method == 0x02B4)
        s_wclip_type = param;
    else if (method >= 0x02C0 && method < 0x02E0)
        s_wclip_h[(method - 0x02C0) >> 2] = param;
    else if (method >= 0x02E0 && method < 0x0300)
        s_wclip_v[(method - 0x02E0) >> 2] = param;
    else
        return 0;
    return 1;
}

/* The surface clip narrowed by the window clip. Several inside rectangles are
 * taken as the box around them; outside rectangles, and rectangles that were
 * never given a size, leave the surface clip as it is. */
static void apply_draw_clip(void)
{
    uint32_t x0 = ~0u, y0 = ~0u, x1 = 0, y1 = 0, i;
    uint32_t cx = s_gpu.clip_x, cy = s_gpu.clip_y, cr = cx + s_gpu.clip_w, cb = cy + s_gpu.clip_h;
    if (!(s_wclip_type & 1) && s_gpu.clip_w && s_gpu.clip_h) {
        for (i = 0; i < 8; i++) {
            uint32_t a = s_wclip_h[i] & 0xFFF, b = ((s_wclip_h[i] >> 16) & 0xFFF) + 1;
            uint32_t c = s_wclip_v[i] & 0xFFF, d = ((s_wclip_v[i] >> 16) & 0xFFF) + 1;
            if (b <= a + 1 || d <= c + 1) continue;
            if (a < x0) x0 = a;
            if (c < y0) y0 = c;
            if (b > x1) x1 = b;
            if (d > y1) y1 = d;
        }
        if (x1) {
            if (x0 > cx) cx = x0;
            if (y0 > cy) cy = y0;
            if (x1 < cr) cr = x1;
            if (y1 < cb) cb = y1;
            if (cr <= cx || cb <= cy) { cx = cy = 4095; cr = cb = 4096; }   /* nothing shows */
        }
    }
    {   /* RECOMP_CLIP_LOG=1: each new rectangle, once */
        static int log = -1;
        static uint32_t seen[256][2];
        static int n;
        uint32_t k0 = cx << 16 | cr, k1 = cy << 16 | cb;
        if (log < 0) log = getenv("RECOMP_CLIP_LOG") != NULL;
        if (log) {
            int j = 0;
            while (j < n && (seen[j][0] != k0 || seen[j][1] != k1)) j++;
            if (j == n && n < 256) {
                seen[n][0] = k0; seen[n++][1] = k1;
                fprintf(stderr, "  [CLIP] flip %u: %u,%u to %u,%u of surface %ux%u+%u+%u\\n", s_gpu.flips,
                        cx, cy, cr, cb, s_gpu.clip_w, s_gpu.clip_h, s_gpu.clip_x, s_gpu.clip_y);
            }
        }
    }
    pgraph_d3d11_set_surface_clip(cx, cy, cr - cx, cb - cy);
}

static void note_unhandled(uint32_t method, uint32_t param)
'''),
("                pgraph_d3d11_set_surface_clip(s_gpu.clip_x, s_gpu.clip_y, s_gpu.clip_w, s_gpu.clip_h);\n", "                apply_draw_clip();\n"),
('''    /* Vertex programs, their constants and the transform mode. */
    switch (method) {
    case NV097_SET_SURFACE_CLIP_HORIZONTAL:''','''    if (window_clip_method(method, param))
        return;
    /* Vertex programs, their constants and the transform mode. */
    switch (method) {
    case NV097_SET_SURFACE_CLIP_HORIZONTAL:'''))
