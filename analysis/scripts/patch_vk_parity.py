"""Toolkit patch: the Vulkan device (the PS5's) does what the Direct3D 11 one learned from ESPN NFL 2K5.
  - texture coordinates are float4 between the shaders, as the shared generators write them since the dot-product modes;
  - the combiner shader cache leaves the constants out of its key (they are in the constant buffer), so a title that
    gives each player a colour does not compile a shader per colour;
  - cube textures (CreateCubeTexture was a null entry): six faces in one image, uploaded before the draw that uses them;
    a stage whose shader samples a cube gets a cube view even when nothing is bound, and the other way round;
  - a texture's surface can be the target of d3d8_CopySurfaceGpu from the back buffer (the stadium video board);
  - anisotropic filtering when the device has it.
Apply after patch_cube_maps, patch_dot_texture_modes, patch_screen_as_texture and patch_mip_levels.
Usage: patch_vk_parity.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/d3d/d3d8_vk.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")
def one(a, c, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:80]); s = s.replace(a, c)

# 1. the interface between the shaders
for i in range(4):
    one('"    float3 tex%d     : TEXCOORD%d;\\n" \\' % (i, i), '"    float4 tex%d     : TEXCOORD%d;\\n" \\' % (i, i))
one('"    float3 tc0 : TEXCOORD0; float3 tc1 : TEXCOORD1; float3 tc2 : TEXCOORD2; float3 tc3 : TEXCOORD3;\\n" \\',
    '"    float4 tc0 : TEXCOORD0; float4 tc1 : TEXCOORD1; float4 tc2 : TEXCOORD2; float4 tc3 : TEXCOORD3;\\n" \\')
one('"    o.tex0 = float3(i.uv, 0);\\n"', '"    o.tex0 = float4(i.uv, 0, 1);\\n"')
one('"    o.tex1 = float3(0, 0, 0); o.tex2 = float3(0, 0, 0); o.tex3 = float3(0, 0, 0);\\n"',
    '"    o.tex1 = float4(0, 0, 0, 1); o.tex2 = float4(0, 0, 0, 1); o.tex3 = float4(0, 0, 0, 1);\\n"')

# 2. the shader cache's key
one("""static uint32_t combiner_shader(void)
{
    const NV2ACombinerState *st = d3d8_combiners_nv2a_state();
    uint32_t h = 2166136261u, i, slot;
    const uint8_t *b = (const uint8_t *)st;

    if (!st)
        return 0;
""", """static uint32_t combiner_shader(void)
{
    const NV2ACombinerState *full = d3d8_combiners_nv2a_state(), *st;
    static NV2ACombinerState key, last;
    static uint32_t last_id;
    uint32_t h = 2166136261u, i, slot;
    const uint8_t *b;

    if (!full)
        return 0;
    /* What shapes the shader's text, and not the colours in it: those are data, in the constant buffer. */
    key = *full;
    memset(key.c0, 0, sizeof key.c0);
    memset(key.c1, 0, sizeof key.c1);
    key.final_c0 = key.final_c1 = 0;
    st = &key;
    if (last_id && !memcmp(&last, st, sizeof last))
        return last_id;
    last_id = 0;
    b = (const uint8_t *)st;
""")
one("""            e->shader = shader_make(hlsl, 0, "ps_combiner");
            return e->shader;
        }
        if (!memcmp(&e->st, st, sizeof *st))
            return e->shader;
""", """            e->shader = shader_make(hlsl, 0, "ps_combiner");
            last = *st;
            last_id = e->shader;
            return e->shader;
        }
        if (!memcmp(&e->st, st, sizeof *st)) {
            last = *st;
            last_id = e->shader;
            return e->shader;
        }
""")

# 3. cube textures
one("""    uint64_t   used_frame;      /* last frame a draw sampled img */
} VkTex;
""", """    uint64_t   used_frame;      /* last frame a draw sampled img */
    int        cube, dirty;     /* six faces one after the other in sys; written since the upload */
    int        gpu_only;        /* filled by d3d8_CopySurfaceGpu, never from sys */
} VkTex;
""")
one("""    LONG  ref;
    BYTE *pixels;
} VkBackSurface;
""", """    LONG  ref;
    BYTE *pixels;
    VkTex *tex;                 /* a texture's top level; NULL = the back buffer */
} VkBackSurface;
""")
one("""    VkImageView    dummy_view;
""", """    VkImageView    dummy_view;
    VkImage        dummy_cube;
    VkDeviceMemory dummy_cube_mem;
    VkImageView    dummy_cube_view;
    float          max_aniso;       /* 0 = the device has none */
