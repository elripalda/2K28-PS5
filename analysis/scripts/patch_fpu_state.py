"""Toolkit patch: FNINIT, FNSAVE/FRSTOR, FXSAVE/FXRSTOR and FNSTENV/FLDENV were lifted to comments. The mod's hooks wrap
their work in FXSAVE + FNINIT ... FXRSTOR, so their own arithmetic ran in whatever x87 state the game had, and what they
did to the x87 stack and the XMM registers stayed. Usage: patch_fpu_state.py <toolkit>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1])


def patch(rel, pairs):
    p = root / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, s.count(a), a[:60])
        s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))


patch("templates/runtime/recomp_types.h", [
    ("""extern RECOMP_TLS RecompXmm g_xmm4, g_xmm5, g_xmm6, g_xmm7;
""", """extern RECOMP_TLS RecompXmm g_xmm4, g_xmm5, g_xmm6, g_xmm7;

/* ---- x87 and SSE state in memory, as FNSTENV / FNSAVE / FXSAVE lay it out ---- */
static inline void recomp_f64_to_f80(double v, uint8_t *o)
{
    uint64_t b, m;
    uint32_t e, s;
    memcpy(&b, &v, 8);
    s = (uint32_t)(b >> 63);
    e = (uint32_t)(b >> 52) & 0x7FFu;
    m = b & 0xFFFFFFFFFFFFFull;
    if (e == 0x7FFu) { e = 0x7FFFu; m = 0x8000000000000000ull | (m << 11); }
    else if (e) { e += 16383u - 1023u; m = 0x8000000000000000ull | (m << 11); }
    else if (m) { e = 16383u - 1022u; m <<= 11; while (!(m >> 63)) { m <<= 1; e--; } }
    memcpy(o, &m, 8);
    o[8] = (uint8_t)e;
    o[9] = (uint8_t)((e >> 8) | (s << 7));
}
static inline double recomp_f80_to_f64(const uint8_t *i)
{
    uint64_t m;
    uint32_t e = i[8] | ((uint32_t)(i[9] & 0x7Fu) << 8);
    double v;
    memcpy(&m, i, 8);
    if (e == 0x7FFFu) v = (m << 1) ? (double)NAN : (double)INFINITY;
    else v = ldexp((double)m, (int)e - 16383 - 63);
    return (i[9] & 0x80u) ? -v : v;
}
static inline void recomp_fninit(void)
{
    g_fp_top = 0; g_fp_control_word = 0x037Fu; g_fp_cc = 0; g_fp_cmp = 0;
}
static inline void recomp_fnstenv(uint32_t va)          /* 28 bytes */
{
    uint32_t w[7] = { 0xFFFF0000u | g_fp_control_word,
                      0xFFFF0000u | (uint16_t)(((g_fp_top & 7u) << 11) | g_fp_cc),
                      0xFFFF0000u, 0, 0, 0, 0xFFFF0000u };
    memcpy((void *)XBOX_PTR(va), w, 28);
    g_fp_control_word |= 0x3Fu;
}
static inline void recomp_fldenv(uint32_t va)
{
    const uint8_t *p = (const uint8_t *)XBOX_PTR(va);
    uint16_t cw, sw;
    memcpy(&cw, p, 2); memcpy(&sw, p + 4, 2);
    g_fp_control_word = cw; g_fp_top = (sw >> 11) & 7; g_fp_cc = sw & 0x4700u;
}
static inline void recomp_fnsave(uint32_t va)           /* 108 bytes, then FNINIT */
{
    uint8_t *p = (uint8_t *)XBOX_PTR(va);
    uint32_t w[7] = { 0xFFFF0000u | g_fp_control_word,
                      0xFFFF0000u | (uint16_t)(((g_fp_top & 7u) << 11) | g_fp_cc),
                      0xFFFF0000u, 0, 0, 0, 0xFFFF0000u };
    int i;
    memcpy(p, w, 28);
    for (i = 0; i < 8; i++) recomp_f64_to_f80(g_fp_stack[(g_fp_top + i) & 7], p + 28 + 10 * i);
    recomp_fninit();
}
static inline void recomp_frstor(uint32_t va)
{
    const uint8_t *p = (const uint8_t *)XBOX_PTR(va);
    int i;
    recomp_fldenv(va);
    for (i = 0; i < 8; i++) g_fp_stack[(g_fp_top + i) & 7] = recomp_f80_to_f64(p + 28 + 10 * i);
}
static inline void recomp_fxsave(uint32_t va)           /* 512 bytes; the state itself stays as it is */
{
    uint8_t *p = (uint8_t *)XBOX_PTR(va);
    const RecompXmm *x[8] = { &g_xmm0, &g_xmm1, &g_xmm2, &g_xmm3, &g_xmm4, &g_xmm5, &g_xmm6, &g_xmm7 };
    uint16_t cw = g_fp_control_word, sw = (uint16_t)(((g_fp_top & 7u) << 11) | g_fp_cc);
    uint32_t mxcsr = 0x1F80u, mask = 0xFFBFu;
    int i;
    memset(p, 0, 160);
    memcpy(p, &cw, 2); memcpy(p + 2, &sw, 2); p[4] = 0xFF;
    memcpy(p + 24, &mxcsr, 4); memcpy(p + 28, &mask, 4);
    for (i = 0; i < 8; i++) {
        recomp_f64_to_f80(g_fp_stack[(g_fp_top + i) & 7], p + 32 + 16 * i);
        memcpy(p + 160 + 16 * i, x[i], 16);
    }
}
static inline void recomp_fxrstor(uint32_t va)
{
    const uint8_t *p = (const uint8_t *)XBOX_PTR(va);
    RecompXmm *x[8] = { &g_xmm0, &g_xmm1, &g_xmm2, &g_xmm3, &g_xmm4, &g_xmm5, &g_xmm6, &g_xmm7 };
    uint16_t cw, sw;
    int i;
    memcpy(&cw, p, 2); memcpy(&sw, p + 2, 2);
    g_fp_control_word = cw; g_fp_top = (sw >> 11) & 7; g_fp_cc = sw & 0x4700u;
    for (i = 0; i < 8; i++) {
        g_fp_stack[(g_fp_top + i) & 7] = recomp_f80_to_f64(p + 32 + 16 * i);
        memcpy(x[i], p + 160 + 16 * i, 16);
    }
}
"""),
])
patch("tools/recomp/lifter.py", [
    ("""        if m.startswith("fcmov") and ops:
""", """        if m in ("fninit", "finit"):
            return ["recomp_fninit(); /* fninit */"]
        state = {"fnsave": "fnsave", "fsave": "fnsave", "frstor": "frstor", "fxsave": "fxsave",
                 "fxrstor": "fxrstor", "fnstenv": "fnstenv", "fstenv": "fnstenv", "fldenv": "fldenv"}
        if m in state and ops and ops[0].type == "mem":
            return [f"recomp_{state[m]}({_fmt_mem(ops[0])}); /* {m} {insn.op_str} */"]
        if m.startswith("fcmov") and ops:
"""),
])
