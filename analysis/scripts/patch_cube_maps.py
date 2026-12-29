"""Toolkit patch: cube maps on the D3D11 path.
A cube map was uploaded as a flat texture of its first face while the combiner shader samples that stage as a cube, so
the stage read nothing. ESPN NFL 2K5 lights every close-up player through a cube map in stage 1: bodies came out black.
Now the six faces go into a cube texture. Apply after patch_offscreen_targets.py. Usage: patch_cube_maps.py <toolkit>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1])


def patch(rel, pairs):
    p = root / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, s.count(a), a[:70])
        s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))


patch("src/nv2a/nv2a_pgraph_d3d11.h", [
    ("""int pgraph_d3d11_set_target(uint32_t addr, uint32_t w, uint32_t h);
""", """int pgraph_d3d11_set_target(uint32_t addr, uint32_t w, uint32_t h);
/* Bind a cube map to the current stage: six faces of `edge` texels starting at `data`, each `stride` bytes after the
 * one before, in the NV2A's order (+x -x +y -y +z -z). */
int pgraph_d3d11_set_cube_ready(uint32_t guest_addr, const void *data, uint32_t stride,
                                uint32_t edge, uint32_t nv2a_format);
"""),
])
patch("src/nv2a/nv2a_pgraph_d3d11.c", [
    ("""int pgraph_d3d11_replace_texture_ready(uint32_t guest_addr, const void *data,
""", """/* ---- cube maps ------------------------------------------------------------ */
typedef struct {
    uint32_t addr, format, edge;
    uint64_t sig;
    ULONGLONG checked_ms;
    IDirect3DCubeTexture8 *cube;
} ReadyCube;
static ReadyCube s_ready_cube[32];
static int s_ready_cube_n;

static int ready_cube_fill(IDirect3DCubeTexture8 *cube, const uint8_t *data, uint32_t stride,
                           uint32_t edge, uint32_t nv2a_format)
{
    int compressed, face;
    uint32_t bpp, bytes = ready_tex_bytes(nv2a_format, edge, edge, &compressed, &bpp);
    uint32_t row = edge * bpp, y;

    if (!bytes)
        return 0;
    for (face = 0; face < 6; face++) {
        D3DLOCKED_RECT lr;
        const uint8_t *src = data + (size_t)face * stride;
        memset(&lr, 0, sizeof(lr));
        if (FAILED(cube->lpVtbl->LockRect(cube, (D3DCUBEMAP_FACES)face, 0, &lr, NULL, 0)) || !lr.pBits)
            return 0;
        /* As it lies in guest memory: the D3D8 layer unswizzles on upload (see ready_tex_fill). */
        if (compressed)
            memcpy(lr.pBits, src, bytes);
        else
            for (y = 0; y < edge; y++)
                memcpy((uint8_t *)lr.pBits + (size_t)y * lr.Pitch, src + (size_t)y * row, row);
        cube->lpVtbl->UnlockRect(cube, (D3DCUBEMAP_FACES)face, 0);
    }
    return 1;
}

int pgraph_d3d11_set_cube_ready(uint32_t guest_addr, const void *data, uint32_t stride,
                                uint32_t edge, uint32_t nv2a_format)
{
    IDirect3DDevice8 *dev = g_pg.initialized ? xbox_GetD3DDevice() : NULL;
    ReadyCube *c = NULL;
    int compressed, i;
    uint32_t bpp, bytes;
    ULONGLONG now;

    g_pack_bound[g_bind_stage] = 0;
    if (!dev)
        return 0;
    bytes = ready_tex_bytes(nv2a_format, edge, edge, &compressed, &bpp);
    if (!data || !edge || !stride || !bytes) {
        dev->lpVtbl->SetTexture(dev, g_bind_stage, NULL);
        return 0;
    }
    now = GetTickCount64();
    for (i = 0; i < s_ready_cube_n; i++)
        if (s_ready_cube[i].addr == guest_addr && s_ready_cube[i].format == nv2a_format
                && s_ready_cube[i].edge == edge)
            c = &s_ready_cube[i];
    if (c && now - c->checked_ms >= 250) {
        /* Changed in place (a face is enough to tell)? */
        uint64_t sig = ready_tex_sig(data, bytes);
        c->checked_ms = now;
        if (sig != c->sig && ready_cube_fill(c->cube, (const uint8_t *)data, stride, edge, nv2a_format))
            c->sig = sig;
    }
    if (!c) {
        IDirect3DCubeTexture8 *cube = NULL;
        if (s_ready_cube_n == (int)(sizeof(s_ready_cube) / sizeof(s_ready_cube[0]))
                || FAILED(dev->lpVtbl->CreateCubeTexture(dev, edge, 1, 0, nv2a_format, 0, &cube)) || !cube
                || !ready_cube_fill(cube, (const uint8_t *)data, stride, edge, nv2a_format)) {
            if (cube)
                cube->lpVtbl->Release(cube);
            dev->lpVtbl->SetTexture(dev, g_bind_stage, NULL);
            return 0;
        }
        c = &s_ready_cube[s_ready_cube_n++];
        c->addr = guest_addr; c->format = nv2a_format; c->edge = edge;
        c->sig = ready_tex_sig(data, bytes);
        c->checked_ms = now;
        c->cube = cube;
        fprintf(stderr, "[PGRAPH-D3D11] uploaded cube map 0x%08X, faces %ux%u fmt 0x%02X, %u bytes apart\\n",
                guest_addr, edge, edge, nv2a_format, stride);
    }
    dev->lpVtbl->SetTexture(dev, g_bind_stage, (IDirect3DBaseTexture8 *)c->cube);
    dev->lpVtbl->SetTextureStageState(dev, g_bind_stage, 13 /*ADDRESSU*/, 3 /*CLAMP*/);
    dev->lpVtbl->SetTextureStageState(dev, g_bind_stage, 14 /*ADDRESSV*/, 3 /*CLAMP*/);
    return 1;
}

int pgraph_d3d11_replace_texture_ready(uint32_t guest_addr, const void *data,
"""),
])
patch("src/kernel/nv2a_pb_exec.c", [
    ("""    uint32_t i, n;
    int slot = -1;
""", """    uint32_t i, n;
    int slot = -1;

    if (t->cube && t->valid && w && w == h) {
        /* Six faces: its own kind of texture, sampled by direction. */
        pgraph_d3d11_set_cube_ready(t->offset, mem + t->offset, tex_face_stride(t), w, t->color);
        return;
    }
"""),
])
