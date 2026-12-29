"""Toolkit patch: the title's mip levels are uploaded, and used.
Every texture went to the GPU as its top level alone, so anything drawn smaller than its texture (a crowd, signs and
stands across a stadium, far yard lines) was sampled without any pre-filtering and sparkled as the camera moved; at
1440 lines there is three times as much of that as on the console. Now the levels the title supplies (SET_TEXTURE_FORMAT
bits 16-19) are uploaded: as they lie in guest memory for compressed and swizzled textures, expanded level by level for
palettised ones. A texture with levels gets the mip filter the title asked for and anisotropic filtering
(RECOMP_ANISO=n, default 8; 1 turns it off). RECOMP_NO_MIPS=1 brings back single-level uploads.
Apply after patch_texture_cache.py and patch_screen_as_texture.py. Usage: patch_mip_levels.py <toolkit>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1])


def patch(rel, pairs):
    p = root / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, s.count(a), a[:70])
        s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))


patch("src/nv2a/nv2a_pgraph_d3d11.c", [
    # how many levels the next texture's data holds
    ("""static int ready_tex_fill(IDirect3DTexture8 *tex, const void *data,
                          uint32_t width, uint32_t height, uint32_t nv2a_format)
{
    D3DLOCKED_RECT lr;
    int compressed;
    uint32_t bpp;
    uint32_t bytes = ready_tex_bytes(nv2a_format, width, height, &compressed, &bpp);
    uint32_t row = width * bpp;
    const uint8_t *rows = (const uint8_t *)data;

    memset(&lr, 0, sizeof(lr));
    if (FAILED(tex->lpVtbl->LockRect(tex, 0, &lr, NULL, 0)) || !lr.pBits)
        return 0;
""", """static int ready_tex_fill_level(IDirect3DTexture8 *tex, uint32_t level, const void *data,
                                uint32_t width, uint32_t height, uint32_t nv2a_format);

/* The levels the data of the next set_texture_ready holds, one after the other (1 = the top level alone), and
 * how many each stage's bound texture has. */
static uint32_t s_next_levels = 1;
static uint32_t g_levels_bound[4];
void pgraph_d3d11_set_texture_levels(uint32_t levels)
{
    static int off = -1;
    if (off < 0)
        off = getenv("RECOMP_NO_MIPS") != NULL;
    s_next_levels = (levels && !off) ? levels : 1;
}

/* Levels a texture of this size is given: no more than it has sizes for. */
static uint32_t ready_levels(uint32_t width, uint32_t height, uint32_t want)
{
    uint32_t n = 1, m = width > height ? width : height;
    while (n < want && (m >> n))
        n++;
    return n;
}

/* Every level, top first, from data that holds them one after the other. */
static int ready_tex_fill(IDirect3DTexture8 *tex, const void *data,
                          uint32_t width, uint32_t height, uint32_t nv2a_format, uint32_t levels)
{
    const uint8_t *at = (const uint8_t *)data;
    uint32_t lv;
    for (lv = 0; lv < levels; lv++) {
        uint32_t lw = (width >> lv) ? (width >> lv) : 1, lh = (height >> lv) ? (height >> lv) : 1, bpp;
        int compressed;
        if (!ready_tex_fill_level(tex, lv, at, lw, lh, nv2a_format))
            return lv != 0;                 /* a level short: the ones above it are in */
        at += ready_tex_bytes(nv2a_format, lw, lh, &compressed, &bpp);
    }
    return 1;
}

static int ready_tex_fill_level(IDirect3DTexture8 *tex, uint32_t level, const void *data,
                                uint32_t width, uint32_t height, uint32_t nv2a_format)
{
    D3DLOCKED_RECT lr;
    int compressed;
    uint32_t bpp;
    uint32_t bytes = ready_tex_bytes(nv2a_format, width, height, &compressed, &bpp);
    uint32_t row = width * bpp;
    const uint8_t *rows = (const uint8_t *)data;

    memset(&lr, 0, sizeof(lr));
    if (FAILED(tex->lpVtbl->LockRect(tex, level, &lr, NULL, 0)) || !lr.pBits)
        return 0;
"""),
    ("""    tex->lpVtbl->UnlockRect(tex, 0);
    return 1;
}

/* ---- colour surfaces that are not the screen""", """    tex->lpVtbl->UnlockRect(tex, level);
    return 1;
}

/* ---- colour surfaces that are not the screen"""),
    ("""    ULONGLONG used_ms;                  /* last bound, for eviction */
} s_ready_tex[READY_TEX_CACHE];""", """    ULONGLONG used_ms;                  /* last bound, for eviction */
    uint32_t levels;                    /* mip levels it was made with */
} s_ready_tex[READY_TEX_CACHE];"""),
    ("""            tex = s_ready_tex[i].tex;
            s_ready_tex[i].used_ms = GetTickCount64();
