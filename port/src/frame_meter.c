/* The frame counter in the picture's top left corner. On unless PORT_FPS_METER=0.
 *
 * Drawn with DrawPrimitiveUP and a font of filled rectangles, so it needs no texture, no shader and no library, and
 * looks the same on every Direct3D 8 device the toolkit has (Direct3D 11 on Windows, Vulkan on the PS5).
 *
 *   FPS      pictures shown in the last half second
 *   MS       the average time from one picture to the next over the same half second
 *   MAX      the longest of the last two seconds
 *   1% LOW   the rate of the slowest one in a hundred of the last 1,000 pictures
 *   WORK     milliseconds a picture the drawing thread was busy. Under 16.7 with the rate below 60, the game's own code
 *            is what is late
 *   DRAWS    draw calls in the last picture
 *   GPU      milliseconds a picture the drawing thread waited for the graphics chip (0 while it keeps up), where the
 *            host measures it, and the picture's lines and samples
 * The graph is the last 120 pictures; the line across it is 16.7 ms. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "d3d8_xbox.h"
#include "nv2a_pgraph_d3d11.h"
#include "frame_meter.h"

typedef struct { float x, y, z, rhw; uint32_t color; float u, v; } Vtx;
#define MAX_QUADS 2600
static Vtx s_v[MAX_QUADS * 6];
static int s_q;

/* 5x7, one byte a row, bit 4 the left column */
static const struct { char c; uint8_t r[7]; } FONT[] = {
    {'0',{14,17,19,21,25,17,14}},{'1',{4,12,4,4,4,4,14}},{'2',{14,17,1,2,4,8,31}},{'3',{31,2,4,2,1,17,14}},
    {'4',{2,6,10,18,31,2,2}},{'5',{31,16,30,1,1,17,14}},{'6',{6,8,16,30,17,17,14}},{'7',{31,1,2,4,8,8,8}},
    {'8',{14,17,17,14,17,17,14}},{'9',{14,17,17,15,1,2,12}},{'.',{0,0,0,0,0,12,12}},{'%',{24,25,2,4,8,19,3}},
    {'A',{14,17,17,31,17,17,17}},{'D',{28,18,17,17,17,18,28}},{'F',{31,16,16,30,16,16,16}},{'K',{17,18,20,24,20,18,17}},
    {'L',{16,16,16,16,16,16,31}},{'M',{17,27,21,21,17,17,17}},{'O',{14,17,17,17,17,17,14}},{'P',{30,17,17,30,16,16,16}},
    {'R',{30,17,17,30,20,18,17}},{'S',{15,16,16,14,1,1,30}},{'W',{17,17,17,21,21,21,10}},{'X',{17,17,10,4,10,17,17}},
    {'G',{14,17,16,23,17,17,15}},{'U',{17,17,17,17,17,17,14}},
};

static void rect(float x0, float y0, float x1, float y1, uint32_t c)
{
    static const int at[6] = { 0, 1, 2, 0, 2, 3 };
    float px[4], py[4];
    int i;
    if (s_q >= MAX_QUADS)
        return;
    px[0] = px[3] = x0; px[1] = px[2] = x1; py[0] = py[1] = y0; py[2] = py[3] = y1;
    for (i = 0; i < 6; i++) {
        Vtx *v = &s_v[s_q * 6 + i];
        v->x = px[at[i]]; v->y = py[at[i]]; v->z = 0.0f; v->rhw = 1.0f; v->color = c; v->u = v->v = 0.0f;
    }
    s_q++;
}

/* sx, sy: one font pixel in the picture's units (they differ: a 16:9 picture in a 720x480 frame) */
static float text(float x, float y, float sx, float sy, uint32_t c, const char *s)
{
    for (; *s; s++, x += 6 * sx) {
        size_t g;
        int row, col, run;
        for (g = 0; g < sizeof FONT / sizeof FONT[0] && FONT[g].c != *s; g++)
            ;
        if (g == sizeof FONT / sizeof FONT[0])
            continue;
        for (row = 0; row < 7; row++)
            for (col = 0; col < 5; col += run + 1) {        /* a run of lit pixels is one rectangle */
                for (run = 0; col + run < 5 && (FONT[g].r[row] >> (4 - col - run) & 1); run++)
                    ;
                if (run)
                    rect(x + col * sx, y + row * sy, x + (col + run) * sx, y + (row + 1) * sy, c);
            }
    }
    return x;
}

