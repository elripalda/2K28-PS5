"""Toolkit patch: the dot-product texture shader modes of the NV2A (DOTPRODUCT, DOT_ST, DOT_RFLCT_DIFF, DOT_RFLCT_SPEC,
DOT_STR_3D, DOT_STR_CUBE). A stage in one of them does not sample at its own coordinates: its coordinates are a row of a
matrix applied to the normal sampled in stage 0, and the three results address a cube map (along the normal, or along
the eye vector reflected about it; the eye vector rides in the fourth coordinate of the three rows).
They were sampled as plain 2D textures. ESPN NFL 2K5 lights each close-up player with a pass that multiplies the picture
by such a cube lookup, so the pass multiplied by nothing: black bodies.
Also: a palettised cube map is expanded through its palette, as the flat ones are.
Apply after patch_cube_maps.py. Usage: patch_dot_texture_modes.py <toolkit>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1])


def patch(rel, pairs):
    p = root / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, s.count(a), a[:70])
        s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))


patch("src/d3d/d3d8_combiners.h", [
    ("""    NV2A_TEXMODE_NONE    = 3,  /* No texture bound */
""", """    NV2A_TEXMODE_NONE    = 3,  /* No texture bound */
    /* Dot-product modes: the stage's coordinates are a matrix row applied to stage 0's normal. */
    NV2A_TEXMODE_DOT            = 4,  /* the product only, nothing sampled */
    NV2A_TEXMODE_DOT_ST         = 5,  /* 2D, at (dot1, dot2) */
    NV2A_TEXMODE_DOT_RFLCT_DIFF = 6,  /* cube, along the transformed normal */
    NV2A_TEXMODE_DOT_RFLCT_SPEC = 7,  /* cube, along the eye vector reflected about it */
    NV2A_TEXMODE_DOT_STR_3D     = 8,  /* 3D, at the three products */
    NV2A_TEXMODE_DOT_STR_CUBE   = 9,  /* cube, at the three products */
"""),
    ("""    NV2ATextureMode tex_mode[NV2A_MAX_TEXTURES];
""", """    NV2ATextureMode tex_mode[NV2A_MAX_TEXTURES];
    DWORD dot_mapping;          /* SET_DOT_RGBMAPPING: how stage 0's colour becomes a vector */
