"""Toolkit patch: colour surfaces that are not the screen.
A title renders into a surface of its own and then uses that surface as a texture (ESPN NFL 2K5 composes every team's
uniform that way, and draws the stadium's video board). The D3D11 path drew every surface into its one back buffer and
sampled guest memory for the texture, which nothing had written: black uniforms on every close-up player.
Now a surface the display never read from (PCRTC_START is looked at whenever the target is decided) and
whose pitch differs from the displayed ones gets a render target of its own; draws and clears go there while it is the
title's colour surface, and a texture at that address binds it. With no address reported nothing changes.
RECOMP_NO_OFFSCREEN=1 gives the old behaviour. Usage: patch_offscreen_targets.py <toolkit>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1])


def patch(rel, pairs):
    p = root / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, s.count(a), a[:70])
        s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))


patch("src/d3d/d3d8_device.c", [
    ("""static D3D8Surface *g_cur_rt = NULL;
""", """static D3D8Surface *g_cur_rt = NULL;
static UINT s_scissor_last[4] = { ~0u, ~0u, ~0u, ~0u };     /* what d3d8_SetScissorRect last set */
"""),
    ("""UINT                 d3d8_GetBackbufferWidth(void) { return g_device_state.logical_width; }
UINT                 d3d8_GetBackbufferHeight(void) { return g_device_state.logical_height; }
""", """/* With a render target of the title's own bound, that target's size: what is drawn into it is in its pixels. */
UINT                 d3d8_GetBackbufferWidth(void) { return g_cur_rt ? g_cur_rt->width : g_device_state.logical_width; }
UINT                 d3d8_GetBackbufferHeight(void) { return g_cur_rt ? g_cur_rt->height : g_device_state.logical_height; }
"""),
    ("""float d3d8_GetCanvasScaleX(void)
{
""", """float d3d8_GetCanvasScaleX(void)
{
    if (g_cur_rt)
        return 1.0f;                       /* a target of the title's own is not supersampled */
"""),
    ("""float d3d8_GetCanvasScaleY(void)
{
""", """float d3d8_GetCanvasScaleY(void)
{
    if (g_cur_rt)
        return 1.0f;
"""),
    ("""    if (!dsv) dsv = g_device_state.default_dsv;
    ID3D11DeviceContext_OMSetRenderTargets(g_device_state.d3d11_context, 1,
                                            &rtv, dsv);
    return S_OK;
""", """    /* The default depth buffer has the default target's size and fits no other. */
    if (!dsv && !g_cur_rt) dsv = g_device_state.default_dsv;
    ID3D11DeviceContext_OMSetRenderTargets(g_device_state.d3d11_context, 1,
                                            &rtv, dsv);
    {
        /* Draw over the whole of whichever target this is, and have the next
         * scissor rectangle scaled for it. */
        D3D11_VIEWPORT vp;
        vp.TopLeftX = 0.0f;
        vp.TopLeftY = 0.0f;
        vp.Width    = (FLOAT)(g_cur_rt ? g_cur_rt->width : g_device_state.width);
        vp.Height   = (FLOAT)(g_cur_rt ? g_cur_rt->height : g_device_state.height);
        vp.MinDepth = 0.0f;
        vp.MaxDepth = 1.0f;
        ID3D11DeviceContext_RSSetViewports(g_device_state.d3d11_context, 1, &vp);
        s_scissor_last[0] = ~0u;
    }
    return S_OK;
"""),
    ("""    static UINT last[4] = { ~0u, ~0u, ~0u, ~0u };
    float sx = d3d8_GetCanvasScaleX(), sy = d3d8_GetCanvasScaleY();
""", """    UINT *last = s_scissor_last;
    float sx = d3d8_GetCanvasScaleX(), sy = d3d8_GetCanvasScaleY();
"""),
])
patch("src/nv2a/nv2a_pgraph_d3d11.h", [
    ("""void pgraph_d3d11_set_surface_clip(uint32_t x, uint32_t y, uint32_t w, uint32_t h);
""", """void pgraph_d3d11_set_surface_clip(uint32_t x, uint32_t y, uint32_t w, uint32_t h);
/* Draw into a colour surface of the title's own (guest address, size in pixels), or into the screen again (addr 0).
 * A texture bound later at that address is this target. Returns 0 if there is no such target to draw into. */
int pgraph_d3d11_set_target(uint32_t addr, uint32_t w, uint32_t h);
"""),
])
patch("src/nv2a/nv2a_pgraph_d3d11.c", [
    ("""static int s_ready_tex_force;           /* next hit refills now (replace) */
""", """/* ---- colour surfaces that are not the screen ------------------------------
 * Each gets a render target of its own size, kept by guest address. */
typedef struct {
    uint32_t addr, w, h;
    IDirect3DTexture8 *tex;
    IDirect3DSurface8 *surf, *depth;
} OffTarget;
static OffTarget s_off[32];
static int s_off_n;
static OffTarget *s_off_now;            /* the one being drawn into, NULL = the screen */

static OffTarget *off_find(uint32_t addr)
{
    int i;
    for (i = 0; i < s_off_n; i++)
        if (s_off[i].addr == (addr & 0x0FFFFFFFu) && s_off[i].tex)
            return &s_off[i];
    return NULL;
}

static void off_release(OffTarget *o)
{
    if (o->depth) o->depth->lpVtbl->Release(o->depth);
    if (o->surf) o->surf->lpVtbl->Release(o->surf);
    if (o->tex) o->tex->lpVtbl->Release(o->tex);
    o->depth = NULL; o->surf = NULL; o->tex = NULL;
}

int pgraph_d3d11_set_target(uint32_t addr, uint32_t w, uint32_t h)
{
    IDirect3DDevice8 *dev = g_pg.initialized ? xbox_GetD3DDevice() : NULL;
    OffTarget *o;
    int i;

    if (!dev)
        return 0;
    if (!addr) {
        if (s_off_now) {
            dev->lpVtbl->SetRenderTarget(dev, NULL, NULL);
            s_off_now = NULL;
        }
        return 1;
    }
    addr &= 0x0FFFFFFFu;
    o = NULL;
    for (i = 0; i < s_off_n; i++)
        if (s_off[i].addr == addr)
            o = &s_off[i];
    if (o && o->tex && (o->w != w || o->h != h)) {
        if (s_off_now == o) {
            dev->lpVtbl->SetRenderTarget(dev, NULL, NULL);
            s_off_now = NULL;
        }
        off_release(o);                    /* the title reused the address for another size */
    }
    if (!o) {
        if (s_off_n == (int)(sizeof(s_off) / sizeof(s_off[0])))
            return 0;
        o = &s_off[s_off_n++];
        memset(o, 0, sizeof(*o));
        o->addr = addr;
    }
    if (!o->tex) {
        o->w = w; o->h = h;
        if (FAILED(dev->lpVtbl->CreateTexture(dev, w, h, 1, D3DUSAGE_RENDERTARGET, D3DFMT_A8R8G8B8,
                                              D3DPOOL_DEFAULT, &o->tex)) || !o->tex
                || FAILED(o->tex->lpVtbl->GetSurfaceLevel(o->tex, 0, &o->surf)) || !o->surf) {
            fprintf(stderr, "[PGRAPH-D3D11] no render target for surface 0x%08X (%ux%u)\\n", addr, w, h);
            off_release(o);
            return 0;
        }
        if (FAILED(dev->lpVtbl->CreateDepthStencilSurface(dev, w, h, D3DFMT_D24S8, 0, &o->depth)))
            o->depth = NULL;
        fprintf(stderr, "[PGRAPH-D3D11] surface 0x%08X (%ux%u) gets a render target of its own (#%d)\\n",
                addr, w, h, s_off_n);
        dev->lpVtbl->SetRenderTarget(dev, o->surf, o->depth);
        dev->lpVtbl->Clear(dev, 0, NULL, 1 | 2 | 4, 0, 1.0f, 0);
    } else {
        dev->lpVtbl->SetRenderTarget(dev, o->surf, o->depth);
    }
    s_off_now = o;
    return 1;
}

static int s_ready_tex_force;           /* next hit refills now (replace) */
"""),
    ("""    if (!width || !height) {
        dev->lpVtbl->SetTexture(dev, g_bind_stage, NULL);
        return 0;
    }

    for (i = 0; i < s_ready_tex_count; i++) {
""", """    if (!width || !height) {
        dev->lpVtbl->SetTexture(dev, g_bind_stage, NULL);
        return 0;
    }
    {
        /* A surface the title drew into: its pixels are in the render target
         * it was given, not in guest memory. */
        OffTarget *o = off_find(guest_addr);
        if (o && o != s_off_now) {
            tex = o->tex;
            goto bind;
        }
    }

    for (i = 0; i < s_ready_tex_count; i++) {
"""),
    ("""    dev->lpVtbl->SetTexture(dev, g_bind_stage, (IDirect3DBaseTexture8 *)tex);
    dev->lpVtbl->SetTextureStageState(dev, g_bind_stage, 1  /*COLOROP*/,   4 /*MODULATE*/);
""", """bind:
    dev->lpVtbl->SetTexture(dev, g_bind_stage, (IDirect3DBaseTexture8 *)tex);
    dev->lpVtbl->SetTextureStageState(dev, g_bind_stage, 1  /*COLOROP*/,   4 /*MODULATE*/);
"""),
])
patch("src/kernel/nv2a_pb_exec.c", [
    ("""static void ws_place_batch(int vsh, uint32_t used, const PgraphReadyVertex *ready, uint32_t n)
{
""", """/* ---- which surface the translator draws into -----------------------------
 * The screen's buffers are the ones the display reads from: PCRTC_START, noted
 * each time the target is decided (xbox_Nv2aSurfaceShown). A colour
 * surface that was never one of those, and whose pitch is not theirs, is one
 * the title renders for its own use, usually to sample as a texture afterwards:
 * it gets a render target of its own (pgraph_d3d11_set_target). A surface with
 * the screen's pitch stays on the screen (a back buffer is drawn before it is
 * first shown), and so does everything while no address has been reported. */
static uint32_t s_shown[8], s_shown_pitch;
static int s_shown_n;
static uint32_t s_tgt_addr, s_tgt_w, s_tgt_h;
static int s_tgt_off;                   /* 1 while the translator draws into a target of its own */

void xbox_Nv2aSurfaceShown(uint32_t addr)
{
    int i;
    addr &= 0x0FFFFFFFu;
    for (i = 0; i < s_shown_n; i++)
        if (s_shown[i] == addr)
            return;
    if (s_shown_n == 8) {
        memmove(s_shown, s_shown + 1, 7 * sizeof(s_shown[0]));
        s_shown_n = 7;
    }
    s_shown[s_shown_n++] = addr;
}

static void target_sync(void)
{
    extern void pgraph_d3d11_set_placement(float kx, float bx);
    extern void pgraph_d3d11_set_placement_y(float ky, float by);
    static int enabled = -1;
    uint32_t addr = dma_resolve(s_gpu.color_offset) & 0x0FFFFFFFu;
    uint32_t w = s_gpu.clip_x + s_gpu.clip_w, h = s_gpu.clip_y + s_gpu.clip_h;
    int off, i, shown = 0;

    if (enabled < 0)
        enabled = getenv("RECOMP_NO_OFFSCREEN") == NULL;
    {
        /* What the display reads from right now is a buffer of the screen. */
        extern uint32_t xbox_Nv2aRegRead(uint32_t va);
        uint32_t scan = xbox_Nv2aRegRead(0xFD600800u);     /* NV_PCRTC_START */
        if (scan)
            xbox_Nv2aSurfaceShown(scan);
    }
    for (i = 0; i < s_shown_n; i++)
        if (s_shown[i] == addr)
            shown = 1;
    if (shown)
        s_shown_pitch = s_gpu.pitch;       /* what a buffer of the screen looks like */
    off = enabled && !shown && s_shown_pitch && s_gpu.pitch && s_gpu.pitch != s_shown_pitch
          && w && h && w <= 4096 && h <= 4096;
    if (off == s_tgt_off && (!off || (addr == s_tgt_addr && w == s_tgt_w && h == s_tgt_h)))
        return;
    if (off && !pgraph_d3d11_set_target(addr, w, h))
        off = 0;
    if (!off)
        pgraph_d3d11_set_target(0, 0, 0);
    s_tgt_off = off; s_tgt_addr = addr; s_tgt_w = w; s_tgt_h = h;
    if (off) {
        pgraph_d3d11_set_placement(1.0f, 0.0f);
        pgraph_d3d11_set_placement_y(1.0f, 0.0f);
    }
    /* The scissor rectangle is scaled for the target it applies to. */
    pgraph_d3d11_set_surface_clip(s_gpu.clip_x, s_gpu.clip_y, s_gpu.clip_w, s_gpu.clip_h);
}

static void ws_place_batch(int vsh, uint32_t used, const PgraphReadyVertex *ready, uint32_t n)
{
"""),
    ("""    int cls;                               /* 0 3D, 1 centre, 2 left, 3 right, 4 stretch */

    if (k >= 1.0f)
        return;
""", """    int cls;                               /* 0 3D, 1 centre, 2 left, 3 right, 4 stretch */

    if (s_tgt_off)
        return;                            /* not the screen: nothing to place */
    if (k >= 1.0f)
        return;
"""),
    ("""                if (n >= 3)
                    ws_place_batch(vsh, used, gpu ? NULL : ready, n);
""", """                if (n >= 3)
                    target_sync();
                if (n >= 3)
                    ws_place_batch(vsh, used, gpu ? NULL : ready, n);
"""),
    ("""        if (fwd)
            pgraph_d3d11_method((int)subch, method, param);
""", """        if (fwd) {
            if (subch == 0 && method == NV097_CLEAR_SURFACE)
                target_sync();             /* a clear goes to the title's surface too */
            pgraph_d3d11_method((int)subch, method, param);
        }
"""),
])