""")
one("""    VkMemoryAllocateInfo ai = { VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO };

    ii.imageType = VK_IMAGE_TYPE_2D;
""", """    VkMemoryAllocateInfo ai = { VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO };
    uint32_t layers = s_image_layers;       /* 6 = a cube */

    s_image_layers = 1;
    if (layers == 6)
        ii.flags = VK_IMAGE_CREATE_CUBE_COMPATIBLE_BIT;
    ii.imageType = VK_IMAGE_TYPE_2D;
""")
one("""static int image_make_levels(uint32_t w, uint32_t h, uint32_t levels, VkFormat fmt, VkImageUsageFlags usage,
""", """static uint32_t s_image_layers = 1;         /* layers of the next image_make_levels */
static int image_make_levels(uint32_t w, uint32_t h, uint32_t levels, VkFormat fmt, VkImageUsageFlags usage,
""")
one("    ii.mipLevels = levels; ii.arrayLayers = 1;\n", "    ii.mipLevels = levels; ii.arrayLayers = layers;\n")
one("""    vi.viewType = VK_IMAGE_VIEW_TYPE_2D;
    vi.format = fmt;
    vi.subresourceRange.aspectMask = aspect;
    vi.subresourceRange.levelCount = levels;
    vi.subresourceRange.layerCount = 1;
""", """    vi.viewType = layers == 6 ? VK_IMAGE_VIEW_TYPE_CUBE : VK_IMAGE_VIEW_TYPE_2D;
    vi.format = fmt;
    vi.subresourceRange.aspectMask = aspect;
    vi.subresourceRange.levelCount = levels;
    vi.subresourceRange.layerCount = layers;
""")
one("""    b.subresourceRange.levelCount = count;
    b.subresourceRange.layerCount = 1;
""", """    b.subresourceRange.levelCount = count;
    b.subresourceRange.layerCount = VK_REMAINING_ARRAY_LAYERS;
""")
one("""/* ── The back buffer, for captures""", """/* ---- cube textures: a VkTex whose sys holds the six faces ------------------- */
static HRESULT __stdcall cube_GetLevelDesc(IDirect3DCubeTexture8 *s, UINT lvl, D3DSURFACE_DESC *d)
{ return tex_GetLevelDesc((IDirect3DTexture8 *)s, lvl, d); }
static HRESULT __stdcall cube_GetCubeMapSurface(IDirect3DCubeTexture8 *s, D3DCUBEMAP_FACES f, UINT lvl, IDirect3DSurface8 **pp)
{ (void)s; (void)f; (void)lvl; if (pp) *pp = NULL; return D3DERR_INVALIDCALL; }
static HRESULT __stdcall cube_LockRect(IDirect3DCubeTexture8 *s, D3DCUBEMAP_FACES f, UINT lvl, D3DLOCKED_RECT *lr,
                                       const RECT *r, DWORD flags)
{
    VkTex *t = (VkTex *)s;
    (void)r; (void)flags;
    if (!lr || lvl || (unsigned)f > 5) return D3DERR_INVALIDCALL;
    lr->Pitch = (INT)t->pitch;
    lr->pBits = t->sys + (size_t)(unsigned)f * (t->sys_bytes / 6);
    return D3D_OK;
}
static HRESULT __stdcall cube_UnlockRect(IDirect3DCubeTexture8 *s, D3DCUBEMAP_FACES f, UINT lvl)
{ (void)f; (void)lvl; ((VkTex *)s)->dirty = 1; return D3D_OK; }

static const IDirect3DCubeTexture8Vtbl g_cube_vtbl = {
    (HRESULT (__stdcall *)(IDirect3DCubeTexture8 *, const IID *, void **))tex_QueryInterface,
    (ULONG (__stdcall *)(IDirect3DCubeTexture8 *))tex_AddRef,
    (ULONG (__stdcall *)(IDirect3DCubeTexture8 *))tex_Release,
    (HRESULT (__stdcall *)(IDirect3DCubeTexture8 *, IDirect3DDevice8 **))tex_GetDevice,
    (DWORD (__stdcall *)(IDirect3DCubeTexture8 *, DWORD))tex_SetPriority,
    (DWORD (__stdcall *)(IDirect3DCubeTexture8 *))tex_GetPriority,
    (void (__stdcall *)(IDirect3DCubeTexture8 *))tex_PreLoad,
    (DWORD (__stdcall *)(IDirect3DCubeTexture8 *))tex_GetType,
    (DWORD (__stdcall *)(IDirect3DCubeTexture8 *))tex_GetLevelCount,
    cube_GetLevelDesc, cube_GetCubeMapSurface, cube_LockRect, cube_UnlockRect,
};

/* All six faces to the GPU, before the draw that samples them. The frame's uploads run before its draws, so an image a
 * draw of this frame already sampled is replaced rather than rewritten, as tex_UnlockRect does. */
static void cube_upload(VkTex *t)
{
    VkDeviceSize face, at[6];
    int f, fresh = !t->img || t->used_frame == vk.frame;

    t->dirty = 0;
    frame_begin();
    if (fresh)
        t->vkfmt = tex_pick_format(t);
    face = level_bytes(t, 0);
    if (face * 6 > vk.stage.size)
        return;
    for (f = 0; f < 6; f++) {
        VkTex v = *t;
        v.sys = t->sys + (size_t)f * (t->sys_bytes / 6);
        at[f] = ring_take(&vk.stage, face, 16);
        if (!fill_level(&v, 0, vk.stage.map + at[f]))
            return;
    }
    if (fresh) {
        retire(t->img, t->mem, t->view);
        t->img = VK_NULL_HANDLE;
        s_image_layers = 6;
        if (!image_make_levels(t->width, t->height, 1, t->vkfmt,
                               VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT,
                               VK_IMAGE_ASPECT_COLOR_BIT, &t->img, &t->mem, &t->view)) {
            t->img = VK_NULL_HANDLE;
            return;
        }
        t->used_frame = 0;
        vk.bound_set = VK_NULL_HANDLE;
    }
    image_layout_levels(vk.cmd_up, t->img, VK_IMAGE_ASPECT_COLOR_BIT,
                        fresh ? VK_IMAGE_LAYOUT_UNDEFINED : VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
                        VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 0, 1);
    for (f = 0; f < 6; f++) {
        VkBufferImageCopy region;
        memset(&region, 0, sizeof region);
        region.bufferOffset = at[f];
        region.imageSubresource.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
        region.imageSubresource.baseArrayLayer = (uint32_t)f;
        region.imageSubresource.layerCount = 1;
        region.imageExtent.width = t->width;
        region.imageExtent.height = t->height;
        region.imageExtent.depth = 1;
        vkCmdCopyBufferToImage(vk.cmd_up, vk.stage.buf, t->img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &region);
    }
    image_layout_levels(vk.cmd_up, t->img, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                        VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, 0, 1);
}

/* The view for a stage whose shader samples a cube and has none bound: six black faces. */
static VkImageView cube_dummy(void)
{
    if (!vk.dummy_cube_view) {
        VkClearColorValue black;
        VkImageSubresourceRange all = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 6 };
        memset(&black, 0, sizeof black);
        frame_begin();
        s_image_layers = 6;
        if (!image_make_levels(1, 1, 1, VK_FORMAT_R8G8B8A8_UNORM,
                               VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT,
                               VK_IMAGE_ASPECT_COLOR_BIT, &vk.dummy_cube, &vk.dummy_cube_mem, &vk.dummy_cube_view)) {
            vk.dummy_cube_view = VK_NULL_HANDLE;
            return vk.dummy_view;
        }
        image_layout_levels(vk.cmd_up, vk.dummy_cube, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_UNDEFINED,
                            VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 0, 1);
        vkCmdClearColorImage(vk.cmd_up, vk.dummy_cube, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &black, 1, &all);
        image_layout_levels(vk.cmd_up, vk.dummy_cube, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                            VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, 0, 1);
    }
    return vk.dummy_cube_view;
}

/* Whether the pixel shader in force samples stage i as a cube. */
static int stage_is_cube(int i)
{
    const NV2ACombinerState *st = d3d8_combiners_nv2a_state();
    if (!st)
        return 0;
    switch (st->tex_mode[i]) {
    case NV2A_TEXMODE_CUBEMAP: case NV2A_TEXMODE_DOT_RFLCT_DIFF:
    case NV2A_TEXMODE_DOT_RFLCT_SPEC: case NV2A_TEXMODE_DOT_STR_CUBE: return 1;
    default: return 0;
    }
}

/* ── The back buffer, for captures""")
one("""        VkTex *t = vk.tex[i];
        if (t && t->img) {
            views[i] = t->view;
            t->used_frame = vk.frame;
        } else {
            views[i] = vk.dummy_view;
        }
""", """        VkTex *t = vk.tex[i];
        int want_cube = stage_is_cube(i);
        if (t && t->img && !!t->cube == want_cube) {
            views[i] = t->view;
            t->used_frame = vk.frame;
        } else {
            views[i] = want_cube ? cube_dummy() : vk.dummy_view;
        }
""")
one("""    uint32_t ps = combiner_shader();
    int i, same = vk.bound_set != VK_NULL_HANDLE;
""", """    uint32_t ps = combiner_shader();
    int i, same;

    for (i = 0; i < STAGES; i++)
        if (vk.tex[i] && vk.tex[i]->cube && vk.tex[i]->dirty)
            cube_upload(vk.tex[i]);
    same = vk.bound_set != VK_NULL_HANDLE;
""")
one("""static HRESULT __stdcall dev_CreateVertexBuffer(IDirect3DDevice8 *s, UINT len, DWORD usage,
""", """static HRESULT __stdcall dev_CreateCubeTexture(IDirect3DDevice8 *s, UINT edge, UINT levels, DWORD usage,
        D3DFORMAT fmt, D3DPOOL pool, IDirect3DCubeTexture8 **pp)
{
    IDirect3DTexture8 *flat = NULL;
    VkTex *t;
    BYTE *six;

    if (!pp || FAILED(dev_CreateTexture(s, edge, edge, 1, usage, fmt, pool, &flat)))
        return D3DERR_INVALIDCALL;
    (void)levels;
    t = (VkTex *)flat;
    six = calloc(6, t->sys_bytes);
    if (!six) {
        tex_Release(flat);
        return D3DERR_INVALIDCALL;
    }
    free(t->sys);
    t->sys = t->lvl[0] = six;
    t->sys_bytes *= 6;
    t->cube = 1;
    t->iface.lpVtbl = (const IDirect3DTexture8Vtbl *)&g_cube_vtbl;      /* the same slots up to GetLevelCount */
    *pp = (IDirect3DCubeTexture8 *)t;
    return D3D_OK;
}

