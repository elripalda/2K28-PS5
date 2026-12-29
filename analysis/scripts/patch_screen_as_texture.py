"""Toolkit patch: a title that samples the screen's own buffer as a texture gets the last finished frame.
ESPN NFL 2K5 shows the picture on the stadium's video board by binding the display buffer (0x032E4000, 720x480, linear
X8R8G8B8) as a texture. The frame is on the GPU here, not in guest memory, so the board showed the texture's empty
bytes: flat grey. Now the buffers the display reads from are known to the translator (pgraph_d3d11_note_screen_buffer);
while one is being sampled, each finished frame is copied GPU-side into a texture of the back buffer's size, and that is
what the bind gets.
Apply after patch_offscreen_targets.py and patch_texture_cache.py. Usage: patch_screen_as_texture.py <toolkit>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1])


def patch(rel, pairs):
    p = root / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, s.count(a), a[:70])
        s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))


patch("src/d3d/d3d8_resources.c", [
    ("""static const IDirect3DSurface8Vtbl g_sf_vtbl = {
""", """/* The top level of one surface copied into another of the same size and format, on the GPU. */
HRESULT d3d8_CopySurfaceGpu(IDirect3DSurface8 *dst, IDirect3DSurface8 *src)
{
    D3D8Surface *d = dst ? sf_from_iface(dst) : NULL, *s = src ? sf_from_iface(src) : NULL;
    D3D11_TEXTURE2D_DESC a, b;
    if (!d || !s || !d->d3d11_texture || !s->d3d11_texture)
        return E_FAIL;
    ID3D11Texture2D_GetDesc(d->d3d11_texture, &a);
    ID3D11Texture2D_GetDesc(s->d3d11_texture, &b);
    if (a.Width != b.Width || a.Height != b.Height || a.Format != b.Format
            || a.SampleDesc.Count != 1 || b.SampleDesc.Count != 1)
        return E_FAIL;
    ID3D11DeviceContext_CopySubresourceRegion(d3d8_GetD3D11Context(),
        (ID3D11Resource *)d->d3d11_texture, d->subresource, 0, 0, 0,
        (ID3D11Resource *)s->d3d11_texture, s->subresource, NULL);
    return S_OK;
}

static const IDirect3DSurface8Vtbl g_sf_vtbl = {
"""),
])
patch("src/nv2a/nv2a_pgraph_d3d11.c", [
    ("""static int s_ready_tex_force;           /* next hit refills now (replace) */
""", """/* ---- the screen's buffers sampled as textures -----------------------------
 * A title that binds a buffer the display reads from (a stadium's video board showing the game) gets the last
 * finished frame: copied at each frame's end while such a bind was seen in the last two seconds. */
static uint32_t s_screen_addr[8];
static int s_screen_n;
static IDirect3DTexture8 *s_screen_tex;
static IDirect3DSurface8 *s_screen_surf;
static uint32_t s_screen_w, s_screen_h;
static unsigned s_screen_wanted;

void pgraph_d3d11_note_screen_buffer(uint32_t addr)
{
    int i;
    addr &= 0x0FFFFFFFu;
    for (i = 0; i < s_screen_n; i++)
        if (s_screen_addr[i] == addr)
            return;
    if (s_screen_n < 8)
        s_screen_addr[s_screen_n++] = addr;
}

static int screen_buffer(uint32_t addr)
{
    int i;
    addr &= 0x0FFFFFFFu;
    for (i = 0; i < s_screen_n; i++)
        if (s_screen_addr[i] == addr)
            return 1;
    return 0;
}

static void screen_copy(IDirect3DDevice8 *dev)
{
    extern HRESULT d3d8_CopySurfaceGpu(IDirect3DSurface8 *dst, IDirect3DSurface8 *src);
    IDirect3DSurface8 *bb = NULL;
    D3DSURFACE_DESC d;
    static int told;

    if (!s_screen_wanted || getenv("RECOMP_NO_SCREEN_TEXTURE"))
        return;
    s_screen_wanted--;
    if (FAILED(dev->lpVtbl->GetBackBuffer(dev, 0, 0, &bb)) || !bb)
        return;
    memset(&d, 0, sizeof(d));
    if (SUCCEEDED(bb->lpVtbl->GetDesc(bb, &d)) && d.Width && d.Height) {
        if (s_screen_tex && (s_screen_w != d.Width || s_screen_h != d.Height)) {
            s_screen_surf->lpVtbl->Release(s_screen_surf);
            s_screen_tex->lpVtbl->Release(s_screen_tex);
            s_screen_surf = NULL; s_screen_tex = NULL;
        }
        if (!s_screen_tex) {
            /* A8B8G8R8: the back buffer's own layout, so the copy is a plain one. */
            if (FAILED(dev->lpVtbl->CreateTexture(dev, d.Width, d.Height, 1, D3DUSAGE_RENDERTARGET, D3DFMT_A8B8G8R8,
                                                  D3DPOOL_DEFAULT, &s_screen_tex)) || !s_screen_tex
                    || FAILED(s_screen_tex->lpVtbl->GetSurfaceLevel(s_screen_tex, 0, &s_screen_surf)) || !s_screen_surf) {
                if (s_screen_tex) s_screen_tex->lpVtbl->Release(s_screen_tex);
                s_screen_tex = NULL; s_screen_surf = NULL;
            }
            s_screen_w = d.Width; s_screen_h = d.Height;
        }
        if (s_screen_surf) {
            HRESULT hr = d3d8_CopySurfaceGpu(s_screen_surf, bb);
            if (!told) {
                told = 1;
                fprintf(stderr, "[PGRAPH-D3D11] the screen is sampled as a texture: frames copied at %ux%u (%s)\\n",
                        (unsigned)d.Width, (unsigned)d.Height, SUCCEEDED(hr) ? "ok" : "copy refused");
            }
        }
    }
    bb->lpVtbl->Release(bb);
}

static int s_ready_tex_force;           /* next hit refills now (replace) */
"""),
    ("""        OffTarget *o = off_find(guest_addr);
        if (o && o != s_off_now) {
            tex = o->tex;
            goto bind;
        }
""", """        OffTarget *o = off_find(guest_addr);
        if (o && o != s_off_now) {
            tex = o->tex;
            goto bind;
        }
        if (screen_buffer(guest_addr)) {
            s_screen_wanted = 120;
            if (s_screen_tex) {
                tex = (IDirect3DTexture8 *)s_screen_tex;
                goto bind;
            }
        }
"""),
    ("""void pgraph_d3d11_frame_end(void)
{
    pgraph_d3d11_flush();
""", """void pgraph_d3d11_frame_end(void)
{
    pgraph_d3d11_flush();
    if (s_screen_wanted && g_pg.initialized && xbox_GetD3DDevice())
        screen_copy(xbox_GetD3DDevice());
"""),
])
patch("src/kernel/nv2a_pb_exec.c", [
    ("""    s_shown[s_shown_n++] = addr;
}
""", """    s_shown[s_shown_n++] = addr;
    {
        extern void pgraph_d3d11_note_screen_buffer(uint32_t addr);
        pgraph_d3d11_note_screen_buffer(addr);
    }
}
"""),
])