""", """            tex = s_ready_tex[i].tex;
            s_ready_tex[i].used_ms = GetTickCount64();
            g_levels_bound[g_bind_stage] = s_ready_tex[i].levels;
"""),
    ("""                    && ready_tex_fill(tex, data, width, height, nv2a_format)) {
                static uint32_t refreshed;""", """                    && ready_tex_fill(tex, data, width, height, nv2a_format,
                                      s_next_levels < s_ready_tex[i].levels ? s_next_levels : s_ready_tex[i].levels)) {
                static uint32_t refreshed;"""),
    ("""        if (FAILED(dev->lpVtbl->CreateTexture(dev, width, height, 1, 0,
                                              nv2a_format, 0, &tex)) || !tex) {
            dev->lpVtbl->SetTexture(dev, g_bind_stage, NULL);
            return 0;
        }
        if (!ready_tex_fill(tex, data, width, height, nv2a_format)) {
""", """        s_ready_tex[slot].levels = ready_levels(width, height, s_next_levels);
        if (FAILED(dev->lpVtbl->CreateTexture(dev, width, height, s_ready_tex[slot].levels, 0,
                                              nv2a_format, 0, &tex)) || !tex) {
            dev->lpVtbl->SetTexture(dev, g_bind_stage, NULL);
            return 0;
        }
        g_levels_bound[g_bind_stage] = s_ready_tex[slot].levels;
        if (!ready_tex_fill(tex, data, width, height, nv2a_format, s_ready_tex[slot].levels)) {
"""),
    ("""    g_pack_bound[g_bind_stage] = 0;

    if (!g_pg.initialized)""", """    g_pack_bound[g_bind_stage] = 0;
    g_levels_bound[g_bind_stage] = 1;

    if (!g_pg.initialized)"""),
    ("""    if (texture_pack_active()) {
        DWORD mip = g_pack_bound[g_bind_stage] ? ((min == 3 || min == 4) ? 1 : (min >= 5 && min <= 7) ? 2 : 0) : 0;
        dev->lpVtbl->SetTextureStageState(dev, g_bind_stage, 18 /*MIPFILTER*/, mip);
    }
""", """    if (texture_pack_active() || g_levels_bound[g_bind_stage] > 1) {
        int has = g_pack_bound[g_bind_stage] || g_levels_bound[g_bind_stage] > 1;
        DWORD mip = has ? ((min == 3 || min == 4) ? 1 : (min >= 5 && min <= 7) ? 2 : 0) : 0;
        static int aniso = -1;
        if (aniso < 0) {
            const char *e = getenv("RECOMP_ANISO");
            aniso = e && *e ? atoi(e) : 8;
        }
        dev->lpVtbl->SetTextureStageState(dev, g_bind_stage, 18 /*MIPFILTER*/, mip);
        /* A mip-mapped texture filtered both ways: anisotropic, so ground seen at a low angle keeps its detail. */
        if (aniso > 1 && mip && dmin == 2 && dmag == 2 && g_levels_bound[g_bind_stage] > 1) {
            dev->lpVtbl->SetTextureStageState(dev, g_bind_stage, 21 /*MAXANISOTROPY*/, (DWORD)aniso);
            dev->lpVtbl->SetTextureStageState(dev, g_bind_stage, 17 /*MINFILTER*/, 3 /*ANISOTROPIC*/);
        }
    } else {
        dev->lpVtbl->SetTextureStageState(dev, g_bind_stage, 18 /*MIPFILTER*/, 0);
    }
"""),
])
patch("src/kernel/nv2a_pb_exec.c", [
    ("""    if (t->color != NV097_TEXFMT_SZ_I8_A8R8G8B8 || !t->palette
            || !w || !h || w > 4096 || h > 4096) {
        pgraph_d3d11_set_texture_ready(t->offset, mem + t->offset,
                                       linear_row_texels(t), h, t->color);
        return;
    }
""", """    if (t->color != NV097_TEXFMT_SZ_I8_A8R8G8B8 || !t->palette
            || !w || !h || w > 4096 || h > 4096) {
        /* Its mip levels lie behind it in memory, for the formats whose size the format fixes. */
        pgraph_d3d11_set_texture_levels(tex_size_from_format(t->color) ? t->levels : 1);
        pgraph_d3d11_set_texture_ready(t->offset, mem + t->offset,
                                       linear_row_texels(t), h, t->color);
        pgraph_d3d11_set_texture_levels(1);
        return;
    }
"""),
    ("""    idx = (uint8_t *)malloc(n);
    argb = (uint32_t *)malloc((size_t)n * 4);
    if (!idx || !argb) {
        free(idx); free(argb);
        pgraph_d3d11_set_texture_ready(0, NULL, 0, 0, 0);
        return;
    }
    xbox_unswizzle_rect(idx, mem + t->offset, w, h, 1);
    for (i = 0; i < n; i++)
        argb[i] = idx[i] < t->palette_len ? pal[idx[i]] : 0;
""", """    {
        /* Every mip level: the indices of each lie one after the other, each swizzled on its own. */
        uint32_t lv, total = 0;
        levels = t->levels ? t->levels : 1;
        for (lv = 0; lv < levels; lv++) {
            uint32_t lw = (w >> lv) ? (w >> lv) : 1, lh = (h >> lv) ? (h >> lv) : 1;
            if (lv && !(w >> lv) && !(h >> lv)) { levels = lv; break; }
            total += lw * lh;
        }
        all = total;
    }
    idx = (uint8_t *)malloc(n);
    argb = (uint32_t *)malloc((size_t)all * 4);
    if (!idx || !argb) {
        free(idx); free(argb);
        pgraph_d3d11_set_texture_ready(0, NULL, 0, 0, 0);
        return;
    }
    {
        uint32_t lv, at = 0;
        for (lv = 0; lv < levels; lv++) {
            uint32_t lw = (w >> lv) ? (w >> lv) : 1, lh = (h >> lv) ? (h >> lv) : 1, k;
            xbox_unswizzle_rect(idx, mem + t->offset + at, lw, lh, 1);
            for (k = 0; k < lw * lh; k++)
                argb[at + k] = idx[k] < t->palette_len ? pal[idx[k]] : 0;
            at += lw * lh;
        }
    }
"""),
    ("""        } else {
            pgraph_d3d11_replace_texture_ready(key, argb, w, h, NV097_TEXFMT_LU_IMAGE_A8R8G8B8);
""", """        } else {
            pgraph_d3d11_set_texture_levels(levels);
            pgraph_d3d11_replace_texture_ready(key, argb, w, h, NV097_TEXFMT_LU_IMAGE_A8R8G8B8);
            pgraph_d3d11_set_texture_levels(1);
"""),
    ("""    uint32_t scale = 1, new_idx_sig = 0;
""", """    uint32_t scale = 1, new_idx_sig = 0, levels = 1, all = 0;
    extern void pgraph_d3d11_set_texture_levels(uint32_t levels);
"""),
])
