"""Toolkit patch: lines with an end at or behind the camera are clipped like triangles are.
Lines go to the renderer already in screen space; an end with w <= 0 came out of the divide mirrored, so the line ran
from its good end across the picture to nowhere. ESPN NFL 2K5 outlines its blended ground decals (shadows, the scrimmage
and first-down lines, the goal posts) with smoothed one-pixel lines for edge anti-aliasing; the outlines of decals
behind the camera showed as dashed black lines over the field. Lines, loops and strips are now cut at the camera plane
in clip space (and a loop gets its closing segment); a segment wholly behind it is dropped.
Apply after patch_dot_texture_modes.py. Usage: patch_clip_lines.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/nv2a/nv2a_pgraph_d3d11.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")


def one(a, c):
    global s
    assert s.count(a) == 1, (s.count(a), a[:70])
    s = s.replace(a, c)


one("""/* The render state both vertex paths draw with: the title's depth, blend,
""", """/* Lines, a line loop or a line strip with any end at or behind the camera, as a list of clipped segments; NULL if
 * none is. Cut at w = 1 (a title's unit this close to the eye is out of the picture) so the cut end stays a number
 * the rasterizer can use. */
static PgraphReadyVertex *clip_lines_w(uint32_t mode, const PgraphReadyVertex *v,
                                       uint32_t count, uint32_t *out_count)
{
    static PgraphReadyVertex *buf;
    static uint32_t cap;
    const float near_w = 1.0f;
    uint32_t i, segs, o = 0;
    int any = 0;

    for (i = 0; i < count; i++)
        if (!(v[i].w > near_w)) { any = 1; break; }
    if (!any || mode < 2 || mode > 4 || count < 2)
        return NULL;
    segs = mode == 2 ? count / 2 : mode == 3 ? count : count - 1;
    if (segs * 2 > cap) {
        PgraphReadyVertex *nb = (PgraphReadyVertex *)realloc(buf, (size_t)segs * 2 * sizeof *buf);
        if (!nb)
            return NULL;
        buf = nb;
        cap = segs * 2;
    }
    for (i = 0; i < segs; i++) {
        const PgraphReadyVertex *p = mode == 2 ? &v[i * 2] : &v[i];
        const PgraphReadyVertex *q = mode == 2 ? &v[i * 2 + 1] : &v[(i + 1) % count];
        int pin = p->w > near_w, qin = q->w > near_w, ch;
        PgraphReadyVertex r;
        float t;
        uint32_t col = 0;
        if (!pin && !qin)
            continue;
        if (pin && qin) {
            buf[o++] = *p; buf[o++] = *q;
            continue;
        }
        t = (near_w - p->w) / (q->w - p->w);
        r.x = (p->x * p->w + t * (q->x * q->w - p->x * p->w)) / near_w;
        r.y = (p->y * p->w + t * (q->y * q->w - p->y * p->w)) / near_w;
        r.z = (p->z * p->w + t * (q->z * q->w - p->z * p->w)) / near_w;
        r.w = near_w;
        r.u = p->u + t * (q->u - p->u);
        r.v = p->v + t * (q->v - p->v);
        for (ch = 0; ch < 4; ch++) {
            float cp = (float)((p->color >> (ch * 8)) & 0xFF), cq = (float)((q->color >> (ch * 8)) & 0xFF);
            float cv = cp + t * (cq - cp);
            col |= (uint32_t)(cv < 0 ? 0 : cv > 255 ? 255 : cv + 0.5f) << (ch * 8);
        }
        r.color = col;
        buf[o++] = pin ? *p : r;
        buf[o++] = pin ? r : *q;
    }
    *out_count = o;
    return buf;
}

/* The render state both vertex paths draw with: the title's depth, blend,
""")
one("""        clipped = no_clip ? NULL : clip_batch_w(nv2a_prim_mode, verts, count, &clipped_n);
        if (clipped) {
""", """        clipped = no_clip ? NULL : clip_lines_w(nv2a_prim_mode, verts, count, &clipped_n);
        if (clipped) {
            if (clipped_n < 2)
                return;
            verts = clipped;
            count = clipped_n;
            nv2a_prim_mode = 2;             /* now a line list */
        }
        clipped_n = 0;
        clipped = no_clip ? NULL : clip_batch_w(nv2a_prim_mode, verts, count, &clipped_n);
        if (clipped) {
""")
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