"""),
])
patch("src/d3d/d3d8_combiners.c", [
    ("""int d3d8_combiners_generate_hlsl(const NV2ACombinerState *state,
                                 char *buf, int bufsize)
{
""", """static int texmode_is_cube(NV2ATextureMode m)
{
    return m == NV2A_TEXMODE_CUBEMAP || m == NV2A_TEXMODE_DOT_RFLCT_DIFF
        || m == NV2A_TEXMODE_DOT_RFLCT_SPEC || m == NV2A_TEXMODE_DOT_STR_CUBE;
}
static int texmode_is_3d(NV2ATextureMode m) { return m == NV2A_TEXMODE_3D || m == NV2A_TEXMODE_DOT_STR_3D; }
static int texmode_samples(NV2ATextureMode m) { return m != NV2A_TEXMODE_NONE && m != NV2A_TEXMODE_DOT; }
static int texmode_is_dot(NV2ATextureMode m) { return m >= NV2A_TEXMODE_DOT && m <= NV2A_TEXMODE_DOT_STR_CUBE; }

static DWORD g_dot_mapping;
void d3d8_combiners_set_dot_mapping(DWORD mapping) { g_dot_mapping = mapping; }

int d3d8_combiners_generate_hlsl(const NV2ACombinerState *state,
                                 char *buf, int bufsize)
{
"""),
    ("""        if (state->tex_mode[i] != NV2A_TEXMODE_NONE) {
            if (state->tex_mode[i] == NV2A_TEXMODE_CUBEMAP) {
                EMIT("TextureCube  tex%d : register(t%d);\\n", i, i);
            } else if (state->tex_mode[i] == NV2A_TEXMODE_3D) {
""", """        if (texmode_samples(state->tex_mode[i])) {
            if (texmode_is_cube(state->tex_mode[i])) {
                EMIT("TextureCube  tex%d : register(t%d);\\n", i, i);
            } else if (texmode_is_3d(state->tex_mode[i])) {
"""),
    ("""    EMIT("    float3 tc0     : TEXCOORD0;\\n");
    EMIT("    float3 tc1     : TEXCOORD1;\\n");
    EMIT("    float3 tc2     : TEXCOORD2;\\n");
    EMIT("    float3 tc3     : TEXCOORD3;\\n");
""", """    EMIT("    float4 tc0     : TEXCOORD0;\\n");
    EMIT("    float4 tc1     : TEXCOORD1;\\n");
    EMIT("    float4 tc2     : TEXCOORD2;\\n");
    EMIT("    float4 tc3     : TEXCOORD3;\\n");
"""),
    ("""        if (state->tex_mode[i] == NV2A_TEXMODE_NONE) {
            EMIT("    float4 r_t%d = float4(0, 0, 0, 0);\\n", i);
        } else if (state->tex_mode[i] == NV2A_TEXMODE_CUBEMAP) {
            /* Cube map: use the full 3-component reflection/TCI vector */
            EMIT("    float4 r_t%d = tex%d.Sample(samp%d, input.tc%d);\\n",
                 i, i, i, i);
        } else if (state->tex_mode[i] == NV2A_TEXMODE_3D) {
            /* 3D texture: use the full 3-component coordinate */
            EMIT("    float4 r_t%d = tex%d.Sample(samp%d, input.tc%d);\\n",
                 i, i, i, i);
        } else {
""", """        if (state->tex_mode[i] == NV2A_TEXMODE_NONE || state->tex_mode[i] == NV2A_TEXMODE_DOT) {
            EMIT("    float4 r_t%d = float4(0, 0, 0, 0);\\n", i);
        } else if (state->tex_mode[i] == NV2A_TEXMODE_DOT_ST) {
            EMIT("    float4 r_t%d = tex%d.Sample(samp%d, dots.xy);\\n", i, i, i);
        } else if (state->tex_mode[i] == NV2A_TEXMODE_DOT_RFLCT_DIFF
                   || state->tex_mode[i] == NV2A_TEXMODE_DOT_STR_3D
                   || state->tex_mode[i] == NV2A_TEXMODE_DOT_STR_CUBE) {
            EMIT("    float4 r_t%d = tex%d.Sample(samp%d, dots);\\n", i, i, i);
        } else if (state->tex_mode[i] == NV2A_TEXMODE_DOT_RFLCT_SPEC) {
            /* The eye vector rides in the fourth coordinate of the three rows. */
            EMIT("    float3 dot_eye = float3(input.tc1.w, input.tc2.w, input.tc3.w);\\n");
            EMIT("    float3 dot_refl = 2.0 * dots * dot(dots, dot_eye) / max(dot(dots, dots), 1e-6) - dot_eye;\\n");
            EMIT("    float4 r_t%d = tex%d.Sample(samp%d, dot_refl);\\n", i, i, i);
        } else if (state->tex_mode[i] == NV2A_TEXMODE_CUBEMAP) {
            /* Cube map: use the full 3-component reflection/TCI vector */
            EMIT("    float4 r_t%d = tex%d.Sample(samp%d, input.tc%d.xyz);\\n",
                 i, i, i, i);
        } else if (state->tex_mode[i] == NV2A_TEXMODE_3D) {
            /* 3D texture: use the full 3-component coordinate */
            EMIT("    float4 r_t%d = tex%d.Sample(samp%d, input.tc%d.xyz);\\n",
                 i, i, i, i);
        } else {
"""),
    ("""        /* Preserve disabled stages and sampled alpha. */
        if (state->tex_mode[i] != NV2A_TEXMODE_NONE) {
""", """        if (i == 0 && (texmode_is_dot(state->tex_mode[1]) || texmode_is_dot(state->tex_mode[2])
                       || texmode_is_dot(state->tex_mode[3]))) {
            /* Stage 0's colour as a vector, by the mapping the title chose, and its three products. */
            switch (state->dot_mapping & 0xF) {
            case 0:  EMIT("    float3 dot_n = r_t0.rgb;\\n"); break;
            case 1:  EMIT("    float3 dot_n = (r_t0.rgb * 255.0 - 128.0) / 127.0;\\n"); break;
            case 2:
            case 3:  EMIT("    float3 dot_n = (r_t0.rgb * 255.0 - step(127.5, r_t0.rgb * 255.0) * 256.0) / 127.0;\\n"); break;
            default: EMIT("    float3 dot_n = r_t0.rgb * 2.0 - 1.0;\\n"); break;
            }
            EMIT("    float3 dots = float3(dot(input.tc1.xyz, dot_n), dot(input.tc2.xyz, dot_n),"
                 " dot(input.tc3.xyz, dot_n));\\n");
        }
        /* Preserve disabled stages and sampled alpha. */
        if (texmode_samples(state->tex_mode[i])) {
"""),
    ("""        s->tex_mode[i] = m == 0 ? NV2A_TEXMODE_NONE
                       : m == 2 ? NV2A_TEXMODE_3D
                       : m == 3 ? NV2A_TEXMODE_CUBEMAP
                       : NV2A_TEXMODE_2D;
""", """        s->tex_mode[i] = m == 0 ? NV2A_TEXMODE_NONE
                       : m == 2 ? NV2A_TEXMODE_3D
                       : m == 3 ? NV2A_TEXMODE_CUBEMAP
                       : (m == 0x11 || m == 0x0A) ? NV2A_TEXMODE_DOT
                       : m == 0x09 ? NV2A_TEXMODE_DOT_ST
                       : m == 0x0B ? NV2A_TEXMODE_DOT_RFLCT_DIFF
                       : (m == 0x0C || m == 0x12) ? NV2A_TEXMODE_DOT_RFLCT_SPEC
                       : m == 0x0D ? NV2A_TEXMODE_DOT_STR_3D
                       : m == 0x0E ? NV2A_TEXMODE_DOT_STR_CUBE
                       : NV2A_TEXMODE_2D;
    }
    s->dot_mapping = g_dot_mapping;
    {
"""),
])
patch("src/kernel/nv2a_vsh_cpu.c", [
    ("""           "    float3 tex0     : TEXCOORD0;\\n"
           "    float3 tex1     : TEXCOORD1;\\n"
           "    float3 tex2     : TEXCOORD2;\\n"
           "    float3 tex3     : TEXCOORD3;\\n"
""", """           "    float4 tex0     : TEXCOORD0;\\n"
           "    float4 tex1     : TEXCOORD1;\\n"
           "    float4 tex2     : TEXCOORD2;\\n"
           "    float4 tex3     : TEXCOORD3;\\n"
"""),
    ("""           "    o.tex0 = float3(O[9].xy * TexScale.xy, 0);\\n"
           "    o.tex1 = O[10].xyz; o.tex2 = O[11].xyz; o.tex3 = O[12].xyz;\\n"
""", """           "    o.tex0 = float4(O[9].xy * TexScale.xy, 0, O[9].w);\\n"
           "    o.tex1 = O[10]; o.tex2 = O[11]; o.tex3 = O[12];\\n"
"""),
])
patch("src/d3d/d3d8_extvs.c", [
    ("""    "    float3 tex0     : TEXCOORD0;\\n"
    "    float3 tex1     : TEXCOORD1;\\n"
    "    float3 tex2     : TEXCOORD2;\\n"
    "    float3 tex3     : TEXCOORD3;\\n"
""", """    "    float4 tex0     : TEXCOORD0;\\n"
    "    float4 tex1     : TEXCOORD1;\\n"
    "    float4 tex2     : TEXCOORD2;\\n"
    "    float4 tex3     : TEXCOORD3;\\n"
"""),
])
patch("src/kernel/nv2a_combiner.h", [
    ("""    uint32_t stage_program;                 /* SET_SHADER_STAGE_PROGRAM */
""", """    uint32_t stage_program;                 /* SET_SHADER_STAGE_PROGRAM */
    uint32_t dot_mapping;                   /* SET_DOT_RGBMAPPING */
"""),
])
patch("src/nv2a/nv2a_pgraph_d3d11.c", [
    ("""    d3d8_combiners_set_nv2a((const DWORD *)rc->color_icw,
""", """    {
        extern void d3d8_combiners_set_dot_mapping(DWORD mapping);
        d3d8_combiners_set_dot_mapping(rc->dot_mapping);
    }
    d3d8_combiners_set_nv2a((const DWORD *)rc->color_icw,
"""),
])
patch("src/kernel/nv2a_pb_exec.c", [
    ("""    case 0x1E70: s_gpu.rc.stage_program = param; break;
""", """    case 0x1E70: s_gpu.rc.stage_program = param; break;
    case 0x1E74: s_gpu.rc.dot_mapping = param; break;
"""),
    ("""    if (t->cube && t->valid && w && w == h) {
        /* Six faces: its own kind of texture, sampled by direction. */
        pgraph_d3d11_set_cube_ready(t->offset, mem + t->offset, tex_face_stride(t), w, t->color);
        return;
    }
""", """    if (t->cube && t->valid && w && w == h) {
        /* Six faces: its own kind of texture, sampled by direction. */
        uint32_t stride = tex_face_stride(t);
        if (t->color == NV097_TEXFMT_SZ_I8_A8R8G8B8 && t->palette && w <= 1024) {
            /* Palettised: expanded here, as the flat ones are below, and kept while nothing changes. */
            enum { CUBES = 16 };
            static struct { uint32_t key, sig, *argb; ULONGLONG checked_ms; } cubes[CUBES];
            static int cube_n;
            uint32_t ckey = t->offset ^ (t->palette * 2654435761u), texels = w * w, f, csig = 0;
            const uint32_t *cpal = (const uint32_t *)(mem + t->palette);
            ULONGLONG cnow = GetTickCount64();
            int c = -1, k;
            for (k = 0; k < cube_n; k++)
                if (cubes[k].key == ckey)
                    c = k;
            if (c >= 0 && cnow - cubes[c].checked_ms < 250) {
                csig = cubes[c].sig;
            } else {
                csig = pal_tex_sig(mem + t->offset, texels, cpal, t->palette_len);
                if (c < 0 && cube_n < CUBES) {
                    c = cube_n++;
                    cubes[c].key = ckey;
                    cubes[c].sig = csig + 1;
                    cubes[c].argb = (uint32_t *)malloc((size_t)texels * 6 * 4);
                }
                if (c >= 0)
                    cubes[c].checked_ms = cnow;
            }
            if (c < 0 || !cubes[c].argb) {
                pgraph_d3d11_set_texture_ready(0, NULL, 0, 0, 0);
                return;
            }
            if (csig != cubes[c].sig) {
                uint8_t *cidx = (uint8_t *)malloc(texels);
                if (cidx) {
                    for (f = 0; f < 6; f++) {
                        xbox_unswizzle_rect(cidx, mem + t->offset + (size_t)f * stride, w, w, 1);
                        for (i = 0; i < texels; i++)
                            cubes[c].argb[f * texels + i] = cidx[i] < t->palette_len ? cpal[cidx[i]] : 0;
                    }
                    free(cidx);
                    cubes[c].sig = csig;
                }
            }
            pgraph_d3d11_set_cube_ready(ckey, cubes[c].argb, texels * 4, w, NV097_TEXFMT_LU_IMAGE_A8R8G8B8);
            return;
        }
        pgraph_d3d11_set_cube_ready(t->offset, mem + t->offset, stride, w, t->color);
        return;
    }
"""),
])
