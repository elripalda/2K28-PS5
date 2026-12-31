/* The PS5 program (port/ps5/main_ps5.c) run in Linux: the same start-up, hub, thread layer, scheduler and translated
 * game, to find what would stop it on the console. What host_ps5.c provides, in a few lines. Built two ways:
 *   game      no Direct3D at all (run.sh)
 *   game-vk   the PS5's Vulkan renderer on whatever driver is there (pic.sh, -DLX_VK)
 * LX_GAME = the game folder (GameData), LX_ROOT = where saves, settings and logs go, LX_APP = the app folder (hub/ is in
 * it). LX_WINDOW=3840x2160 gives game-vk a window nobody sees, so the picture is composed and the hub drawn as on the
 * TV (RECOMP_WINDOW_SHOT saves what it shows). LX_HUB_KEYS = the hub's controller, see ps5_hub_pad. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <execinfo.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include "../src/host.h"
#include "d3d8_xbox.h"
#include "d3d8_present.h"

static const char *env(const char *n, const char *d) { const char *e = getenv(n); return e && *e ? e : d; }
const char *ps5_root(void) { return env("LX_APP", env("LX_ROOT", ".")); }
const char *ps5_data_home(void) { return env("LX_ROOT", "."); }
void ps5_profile_wanted(int on) { if (on) fprintf(stderr, "[LX] performance log asked for (the console's profiler; LX_PROF here)\n"); }
const char *ps5_game_dir(void) { return env("LX_GAME", "disc"); }
const char *ps5_game_xbe(void) { static char p[600]; snprintf(p, sizeof p, "%s/default.xbe", ps5_game_dir()); return p; }
const char *ps5_save_dir(void) { static char p[600]; snprintf(p, sizeof p, "%s/save", ps5_data_home()); mkdir(p, 0777); return p; }
void ps5_notify(const char *text) { fprintf(stderr, "[NOTIFY] %s\n", text); }
void ps5_crash_note(const char *what, unsigned long long pc, unsigned long long addr)
{
    void *b[48];
    fprintf(stderr, "[CRASH] %s at %llx address %llx\n", what, pc, addr);
    fflush(stderr);
    backtrace_symbols_fd(b, backtrace(b, 48), 2);
}

/* The hub's controller: LX_HUB_KEYS="wait:90 r1 r1 down cross ...". One press every 24 pictures; "wait:N" waits N
 * pictures first; "hold" keeps the hub open after the last one (else START GAME is pressed for it... no: it just
 * waits). The names: up down left right cross circle square triangle l1 r1 options r3. */
unsigned ps5_hub_pad(void)
{
    static const struct { const char *name; unsigned bit; } keys[] = {
        { "up", 1 }, { "down", 2 }, { "left", 4 }, { "right", 8 }, { "cross", 16 }, { "circle", 32 }, { "square", 64 },
        { "triangle", 128 }, { "l1", 256 }, { "r1", 512 }, { "options", 1024 }, { "r3", 2048 },
    };
    static const char *at;
    static int started, wait = 30;
    char word[24];
    size_t n = 0, i;
    if (!started) {
        started = 1;
        at = getenv("LX_HUB_KEYS");
    }
    if (!at)
        return 0;
    if (wait > 0) {
        wait--;
        return 0;
    }
    while (*at == ' ')
        at++;
    while (at[n] && at[n] != ' ' && n + 1 < sizeof word)
        word[n] = at[n], n++;
    word[n] = 0;
    at += n;
    if (!n)
        return 0;
    wait = 24;
    if (!strncmp(word, "wait:", 5)) {
        wait = atoi(word + 5);
        return 0;
    }
    for (i = 0; i < sizeof keys / sizeof keys[0]; i++)
        if (!strcmp(word, keys[i].name))
            return keys[i].bit;
    fprintf(stderr, "[LX] LX_HUB_KEYS: no button called %s\n", word);
    return 0;
}

/* LX_PROF=<file>: where the program's CPU time goes. A timer interrupts whichever thread is running a thousand times a
 * second of CPU time; the place it was at, the first address of this program on its stack and its thread are kept, and
 * written to the file every 5 seconds (port/linux/prof.py names them). LX_PROF_AFTER=<seconds> starts it late. */
