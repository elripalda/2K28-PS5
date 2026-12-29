"""Toolkit patch: the NV2A's polygon offset reaches D3D11.
SET_POLY_OFFSET_FILL_ENABLE (0x338), SET_POLYGON_OFFSET_SCALE_FACTOR (0x384) and SET_POLYGON_OFFSET_BIAS (0x388) were
recorded and never applied, so a decal drawn in the plane of what it sits on (field paint over turf, signs on a wall)
had the same depth as the surface and the two flickered through each other. The offset becomes the rasterizer state's
SlopeScaledDepthBias and DepthBias; rasterizer states are kept (16) and not re-created at every change.
Usage: patch_polygon_offset.py <toolkit>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1])


def patch(rel, pairs):
    p = root / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, s.count(a), a[:70])
        s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))


patch("src/d3d/d3d8_states.c", [
    ("""static DWORD hash_raster_states(const DWORD *rs)
{
    return rs[D3DRS_CULLMODE] ^
           (rs[D3DRS_FILLMODE] << 4);
}
""", """/* The polygon offset of the draw being set up (OpenGL's factor and units, as the NV2A has them). */
static float g_poly_slope, g_poly_units;
void d3d8_SetPolygonOffset(float slope, float units)
{
    g_poly_slope = slope;
    g_poly_units = units;
}

static DWORD hash_raster_states(const DWORD *rs)
{
    DWORD a, b;
    memcpy(&a, &g_poly_slope, 4);
    memcpy(&b, &g_poly_units, 4);
    return (rs[D3DRS_CULLMODE] ^
            (rs[D3DRS_FILLMODE] << 4) ^ (a * 2654435761u) ^ (b * 40503u)) | 1u;
}
"""),
    ("""    if (hash == g_last_raster_hash && g_raster_state) return;
    g_last_raster_hash = hash;

    if (g_raster_state) {
        ID3D11RasterizerState_Release(g_raster_state);
        g_raster_state = NULL;
    }

    memset(&rd, 0, sizeof(rd));
""", """    /* The states made so far, by hash: a title that offsets its decals changes state twice per decal. */
    static struct { DWORD hash; ID3D11RasterizerState *state; } kept[16];
    static int kept_next;
    int k;

    if (hash == g_last_raster_hash && g_raster_state) return;
    g_last_raster_hash = hash;
    for (k = 0; k < 16; k++)
        if (kept[k].state && kept[k].hash == hash) {
            g_raster_state = kept[k].state;
            return;
        }
    g_raster_state = NULL;

    memset(&rd, 0, sizeof(rd));
    rd.SlopeScaledDepthBias = g_poly_slope;
    rd.DepthBias = (INT)g_poly_units;
"""),
    ("""    hr = ID3D11Device_CreateRasterizerState(d3d8_GetD3D11Device(), &rd, &g_raster_state);
    if (FAILED(hr))
        fprintf(stderr, "D3D8: CreateRasterizerState failed: 0x%08lX\\n", hr);
""", """    hr = ID3D11Device_CreateRasterizerState(d3d8_GetD3D11Device(), &rd, &g_raster_state);
    if (FAILED(hr)) {
        fprintf(stderr, "D3D8: CreateRasterizerState failed: 0x%08lX\\n", hr);
        return;
    }
    if (kept[kept_next].state)
        ID3D11RasterizerState_Release(kept[kept_next].state);
    kept[kept_next].hash = hash;
    kept[kept_next].state = g_raster_state;
    kept_next = (kept_next + 1) % 16;
"""),
])

patch("src/d3d/d3d8_states.c", [
    ("""    if (g_raster_state) { ID3D11RasterizerState_Release(g_raster_state); g_raster_state = NULL; }
    for (i = 0; i < 4; i++) {""", """    g_raster_state = NULL;              /* the kept states own it */
    for (i = 0; i < 4; i++) {"""),
])
patch("src/nv2a/nv2a_pgraph_d3d11.c", [
    ("""    int depth_mask;        /* SET_DEPTH_MASK: depth writes */
""", """    int depth_mask;        /* SET_DEPTH_MASK: depth writes */
    int poly_offset;       /* SET_POLY_OFFSET_FILL_ENABLE */
    float poly_slope, poly_units;   /* SET_POLYGON_OFFSET_SCALE_FACTOR, _BIAS */
"""),
    ("""    case NV097_SET_DEPTH_FUNC:
        g_pg.depth_func = param;
        return 1;
""", """    case NV097_SET_DEPTH_FUNC:
        g_pg.depth_func = param;
        return 1;

    case 0x0338:                            /* SET_POLY_OFFSET_FILL_ENABLE */
        g_pg.poly_offset = param ? 1 : 0;
        return 1;
    case 0x0384:                            /* SET_POLYGON_OFFSET_SCALE_FACTOR */
        memcpy(&g_pg.poly_slope, &param, 4);
        return 1;
    case 0x0388:                            /* SET_POLYGON_OFFSET_BIAS, in units of the zeta format */
        memcpy(&g_pg.poly_units, &param, 4);
        return 1;
"""),
    ("""        dev->lpVtbl->SetRenderState(dev, D3DRS_ZWRITEENABLE, g_pg.depth_mask);
    }
""", """        dev->lpVtbl->SetRenderState(dev, D3DRS_ZWRITEENABLE, g_pg.depth_mask);
    }
    {
        /* The polygon offset, its bias scaled from the title's zeta format to the 24 bits of ours.
         * RECOMP_NO_POLY_OFFSET=1 leaves it out. */
        extern void d3d8_SetPolygonOffset(float slope, float units);
        static int off = -1;
        if (off < 0)
            off = getenv("RECOMP_NO_POLY_OFFSET") != NULL;
        if (use_depth && g_pg.poly_offset && !off)
            d3d8_SetPolygonOffset(g_pg.poly_slope,
                                  g_pg.poly_units * (g_pg.zmax > 0 && g_pg.zmax < 16777215.0f ? 16777215.0f / g_pg.zmax : 1.0f));
        else
            d3d8_SetPolygonOffset(0.0f, 0.0f);
    }
"""),
])
