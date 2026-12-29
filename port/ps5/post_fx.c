/* SOFTDRINK 2K28 PS5 - what happens to the game's picture on its way to the TV.
 *
 * The Vulkan device copies the picture to the TV's image, scaling it when the two differ. This puts shaders in
 * between (d3d8_vk_set_post, see d3d8_vk.h for what a shader is given):
 *
 *   FSR 1      AMD FidelityFX Super Resolution 1, from AMD's own headers (third_party/fsr1, MIT): EASU scales the
 *              picture up to the TV's size along its edges, RCAS sharpens what comes out. Only when the picture is
 *              smaller than the TV's; a picture that is larger is scaled down plainly.
 *   Sharpness  RCAS on its own, on a picture that already has the TV's size, or after either scale.
 *   CRT        the picture as a television tube shows it (crt_fs below).
 *
 * The shaders are compiled on the console the first time a picture is shown with them; if one does not compile, the
 * device says so in the log and copies the picture as before. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "d3d8_vk.h"
#include "post_fx.h"

extern const char fsr1_ffx_a_h[], fsr1_ffx_fsr1_h[];        /* third_party/fsr1/fsr1_text.c */

/* ---- FSR 1 ---------------------------------------------------------------------- */
static const char s_fsr_head[] =
    "#define A_GPU 1\n"
    "#define A_GLSL 1\n";
static const char s_easu_mid[] =
    "\n#define FSR_EASU_F 1\n"
    "AF4 FsrEasuRF(AF2 p) { return textureGather(tex, p, 0); }\n"
    "AF4 FsrEasuGF(AF2 p) { return textureGather(tex, p, 1); }\n"
    "AF4 FsrEasuBF(AF2 p) { return textureGather(tex, p, 2); }\n";
static const char s_easu_main[] =
    "\nvoid main() {\n"
    "    AU4 c0, c1, c2, c3;\n"
    "    AF3 c;\n"
    "    FsrEasuCon(c0, c1, c2, c3, post.src.x, post.src.y, post.src.x, post.src.y, post.dst.x, post.dst.y);\n"
    "    FsrEasuF(c, AU2(gl_FragCoord.xy - post.org.xy), c0, c1, c2, c3);\n"
    "    color = vec4(c, 1.0);\n"
    "}\n";
/* RCAS reads the picture pixel for pixel: what it reads has the size of what it writes. post.p0.x is the
 * sharpness in stops: 0 the most, each stop half of that. */
static const char s_rcas_mid[] =
    "\n#define FSR_RCAS_F 1\n"
    "AF4 FsrRcasLoadF(ASU2 p) { return texelFetch(tex, clamp(p, ASU2(0, 0), ASU2(post.src.xy) - ASU2(1, 1)), 0); }\n"
    "void FsrRcasInputF(inout AF1 r, inout AF1 g, inout AF1 b) {}\n";
static const char s_rcas_main[] =
    "\nvoid main() {\n"
    "    AU4 con;\n"
    "    AF3 c;\n"
    "    FsrRcasCon(con, post.p0.x);\n"
    "    FsrRcasF(c.r, c.g, c.b, AU2(gl_FragCoord.xy - post.org.xy), con);\n"
    "    color = vec4(c, 1.0);\n"
    "}\n";
/* The plain scale, as a scaling pass (so that RCAS can follow it). */
static const char s_plain_fs[] =
    "void main() { color = vec4(texture(tex, (gl_FragCoord.xy - post.org.xy) * post.dst.zw).rgb, 1.0); }\n";

/* ---- the CRT -------------------------------------------------------------------- */
/* A television tube, the way one makes a picture:
 *   - the picture is a raster of 480 lines (post.org.w, the game's own). Each line is the signal along it: a little
 *     soft from left to right (a tube's bandwidth), and for a game drawn sharper than 480 lines the average over the
 *     line's own height;
 *   - an electron beam draws each line. Its spot is a soft bell across the line, narrow where the picture is dark
 *     and wide where it is bright, and it carries the same light either way: dark pictures show the lines apart,
 *     bright ones close up;
 *   - the light comes out through an aperture grille: red, green and blue phosphor stripes about 640 sets across
 *     the screen (a 27 inch set), each colour only through its own;
 *   - the glass scatters a little of it, which lifts the black between the lines;
 *   - curved (post.p0.x = 1), the face bulges, has rounded corners and is a little darker toward them.
 * Light is added in linear terms and turned back into the TV's signal at the end. */