static HRESULT __stdcall dev_CreateVertexBuffer(IDirect3DDevice8 *s, UINT len, DWORD usage,
""")
one("""    dev_BeginPush, dev_EndPush,
    dev_Swap,
};
""", """    dev_BeginPush, dev_EndPush,
    dev_Swap,
    NULL, dev_CreateCubeTexture, NULL,
};
""")

# 4. the screen into a texture
one("""static HRESULT __stdcall tex_GetSurfaceLevel(IDirect3DTexture8 *s, UINT lvl, IDirect3DSurface8 **pp)
{ (void)s; (void)lvl; if (pp) *pp = NULL; return D3DERR_INVALIDCALL; }
""", """static const IDirect3DSurface8Vtbl g_sf_vtbl;
/* Only as the target of d3d8_CopySurfaceGpu. The texture outlives the surface. */
static HRESULT __stdcall tex_GetSurfaceLevel(IDirect3DTexture8 *s, UINT lvl, IDirect3DSurface8 **pp)
{
    VkBackSurface *b;
    if (!pp || lvl) return D3DERR_INVALIDCALL;
    *pp = NULL;
    b = calloc(1, sizeof *b);
    if (!b) return D3DERR_INVALIDCALL;
    b->iface.lpVtbl = &g_sf_vtbl;
    b->ref = 1;
    b->tex = (VkTex *)s;
    *pp = &b->iface;
    return D3D_OK;
}
""")
one("""{
    (void)s;
    if (!d) return D3DERR_INVALIDCALL;
    memset(d, 0, sizeof *d);
    d->Format = D3DFMT_A8R8G8B8; d->Width = vk.tw; d->Height = vk.th;
    return D3D_OK;
}
""", """{
    VkTex *t = ((VkBackSurface *)s)->tex;
    if (!d) return D3DERR_INVALIDCALL;
    memset(d, 0, sizeof *d);
    d->Format = t ? t->format : D3DFMT_A8R8G8B8; d->Width = t ? t->width : vk.tw; d->Height = t ? t->height : vk.th;
    return D3D_OK;
}
""")
one("    if (!lr || !vk.ready || bytes > vk.readback.size)\n",
    "    if (!lr || !vk.ready || b->tex || bytes > vk.readback.size)\n")
one("""static const IDirect3DSurface8Vtbl g_sf_vtbl = {
    sf_QueryInterface, sf_AddRef, sf_Release,
    sf_GetDevice, sf_GetDesc, sf_LockRect, sf_UnlockRect,
};
""", """static const IDirect3DSurface8Vtbl g_sf_vtbl = {
    sf_QueryInterface, sf_AddRef, sf_Release,
    sf_GetDevice, sf_GetDesc, sf_LockRect, sf_UnlockRect,
};