#include <signal.h>
#include <sys/syscall.h>
#include <sys/time.h>
#include <pthread.h>
#include <ucontext.h>
extern char __executable_start, _end;
enum { PROF_MAX = 1 << 21 };
static struct { uint64_t pc, caller; uint32_t tid; } *s_prof;
static volatile uint32_t s_prof_n;
static void prof_tick(int sig, siginfo_t *si, void *uc)
{
    const ucontext_t *c = uc;
    uint64_t pc = (uint64_t)c->uc_mcontext.gregs[REG_RIP], caller = 0, lo = (uint64_t)(uintptr_t)&__executable_start, hi = (uint64_t)(uintptr_t)&_end;
    const uint64_t *sp = (const uint64_t *)c->uc_mcontext.gregs[REG_RSP];
    uint32_t i = __atomic_fetch_add(&s_prof_n, 1, __ATOMIC_RELAXED);
    int k, n = (int)((0x1000 - ((uintptr_t)sp & 0xFFF)) / 8);
    (void)sig; (void)si;
    if (i >= PROF_MAX)
        return;
    for (k = 0; k < n && k < 96; k++)
        if (sp[k] >= lo && sp[k] < hi) { caller = sp[k]; break; }
    s_prof[i].pc = pc; s_prof[i].caller = caller; s_prof[i].tid = (uint32_t)syscall(SYS_gettid);
}
static unsigned s_prof_after;       /* read before any thread starts: getenv beside the program's setenv is not safe */
static void *prof_writer(void *path)
{
    struct sigaction sa;
    struct itimerval it = { { 0, 1000 }, { 0, 1000 } };
    sleep(s_prof_after);
    s_prof = calloc(PROF_MAX, sizeof *s_prof);
    memset(&sa, 0, sizeof sa);
    sa.sa_sigaction = prof_tick;
    sa.sa_flags = SA_SIGINFO | SA_RESTART;
    sigaction(SIGPROF, &sa, NULL);
    setitimer(ITIMER_PROF, &it, NULL);
    for (;;) {
        FILE *f;
        uint32_t n;
        uint64_t base = (uint64_t)(uintptr_t)&__executable_start;
        sleep(5);
        n = s_prof_n < PROF_MAX ? s_prof_n : PROF_MAX;
        if ((f = fopen(path, "wb")) != NULL) {
            fwrite(&base, 8, 1, f);
            fwrite(s_prof, sizeof *s_prof, n, f);
            fclose(f);
        }
    }
    return NULL;
}
/* LX_STATS=1: every 10 seconds, what the PS5 build's heartbeat counts: device-register traps, guest CPU hand-overs
 * and kernel calls since the last line. */
uint64_t mmio_trap_fault_count(void);
uint64_t mmio_trap_neighbour_count(void);
void guest_turn_counts(uint64_t *handoffs, uint64_t *kicks);
long long xbox_kernel_call_count(void);
static void *stats_writer(void *unused)
{
    uint64_t t0 = 0, n0 = 0, h0 = 0, k0 = 0;
    long long c0 = 0;
    (void)unused;
    for (;;) {
        uint64_t t, n, h, k;
        long long c;
        sleep(10);
        t = mmio_trap_fault_count(); n = mmio_trap_neighbour_count(); c = xbox_kernel_call_count();
        guest_turn_counts(&h, &k);
        {
            extern volatile uint64_t g_port_fault_count;
            static uint64_t f0;
            uint64_t f = g_port_fault_count;
            fprintf(stderr, "[STATS] 10 s: device accesses by fault %llu, traps %llu (neighbour %llu), kernel calls %lld, hand-overs %llu, kicks %llu\n",
                    (unsigned long long)(f - f0), (unsigned long long)(t - t0), (unsigned long long)(n - n0), c - c0,
                    (unsigned long long)(h - h0), (unsigned long long)(k - k0));
            f0 = f;
            {
                extern struct port_fault_site { uint32_t va; uintptr_t pc; uint64_t n; } g_port_fault_sites[32];
                int i, j;
                for (j = 0; j < 10; j++) {              /* the ten busiest, then forget them all */
                    int top = -1;
                    Dl_info di;
                    for (i = 0; i < 32; i++)
                        if (g_port_fault_sites[i].n && (top < 0 || g_port_fault_sites[i].n > g_port_fault_sites[top].n))
                            top = i;
                    if (top < 0)
                        break;
                    memset(&di, 0, sizeof di);
                    dladdr((void *)g_port_fault_sites[top].pc, &di);
                    fprintf(stderr, "[STATS]   %8llu  register 0x%08X from %s+0x%lx\n", (unsigned long long)g_port_fault_sites[top].n,
                            g_port_fault_sites[top].va, di.dli_sname ? di.dli_sname : "?",
                            di.dli_saddr ? (unsigned long)(g_port_fault_sites[top].pc - (uintptr_t)di.dli_saddr) : 0ul);
                    g_port_fault_sites[top].n = 0;
                }
                memset(g_port_fault_sites, 0, sizeof g_port_fault_sites);
            }
        }
        t0 = t; n0 = n; c0 = c; h0 = h; k0 = k;
    }
    return NULL;
}