static int by_size(const void *a, const void *b)
{
    float d = *(const float *)b - *(const float *)a;
    return d > 0 ? 1 : d < 0 ? -1 : 0;
}

/* What was measured: read by a host that draws its own counter (frame_meter_stats). */
enum { N = 1000, BARS = 120 };
static float all[N];
static unsigned count, s_draws;
static float fps, avg, work, low, gpu;

static int s_show = -1;             /* -1: PORT_FPS_METER decides */
static double s_gpu_sum = -1;       /* -1: the host does not measure it */
static char s_note[24];
void frame_meter_show(int on) { s_show = on != 0; }
void frame_meter_gpu_wait(double ms) { s_gpu_sum = (s_gpu_sum < 0 ? 0 : s_gpu_sum) + ms; }
void frame_meter_note(const char *text) { snprintf(s_note, sizeof s_note, "%s", text ? text : ""); }

void frame_meter_draw(IDirect3DDevice8 *dev, double now_ms, double busy_ms, unsigned draws, float w, float h)
{
    extern void d3d8_combiners_clear_nv2a(void);
    extern void d3d8_SetScissorRect(UINT x, UINT y, UINT w, UINT h);
    extern void pgraph_d3d11_set_placement(float kx, float bx);
    extern void pgraph_d3d11_set_placement_y(float ky, float by);
    static float sorted[N];
    static unsigned last_draws;
    static double last_ms, since_ms, busy_sum;
    static unsigned since_n;
    static int on = -1;
    float worst = 0, sx, sy, x, y, pw, ph;
    char s[64];
    int i, have;
    uint32_t col;

    if (on < 0) {
        const char *e = getenv("PORT_FPS_METER");
        on = !(e && *e == '0');
    }
    if (s_show >= 0)
        on = s_show;
    if (last_ms > 0) {
        float ms = (float)(now_ms - last_ms);
        all[count++ % N] = ms;
        busy_sum += busy_ms;
        since_n++;
        if (now_ms - since_ms >= 500.0) {
            int n = count < N ? (int)count : N;
            fps = (float)(since_n * 1000.0 / (now_ms - since_ms));
            avg = (float)((now_ms - since_ms) / since_n);
            work = (float)(busy_sum / since_n);
            if (s_gpu_sum >= 0) { gpu = (float)(s_gpu_sum / since_n); s_gpu_sum = 0; }
            memcpy(sorted, all, (size_t)n * sizeof(float));
            qsort(sorted, (size_t)n, sizeof(float), by_size);
            {
                int k = n / 100 > 0 ? n / 100 : 1;
                float sum = 0;
                for (i = 0; i < k; i++)
                    sum += sorted[i];
                low = sum > 0 ? 1000.0f * k / sum : 0;
            }
            since_ms = now_ms; since_n = 0; busy_sum = 0;
        }
    } else {
        since_ms = now_ms;
    }
    last_ms = now_ms;
    draws -= last_draws; last_draws += draws;
    s_draws = draws;
    if (!on || !count)
        return;

    /* one font pixel is 1/360 of the picture's height, and as wide as it is high on a 16:9 screen */
    sy = h / 360.0f; sx = w / 640.0f;
    have = s_gpu_sum >= 0 || s_note[0];             /* a fourth line */
    x = 8 * sx; y = 6 * sy; pw = 134 * sx; ph = (have ? 72 : 62) * sy;
    s_q = 0;
    rect(x - 4 * sx, y - 3 * sy, x - 4 * sx + pw, y - 3 * sy + ph, 0xB0000000u);
    col = fps >= 58.5f ? 0xFF6CF07Au : fps >= 45.0f ? 0xFFF5D04Au : 0xFFFF6A5Au;
    snprintf(s, sizeof s, "%.1f FPS", fps);
    text(x, y, sx, sy, col, s);
    snprintf(s, sizeof s, "%.2f MS", avg);
    text(x + 66 * sx, y, sx, sy, col, s);
    have = count < BARS ? (int)count : BARS;
    for (i = 0; i < have; i++) {
        float v = all[(count - 1 - i) % N];
        if (v > worst) worst = v;
    }
    snprintf(s, sizeof s, "MAX %.1f", worst);
    text(x, y + 10 * sy, sx, sy, 0xFFE8E8E8u, s);
    snprintf(s, sizeof s, "1%% LOW %.0f", low);
    text(x + 66 * sx, y + 10 * sy, sx, sy, 0xFFE8E8E8u, s);
    snprintf(s, sizeof s, "WORK %.1f", work);
    text(x, y + 20 * sy, sx, sy, 0xFFE8E8E8u, s);
    snprintf(s, sizeof s, "DRAWS %u", draws);
    text(x + 66 * sx, y + 20 * sy, sx, sy, 0xFFE8E8E8u, s);
    if (s_gpu_sum >= 0) {
        snprintf(s, sizeof s, "GPU %.1f", gpu);
        text(x, y + 30 * sy, sx, sy, gpu < 0.5f ? 0xFFE8E8E8u : 0xFFF5D04Au, s);
    }
    if (s_note[0])
        text(x + 66 * sx, y + 30 * sy, sx, sy, 0xFFE8E8E8u, s_note);
    if (s_gpu_sum >= 0 || s_note[0])
        y += 10 * sy;
    have = count < BARS ? (int)count : BARS;
    {
        float base = y + 55 * sy, full = 24 * sy;           /* the graph's top is 33.3 ms */
        for (i = 0; i < have; i++) {
            float v = all[(count - 1 - i) % N], t = v > 33.3f ? 1.0f : v / 33.3f, bx = x + (BARS - 1 - i) * sx;
            rect(bx, base - full * t, bx + sx, base, v < 17.7f ? 0xFF6CF07Au : v < 25.0f ? 0xFFF5D04Au : 0xFFFF6A5Au);
        }
        rect(x, base - full * 0.5f - 0.4f * sy, x + BARS * sx, base - full * 0.5f, 0x90FFFFFFu);
    }

    /* Everything the next batch needs it sets itself. */
    pgraph_d3d11_set_placement(1.0f, 0.0f);
    pgraph_d3d11_set_placement_y(1.0f, 0.0f);
    d3d8_SetScissorRect(0, 0, 0, 0);
    d3d8_combiners_clear_nv2a();
    for (i = 0; i < 4; i++)
        dev->lpVtbl->SetTexture(dev, (DWORD)i, NULL);
    dev->lpVtbl->SetVertexShader(dev, D3DFVF_XYZRHW | D3DFVF_DIFFUSE | D3DFVF_TEX1);
    dev->lpVtbl->SetRenderState(dev, D3DRS_ZENABLE, FALSE);
    dev->lpVtbl->SetRenderState(dev, D3DRS_STENCILENABLE, FALSE);
    dev->lpVtbl->SetRenderState(dev, D3DRS_ALPHATESTENABLE, FALSE);
    dev->lpVtbl->SetRenderState(dev, D3DRS_CULLMODE, D3DCULL_NONE);
    dev->lpVtbl->SetRenderState(dev, D3DRS_COLORWRITEENABLE, 7);
    dev->lpVtbl->SetRenderState(dev, D3DRS_ALPHABLENDENABLE, TRUE);
    dev->lpVtbl->SetRenderState(dev, D3DRS_SRCBLEND, D3DBLEND_SRCALPHA);
    dev->lpVtbl->SetRenderState(dev, D3DRS_DESTBLEND, D3DBLEND_INVSRCALPHA);
    dev->lpVtbl->SetRenderState(dev, D3DRS_BLENDOP, 1);          /* add */
    dev->lpVtbl->BeginScene(dev);
    dev->lpVtbl->DrawPrimitiveUP(dev, D3DPT_TRIANGLELIST, (UINT)s_q * 2, s_v, sizeof(Vtx));
}

void frame_meter_stats(FrameMeterStats *out)
{
    unsigned i, have = count < BARS ? count : BARS;
    memset(out, 0, sizeof *out);
    out->fps = fps; out->ms = avg; out->low_fps = low; out->work_ms = work;
    out->gpu_ms = gpu; out->have_gpu = s_gpu_sum >= 0;
    out->draws = s_draws; out->frames = count;
    for (i = 0; i < have; i++) {
        float v = all[(count - 1 - i) % N];
        if (v > out->worst_ms) out->worst_ms = v;
    }
}

unsigned frame_meter_history(float *ms, unsigned n)
{
    unsigned i, have = count < N ? count : N;
    if (have > n) have = n;
    for (i = 0; i < have; i++)
        ms[i] = all[(count - have + i) % N];
    return have;
}