/* The back buffer as it stands, into a texture of its size (the frame counter and the present come after). */
HRESULT d3d8_CopySurfaceGpu(IDirect3DSurface8 *dst, IDirect3DSurface8 *src)
{
    VkTex *t = dst ? ((VkBackSurface *)dst)->tex : NULL;
    VkImageCopy c;
    int fresh;

    if (!vk.ready || !t || !src || ((VkBackSurface *)src)->tex || t->width != vk.tw || t->height != vk.th)
        return D3DERR_INVALIDCALL;
    frame_begin();
    pass_end();
    fresh = !t->img;
    if (fresh) {
        t->vkfmt = VK_FORMAT_R8G8B8A8_UNORM;        /* the target's own format */
        if (!image_make(t->width, t->height, t->vkfmt, VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT,
                        VK_IMAGE_ASPECT_COLOR_BIT, &t->img, &t->mem, &t->view)) {
            t->img = VK_NULL_HANDLE;
            return D3DERR_INVALIDCALL;
        }
        t->gpu_only = 1;
        vk.bound_set = VK_NULL_HANDLE;
    }
    image_layout(vk.cmd, vk.color, VK_IMAGE_ASPECT_COLOR_BIT,
                 VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
    image_layout(vk.cmd, t->img, VK_IMAGE_ASPECT_COLOR_BIT,
                 fresh ? VK_IMAGE_LAYOUT_UNDEFINED : VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
                 VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
    memset(&c, 0, sizeof c);
    c.srcSubresource.aspectMask = c.dstSubresource.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
    c.srcSubresource.layerCount = c.dstSubresource.layerCount = 1;
    c.extent.width = vk.tw; c.extent.height = vk.th; c.extent.depth = 1;
    vkCmdCopyImage(vk.cmd, vk.color, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                   t->img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &c);
    image_layout(vk.cmd, t->img, VK_IMAGE_ASPECT_COLOR_BIT,
                 VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
    image_layout(vk.cmd, vk.color, VK_IMAGE_ASPECT_COLOR_BIT,
                 VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL);
    return D3D_OK;
}

/* ESPN NFL 2K5 leaves the polygon offset off, so this device does not apply it yet; said once if a title asks. */
void d3d8_SetPolygonOffset(float slope, float units)
{
    static int told;
    if ((slope != 0.0f || units != 0.0f) && !told++)
        LOG("polygon offset (%g, %g) is not applied by the Vulkan device", slope, units);
}
""")
# 5. anisotropic filtering
one("static VkSampler sampler_get(DWORD au, DWORD av, DWORD mag, DWORD min, DWORD mip)\n",
    "static VkSampler sampler_get(DWORD au, DWORD av, DWORD mag, DWORD min, DWORD mip, DWORD aniso)\n")
one("    VkSampler             samplers[4][4][2][2][3];\n", "    VkSampler             samplers[4][4][2][2][4];     /* last: no mips, nearest, linear, linear + anisotropic */\n")
one("    uint32_t m = (mip == 1 || mip == 2) ? mip : 0;\n",
    "    uint32_t m = (mip == 1 || mip == 2) ? (min == 3 && aniso > 1 && vk.max_aniso > 1.0f ? 3 : mip) : 0;\n")
one("        ci.mipmapMode = m == 2 ? ", "        if (m == 3) {\n            ci.anisotropyEnable = VK_TRUE;\n"
    "            ci.maxAnisotropy = (float)aniso < vk.max_aniso ? (float)aniso : vk.max_aniso;\n        }\n        ci.mipmapMode = m >= 2 ? ")
one("vk.tss[i][16], vk.tss[i][17], vk.tss[i][18]);", "vk.tss[i][16], vk.tss[i][17], vk.tss[i][18], vk.tss[i][21]);")
one("""        dci.pEnabledFeatures = &want;
""", """        vk.max_aniso = 0;
        if (have.samplerAnisotropy) {
            VkPhysicalDeviceProperties lim;
            vkGetPhysicalDeviceProperties(vk.phys, &lim);
            want.samplerAnisotropy = VK_TRUE;
            vk.max_aniso = lim.limits.maxSamplerAnisotropy;
        }
        dci.pEnabledFeatures = &want;
""")
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