int host_posix_run(int (*game_main)(void))
{
    pthread_t th;
    {
        extern int g_port_fault_stats;
        g_port_fault_stats = getenv("LX_STATS") != NULL;
    }
    if (getenv("LX_STATS"))
        pthread_create(&th, NULL, stats_writer, NULL);
    if (getenv("LX_PROF")) {
        s_prof_after = (unsigned)atoi(env("LX_PROF_AFTER", "0"));
        pthread_create(&th, NULL, prof_writer, strdup(getenv("LX_PROF")));
    }
    return game_main();
}

#ifndef LX_VK
/* no Direct3D: the translator then does nothing, and there is no hub */
int host_posix_open_window(int w, int h, const char *t) { (void)w; (void)h; (void)t; return 0; }
void d3d8_vk_set_target(unsigned lines, unsigned samples) { (void)lines; (void)samples; }
void d3d8_vk_get_target(unsigned *w, unsigned *h, unsigned *s) { if (w) *w = 0; if (h) *h = 0; if (s) *s = 1; }
double d3d8_vk_gpu_wait_ms(void) { return 0; }
struct HubPaths;
void hub_run(const struct HubPaths *p) { (void)p; }
const char *post_fx_apply(int upscale, int sharp, int crt) { (void)upscale; (void)sharp; (void)crt; return ""; }
struct HudInfo;
void hud_show(const struct HudInfo *info) { (void)info; }
IDirect3D8 *xbox_Direct3DCreate8(UINT v) { (void)v; return NULL; }
IDirect3DDevice8 *xbox_GetD3DDevice(void) { return NULL; }
volatile int g_suppress_present = 0;
void d3d8_SetScissorRect(UINT x, UINT y, UINT w, UINT h) { (void)x; (void)y; (void)w; (void)h; }
void d3d8_SetPolygonOffset(float a, float b) { (void)a; (void)b; }
void d3d8_SetDrawPlacement(float a, float b) { (void)a; (void)b; }
void d3d8_SetDrawPlacementY(float a, float b) { (void)a; (void)b; }
void d3d8_SetBlendColor(DWORD c) { (void)c; }
void d3d8_RequestSideFill(void) { }
void d3d8_Nv2aPointMode(int on, float size) { (void)on; (void)size; }
int d3d8_Nv2aProgramDraw(uint32_t hash, const char *hlsl, uint32_t used, const float *consts, uint32_t version, float zscale,
                         const float texscale[2], const float *verts, uint32_t nverts, const uint16_t *idx, uint32_t nidx)
{ (void)hash; (void)hlsl; (void)used; (void)consts; (void)version; (void)zscale; (void)texscale; (void)verts; (void)nverts; (void)idx; (void)nidx; return 1; }
HRESULT d3d8_CopySurfaceGpu(IDirect3DSurface8 *d, IDirect3DSurface8 *s) { (void)d; (void)s; return (HRESULT)-1; }
void d3d8_present_enable_scaling(int a) { (void)a; }
void d3d8_present_set_canvas_aspect(unsigned a, unsigned b) { (void)a; (void)b; }
void d3d8_present_set_aspect(int k, unsigned a, unsigned b) { (void)k; (void)a; (void)b; }
void d3d8_present_set_linear_filter(int a) { (void)a; }
void d3d8_present_set_render_scale(unsigned a) { (void)a; }
#else
/* A window nobody sees (VK_EXT_headless_surface): the swap chain, the composing and the hub's overlay all run as they
 * do on the TV. LX_WINDOW=WIDTHxHEIGHT. */
