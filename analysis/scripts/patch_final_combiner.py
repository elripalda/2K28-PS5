"""Toolkit patch: two inputs of the NV2A's final combiner in the generated pixel shader.
1. C0 and C1 there are the final combiner's own constants (SET_SPECULAR_FOG_FACTOR), not the last stage's factors.
2. The alpha of the FOG register is the fog factor of the pixel (1 = no fog), not the alpha of the fog colour.
ESPN NFL 2K5 ends its player passes with out = lerp(R0, FOG.rgb, C0.a * (1 - FOG.a)): with the last stage's factor
(alpha 1) and the fog colour's alpha (0) that is the fog colour times nothing, black, whatever the uniform's texture.
Apply after patch_dot_texture_modes.py. Usage: patch_final_combiner.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/d3d/d3d8_combiners.c"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")


def one(a, c, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:70])
    s = s.replace(a, c)


one("""    if (input->reg == NV2A_REG_C0) {
        snprintf(base_expr, sizeof(base_expr), "c0[%d]", stage_idx);
    } else if (input->reg == NV2A_REG_C1) {
        snprintf(base_expr, sizeof(base_expr), "c1[%d]", stage_idx);
""", """    if (input->reg == NV2A_REG_C0) {
        if (stage_idx < 0)                 /* the final combiner has constants of its own */
            snprintf(base_expr, sizeof(base_expr), "fc0");
        else
            snprintf(base_expr, sizeof(base_expr), "c0[%d]", stage_idx);
    } else if (input->reg == NV2A_REG_C1) {
        if (stage_idx < 0)
            snprintf(base_expr, sizeof(base_expr), "fc1");
        else
            snprintf(base_expr, sizeof(base_expr), "c1[%d]", stage_idx);
""")
one('''".rgb", state->num_stages - 1);''', '''".rgb", -1);''', 2)
one('''".a", state->num_stages - 1);''', '''".a", -1);''', 2)
one("""        int fc_stage = state->num_stages > 0 ? state->num_stages - 1 : 0;
""", """        int fc_stage = -1;
""")
one("""    EMIT("    float4 tc3     : TEXCOORD3;\\n");
""", """    EMIT("    float4 tc3     : TEXCOORD3;\\n");
    EMIT("    float  fog     : TEXCOORD4;\\n");      /* the fog factor, 1 = none */
""")
one("""    EMIT("    float4 r_fog  = fog_color;\\n");
""", """    EMIT("    float4 r_fog  = float4(fog_color.rgb, saturate(input.fog));\\n");
""")
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