static const char s_crt_fs[] =
    "float LINES;\n"
    "vec3 tap(vec2 uv) { vec3 c = texture(tex, uv).rgb; return c * c; }\n"
    "vec3 scanline(float u, float row) {\n"
    "    float v = (row + 0.5) / LINES, dv = 0.22 / LINES, du = 9.0 / (16.0 * LINES);\n"
    "    vec3 c = (tap(vec2(u, v - dv)) + tap(vec2(u, v + dv))) * 0.2013;\n"
    "    c += (tap(vec2(u - 0.5 * du, v - dv)) + tap(vec2(u - 0.5 * du, v + dv))) * 0.1221;\n"
    "    c += (tap(vec2(u + 0.5 * du, v - dv)) + tap(vec2(u + 0.5 * du, v + dv))) * 0.1221;\n"
    "    c += (tap(vec2(u - du, v - dv)) + tap(vec2(u - du, v + dv))) * 0.0272;\n"
    "    c += (tap(vec2(u + du, v - dv)) + tap(vec2(u + du, v + dv))) * 0.0272;\n"
    "    return c;\n"
    "}\n"
    "vec3 beam(float d, vec3 c) {\n"
    "    vec3 sigma = mix(vec3(0.25), vec3(0.42), sqrt(clamp(c, 0.0, 1.0)));\n"
    "    return exp(-d * d / (2.0 * sigma * sigma)) / (sigma * 2.5066);\n"
    "}\n"
    "void main() {\n"
    "    LINES = post.org.w > 1.0 ? post.org.w : 480.0;\n"
    "    vec2 px = gl_FragCoord.xy - post.org.xy;\n"
    "    vec2 mid = px * post.dst.zw * 2.0 - 1.0;\n"
    "    float curve = post.p0.x;\n"
    "    vec2 w = mid * vec2(1.0 + mid.y * mid.y * 0.030 * curve, 1.0 + mid.x * mid.x * 0.042 * curve);\n"
    "    vec2 uv = w * 0.5 + 0.5;\n"
    "    float y = uv.y * LINES - 0.5, row = floor(y), f = y - row;\n"
    "    vec3 a = scanline(uv.x, row), b = scanline(uv.x, row + 1.0);\n"
    "    vec3 c = a * beam(f, a) + b * beam(1.0 - f, b);\n"
    "    c += (a + b) * 0.035;\n"
    "    float pitch = max(3.0, floor(post.dst.x / 640.0 + 0.5));\n"
    "    float t = px.x / pitch;\n"
    "    vec3 d = abs(fract(vec3(t) - vec3(1.0, 3.0, 5.0) / 6.0 + 0.5) - 0.5);\n"
    "    vec3 grille = mix(vec3(1.0), vec3(0.42), smoothstep(0.125, 0.21, d));\n"
    "    c *= grille * 1.58;\n"
    "    float edge = 1.0;\n"
    "    if (curve > 0.0) {\n"
    "        vec2 q = max(abs(w) - (1.0 - vec2(0.045, 0.08)), 0.0) / vec2(0.045, 0.08);\n"
    "        edge = 1.0 - smoothstep(0.86, 1.0, length(q));\n"
    "        c *= mix(1.0, 0.78, smoothstep(0.35, 1.9, dot(mid, mid)));\n"
    "    }\n"
    "    color = vec4(sqrt(clamp(c, 0.0, 1.0)) * edge, 1.0);\n"
    "}\n";

static char *join(const char *a, const char *b, const char *c, const char *d, const char *e)
{
    size_t n = strlen(a) + strlen(b) + strlen(c) + strlen(d) + strlen(e) + 1;
    char *s = malloc(n);
    if (s)
        snprintf(s, n, "%s%s%s%s%s", a, b, c, d, e);
    return s;
}

const char *post_fx_apply(int upscale, int sharp, int crt)
{
    static char *easu, *rcas;
    static const float stops[4] = { 1.0f, 1.3f, 0.7f, 0.2f };       /* [0]: what FSR 1 adds when sharpness is off */
    D3D8VkPost post;
    unsigned tw = 0, th = 0, ww = 0, wh = 0;
    int resize, up;

    memset(&post, 0, sizeof post);
    d3d8_vk_get_target(&tw, &th, NULL);
    d3d8_vk_get_window(&ww, &wh);
    if (sharp < 0 || sharp > 3)
        sharp = 0;
    if (!ww || !wh || !tw || !th) {             /* no TV to draw for */
        d3d8_vk_set_post(NULL);
        return "";
    }
    if (crt) {
        post.final_fs = s_crt_fs;
        post.p[0] = crt == 2 ? 1.0f : 0.0f;
        d3d8_vk_set_post(&post);
        fprintf(stderr, "[POST] CRT filter (%s) on a %ux%u screen\n", crt == 2 ? "curved" : "flat", ww, wh);
        return crt == 2 ? "CRT curved" : "CRT flat";
    }
    resize = tw != ww || th != wh;
    up = upscale && (tw < ww || th < wh);
    if (!up && !sharp) {                        /* the device's own copy */
        d3d8_vk_set_post(NULL);
        return "";
    }
    if (!easu)
        easu = join(s_fsr_head, fsr1_ffx_a_h, s_easu_mid, fsr1_ffx_fsr1_h, s_easu_main);
    if (!rcas)
        rcas = join(s_fsr_head, fsr1_ffx_a_h, s_rcas_mid, fsr1_ffx_fsr1_h, s_rcas_main);
    if (!easu || !rcas) {
        d3d8_vk_set_post(NULL);
        return "";
    }
    post.scale_fs = up ? easu : resize ? s_plain_fs : NULL;
    post.final_fs = rcas;
    post.p[0] = stops[sharp];
    d3d8_vk_set_post(&post);
    fprintf(stderr, "[POST] %ux%u to %ux%u: %s, sharpening %.1f stops\n", tw, th, ww, wh,
            up ? "FSR 1 (EASU, RCAS)" : resize ? "plain scale, RCAS" : "RCAS", stops[sharp]);
    return up ? "FSR 1" : "Sharpened";
}