#include <vulkan/vulkan.h>
#include "d3d8_vk.h"
static int s_win_w, s_win_h;
static int lx_surface(void *instance, void *surface, void *user)
{
    VkHeadlessSurfaceCreateInfoEXT ci = { VK_STRUCTURE_TYPE_HEADLESS_SURFACE_CREATE_INFO_EXT };
    (void)user;
    return vkCreateHeadlessSurfaceEXT((VkInstance)instance, &ci, NULL, (VkSurfaceKHR *)surface) == VK_SUCCESS;
}
static void lx_size(int *w, int *h, void *user) { (void)user; *w = s_win_w; *h = s_win_h; }
static unsigned lx_hz(void *user) { (void)user; return 60; }
int host_posix_open_window(int w, int h, const char *t)
{
    static const char *const ext[] = { "VK_KHR_surface", "VK_EXT_headless_surface" };
    static D3D8VkHost host;
    const char *e = getenv("LX_WINDOW");
    (void)w; (void)h; (void)t;
    if (!e || sscanf(e, "%dx%d", &s_win_w, &s_win_h) != 2)
        return 0;
    host.instance_extensions = ext;
    host.instance_extension_count = 2;
    host.create_surface = lx_surface;
    host.drawable_size = lx_size;
    host.refresh_hz = lx_hz;
    d3d8_vk_set_host(&host);
    return 1;
}

/* The PS5's own Vulkan renderer, drawing with no window (Ubuntu's software driver, or any other): LX_SHOT = a folder, one
 * picture in LX_SHOT_EVERY is saved there. The linker sends frame_meter_draw here (--wrap), so nothing else changes. */
void __real_frame_meter_draw(IDirect3DDevice8 *dev, double now_ms, double busy_ms, unsigned draws, float w, float h);
void __wrap_frame_meter_draw(IDirect3DDevice8 *dev, double now_ms, double busy_ms, unsigned draws, float w, float h)
{
    static unsigned frame, tw, th;
    unsigned every = (unsigned)atoi(env("LX_SHOT_EVERY", "120")), x, y;
    const char *dir = getenv("LX_SHOT");
    IDirect3DSurface8 *surf = NULL;
    D3DLOCKED_RECT lr = { 0 };
    __real_frame_meter_draw(dev, now_ms, busy_ms, draws, w, h);
    if (!dir || frame++ % (every ? every : 120))
        return;
    { const char *e = getenv("PORT_SCALE"); unsigned s = e && atoi(e) > 0 ? (unsigned)atoi(e) : 2; tw = d3d8_canvas_width(720, 480, s, 16, 9); th = 480 * s; }
    if (FAILED(dev->lpVtbl->GetBackBuffer(dev, 0, 0, &surf)) || !surf || FAILED(surf->lpVtbl->LockRect(surf, &lr, NULL, 0)) || !lr.pBits)
        return;
    {
        char path[600]; FILE *f; static uint8_t row[8192 * 3];
        snprintf(path, sizeof path, "%s/frame-%06u.ppm", dir, frame - 1);
        if ((unsigned)lr.Pitch >= tw * 4 && (f = fopen(path, "wb")) != NULL) {
            fprintf(f, "P6 %u %u 255\n", tw, th);
            for (y = 0; y < th; y++) {
                const uint8_t *p = (const uint8_t *)lr.pBits + (size_t)y * (size_t)lr.Pitch;
                for (x = 0; x < tw; x++) { row[x * 3] = p[x * 4]; row[x * 3 + 1] = p[x * 4 + 1]; row[x * 3 + 2] = p[x * 4 + 2]; }
                fwrite(row, 3, tw, f);
            }
            fclose(f);
        }
    }
    surf->lpVtbl->UnlockRect(surf);
}
#endif
