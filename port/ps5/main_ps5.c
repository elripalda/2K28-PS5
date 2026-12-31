/* SOFTDRINK 2K28 on the PS5: straight into the game. The same steps as port/src/main.c on Windows; the picture goes
 * through the toolkit's Vulkan device and the pads through SDL (port/ps5/host_ps5.c).
 *
 * It opens on the hub (port/ps5/hub): Home, Install, Settings, Saves, Controls, About. The hub writes the player's
 * settings to settings.cfg in the data folder (/data/SOFTDRINK2K28), NAME=value lines, read here when the game starts:
 *   PORT_LINES       2160  lines the game is drawn with: 480, 720, 1080, 1440, 2160
 *   PORT_UPSCALE     1     a picture smaller than the TV's is scaled up by 1 AMD FSR 1, 0 plainly
 *   PORT_SHARP       0     sharpening (FSR 1's RCAS): 0 off, 1 low, 2 medium, 3 high
 *   PORT_AA          1     samples a pixel (multisampling): 1, 2, 4
 *   PORT_ANISO       16    anisotropic texture filtering: 1 (off), 4, 8, 16
 *   PORT_CRT         0     the CRT filter: 0 off, 1 a flat tube, 2 a curved one
 *   PORT_FPS         60    30 = the game's own choice of 30 or 60 by scene
 *   PORT_BUTTONS     1     the game's button pictures: 1 PlayStation (the texture pack in mods/playstation), 0 Xbox
 *   PORT_FPS_METER   1     the frame counter: 0 off, 1 the rate, 2 the rate, a graph and the picture's details
 *   PORT_PERF_LOG    0     1 = the sampling profiler writes to logs/ps5.log
 * 2k28.cfg in the app folder is for everything else (environment variables for the runtime, one NAME=value a line);
 * PORT_HUB=0 there skips the hub. */
#include "../src/host.h"
#include <pthread.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/mman.h>
#include <xbox/xboxrecomp.h>
#include "d3d8_xbox.h"
#include "d3d8_present.h"
#include "nv2a_pgraph_d3d11.h"
#include "mmio_trap.h"
#include "input_host.h"
#include "frame_meter.h"
#include "d3d8_vk.h"
#include "hub/hub_host.h"
#include "hub/hud.h"
#include "post_fx.h"
#include "texture_pack.h"
#include "../src/port_common.h"

extern ptrdiff_t g_xbox_mem_offset;
#ifndef RECOMP_REG_BLOCK
extern RECOMP_TLS uint32_t g_eax, g_ecx, g_edx, g_esp, g_ebx, g_esi, g_edi;
#endif
void xbe_entry_point(void);
const char *ps5_root(void);
const char *ps5_game_dir(void);
const char *ps5_game_xbe(void);
const char *ps5_save_dir(void);
void ps5_notify(const char *text);
void ps5_crash_note(const char *what, unsigned long long pc, unsigned long long addr);
int host_posix_open_window(int width, int height, const char *title);
int host_posix_run(int (*game_main)(void));

void host_fatal(const char *message)
{
    char s[400];
    snprintf(s, sizeof s, "2K28: %s", message);
    fprintf(stderr, "[FATAL] %s\n", message);
    (fflush)(stderr);
    ps5_notify(s);
    sleep(3);
}

static void default_env(const char *name, const char *value) { setenv(name, value, 0); }

/* 2k28.cfg beside eboot.bin: NAME=value lines, # starts a note. */
static void read_config(void)
{
    char path[400], line[256];
    FILE *f;
    snprintf(path, sizeof path, "%s/2k28.cfg", ps5_root());
    f = fopen(path, "r");
    if (!f)
        return;
    while (fgets(line, sizeof line, f)) {
        char *eq = strchr(line, '='), *end;
        if (line[0] == '#' || !eq)
            continue;
        *eq++ = 0;
        for (end = eq + strlen(eq); end > eq && (unsigned char)end[-1] <= ' '; )
            *--end = 0;
        if (!strcmp(line, "PORT_LINES") || !strcmp(line, "PORT_AA") || !strcmp(line, "PORT_ANISO") || !strcmp(line, "PORT_FPS")
                || !strcmp(line, "PORT_FPS_METER") || !strcmp(line, "PORT_PERF_LOG") || !strcmp(line, "PORT_SCALE")
                || !strcmp(line, "PORT_UPSCALE") || !strcmp(line, "PORT_SHARP") || !strcmp(line, "PORT_CRT")
                || !strcmp(line, "PORT_BUTTONS"))
            continue;                           /* the hub's settings: settings.cfg has them */
        setenv(line, eq, 1);
    }
    fclose(f);
}

/* ---- faults: the console's device registers are reached this way ------------ */
volatile uint64_t g_port_fault_count;      /* accesses a device model answered here: each one cost a signal */
/* With g_port_fault_stats set (before any other thread starts): which registers those were and where the code that
 * touched them is. Best effort, no lock: for a heartbeat line, not for counting. */
int g_port_fault_stats;
struct port_fault_site { uint32_t va; uintptr_t pc; uint64_t n; } g_port_fault_sites[32];
static void fault_note(uint32_t va, uintptr_t pc)
{
    int i, low = 0;
    for (i = 0; i < 32; i++) {
        if (g_port_fault_sites[i].va == va && g_port_fault_sites[i].pc == pc) {
            g_port_fault_sites[i].n++;
            return;
        }
        if (g_port_fault_sites[i].n < g_port_fault_sites[low].n)
            low = i;
    }
    g_port_fault_sites[low].va = va;
    g_port_fault_sites[low].pc = pc;
    g_port_fault_sites[low].n = 1;
}
static void fault_handler(int sig, siginfo_t *si, void *ctx)
{
    uintptr_t addr = (uintptr_t)si->si_addr, rel = addr - (uintptr_t)g_xbox_mem_offset;
    uint32_t va = (uint32_t)rel;
    static volatile int reported;

    if ((sig == SIGBUS || sig == SIGSEGV) && g_xbox_mem_offset && rel <= 0xFFFFFFFFu) {
        uintptr_t pc0 = g_port_fault_stats ? (uintptr_t)mmio_trap_pc(ctx) : 0;
        if (port_device_fault(ctx, addr, va, 0)) {
            g_port_fault_count++;
            if (g_port_fault_stats)
                fault_note(va, pc0);
            return;
        }
    }
    if ((sig == SIGBUS || sig == SIGSEGV) && mmio_trap_neighbour(ctx, addr))
        return;
    if (__sync_lock_test_and_set(&reported, 1)) {
        sleep(12);                          /* another thread is writing the report */
        _exit(1);
    }
    ps5_crash_note(sig == SIGSEGV ? "SIGSEGV" : sig == SIGBUS ? "SIGBUS" : sig == SIGILL ? "SIGILL"
                   : sig == SIGFPE ? "SIGFPE" : sig == SIGABRT ? "SIGABRT" : "signal",
                   (unsigned long long)mmio_trap_pc(ctx), (unsigned long long)addr);
    alarm(10);                              /* this thread may hold the log's lock already */
    fprintf(stderr, "[CRASH] signal %d at PC %p (main is %p), fault address %p, guest 0x%08X\n",
            sig, (void *)mmio_trap_pc(ctx), (void *)host_posix_run, (void *)addr, rel <= 0xFFFFFFFFu ? va : 0);
    fprintf(stderr, "  eax %08X ecx %08X edx %08X ebx %08X esp %08X esi %08X edi %08X\n",
            g_eax, g_ecx, g_edx, g_ebx, g_esp, g_esi, g_edi);
    if (g_xbox_mem_offset && g_esp > 0x10000u && g_esp < 0x07FFF000u) {
        int i;
        fprintf(stderr, "  guest stack:");
        for (i = 0; i < 48; i++)
            fprintf(stderr, " %08X", *(volatile uint32_t *)((uintptr_t)(g_esp + 4u * (uint32_t)i) + (uintptr_t)g_xbox_mem_offset));
        fprintf(stderr, "\n");
    }
    (fflush)(stdout);
    (fflush)(stderr);
    ps5_notify("2K28 crashed. Send logs/2k28.log.err from the app folder.");
    sleep(3);
    _exit(1);
}

static void install_fault_handler(void)
{
    static const int sigs[] = { SIGSEGV, SIGBUS, SIGILL, SIGFPE, SIGABRT };
    struct sigaction sa;
    size_t i;
    memset(&sa, 0, sizeof sa);
    sa.sa_sigaction = fault_handler;
    sa.sa_flags = SA_SIGINFO | SA_NODEFER;
    sigemptyset(&sa.sa_mask);
    for (i = 0; i < sizeof sigs / sizeof sigs[0]; i++)
        sigaction(sigs[i], &sa, NULL);
}

/* The chain of game functions is in the host's stack; without the Windows unwinder only the guest's is printed. */
void host_stack_here(void) { fprintf(stderr, " (guest esp %08X)\n", g_esp); }

/* ---- settings ----------------------------------------------------------------- */
#define PORT_VERSION "0.5.2"
typedef struct { int lines, aa, aniso, fps, meter, perf, upscale, sharp, crt, buttons; } Settings;
static Settings s_set = { 2160, 1, 16, 60, 1, 0, 1, 0, 0, 1 };
static char s_cfg_path[512];
const char *ps5_data_home(void);
void ps5_profile_wanted(int on);
void port_set_fps(int fps);
void pgraph_d3d11_set_aniso(int samples);

/* settings.cfg: what the hub writes. Read when the program starts (the device is made with it) and again when the
 * hub closes. */
static void settings_read(void)
{
    static const struct { const char *name; int *value; } names[] = {
        { "PORT_LINES", &s_set.lines }, { "PORT_AA", &s_set.aa }, { "PORT_ANISO", &s_set.aniso },
        { "PORT_FPS", &s_set.fps }, { "PORT_FPS_METER", &s_set.meter }, { "PORT_PERF_LOG", &s_set.perf },
        { "PORT_UPSCALE", &s_set.upscale }, { "PORT_SHARP", &s_set.sharp }, { "PORT_CRT", &s_set.crt },
        { "PORT_BUTTONS", &s_set.buttons },
    };
    const char *home = ps5_data_home();
    char line[256];
    FILE *f;
    size_t i;
    snprintf(s_cfg_path, sizeof s_cfg_path, "%s/settings.cfg", home ? home : ps5_root());
    f = fopen(s_cfg_path, "r");
    if (!f)
        return;
    while (fgets(line, sizeof line, f)) {
        char *eq = strchr(line, '=');
        if (line[0] == '#' || !eq)
            continue;
        *eq++ = 0;
        for (i = 0; i < sizeof names / sizeof names[0]; i++)
            if (!strcmp(line, names[i].name))
                *names[i].value = atoi(eq);
    }
    fclose(f);
    if (s_set.lines < 480 || s_set.lines > 2160) s_set.lines = 2160;
    if (s_set.aa != 2 && s_set.aa != 4) s_set.aa = 1;
    if (s_set.aniso < 1 || s_set.aniso > 16) s_set.aniso = 16;
    if (s_set.meter < 0 || s_set.meter > 2) s_set.meter = 1;
    if (s_set.sharp < 0 || s_set.sharp > 3) s_set.sharp = 0;
    if (s_set.crt < 0 || s_set.crt > 2) s_set.crt = 0;
}

/* ---- the picture ------------------------------------------------------------ */
static void frame_end(void)
{
    extern double xbox_Nv2aBusyMs(void);
    static ULONGLONG last;
    static LARGE_INTEGER hz;
    LARGE_INTEGER t;
    PgraphD3D11Stats st;
    IDirect3DDevice8 *dev = xbox_GetD3DDevice();
    if (!dev)
        return;
    if (!hz.QuadPart)
        QueryPerformanceFrequency(&hz);
    QueryPerformanceCounter(&t);
    pgraph_d3d11_get_stats(&st);
    frame_meter_gpu_wait(d3d8_vk_gpu_wait_ms());
    frame_meter_draw(dev, (double)t.QuadPart * 1000.0 / (double)hz.QuadPart, xbox_Nv2aBusyMs(), st.draw_calls, 720.0f, 480.0f);
    dev->lpVtbl->Present(dev, NULL, NULL, NULL, NULL);
    if (GetTickCount64() - last > 10000) {
        last = GetTickCount64();
        fprintf(stderr, "[VIDEO] frames %u draws %u vertices %u\n", st.frames, st.draw_calls, st.vertices_submitted);
    }
}

/* The TV output and the Direct3D device, at the saved settings. The game's side of it comes later (video_start). */
static int video_open(void)
{
    IDirect3D8 *d3d;
    IDirect3DDevice8 *dev = NULL;
    D3DPRESENT_PARAMETERS pp;

    if (!host_posix_open_window(1920, 1080, "SOFTDRINK 2K28"))
        fprintf(stderr, "[PS5] no TV output; frames are drawn and not shown\n");
    d3d = xbox_Direct3DCreate8(0);
    if (!d3d)
        return 0;
    d3d8_present_enable_scaling(1);
    d3d8_present_set_canvas_aspect(16, 9);
    d3d8_present_set_aspect(1, 16, 9);
    d3d8_present_set_linear_filter(1);
    d3d8_vk_set_target((unsigned)s_set.lines, (unsigned)s_set.aa);
    memset(&pp, 0, sizeof pp);
    pp.BackBufferWidth = 720;
    pp.BackBufferHeight = 480;
    pp.BackBufferFormat = D3DFMT_A8R8G8B8;
    pp.BackBufferCount = 1;
    pp.SwapEffect = D3DSWAPEFFECT_DISCARD;
    pp.Windowed = TRUE;
    return SUCCEEDED(d3d->lpVtbl->CreateDevice(d3d, 0, 1, NULL, 0x40, &pp, &dev)) && dev;
}

/* The hub, until START GAME. */
static void run_hub(void)
{
    static const char *const usb[] = { "/mnt/usb0", "/mnt/usb1", "/mnt/usb2", "/mnt/usb3", "/mnt/usb4", "/mnt/usb5",
                                       "/mnt/usb6", "/mnt/usb7" };
    const char *home = ps5_data_home(), *more = getenv("PORT_HUB_PLACES");
    char assets[400], isos[1600], saves[1600];
    HubPaths p;
    size_t i, n = 0, m = 0;

    if (!home)
        home = ps5_root();
    snprintf(assets, sizeof assets, "%s/hub", ps5_root());
    isos[0] = saves[0] = 0;
    if (more && *more) {
        n += (size_t)snprintf(isos + n, sizeof isos - n, "%s:", more);
        m += (size_t)snprintf(saves + m, sizeof saves - m, "%s:", more);
    }
    for (i = 0; i < sizeof usb / sizeof usb[0]; i++) {
        n += (size_t)snprintf(isos + n, sizeof isos - n, "%s:", usb[i]);
        m += (size_t)snprintf(saves + m, sizeof saves - m, "%s:", usb[i]);
    }
    snprintf(isos + n, sizeof isos - n, "%s:%s:/data", home, ps5_root());
    snprintf(saves + m, sizeof saves - m, "%s/Import", home);
    memset(&p, 0, sizeof p);
    p.assets = assets;
    p.game = ps5_game_dir();
    p.save = ps5_save_dir();
    p.home = home;
    p.config = s_cfg_path;
    p.iso_places = isos;
    p.save_places = saves;
    p.version = PORT_VERSION;
    hub_run(&p);
}

/* The player's settings, to everything that draws. On the thread that draws, between frames. */
static void settings_apply(void)
{
    static char assets[400], mods[400], packs[300];
    const char *more = getenv("RECOMP_TEXTURE_PACKS"), *effect;
    unsigned w = 0, h = 0, aa = 1;
    HudInfo hud;
    settings_read();
    d3d8_vk_set_target((unsigned)s_set.lines, (unsigned)s_set.aa);
    d3d8_vk_get_target(&w, &h, &aa);
    effect = post_fx_apply(s_set.upscale, s_set.sharp, s_set.crt);
    /* The button pictures: the pack beside the program, after any the player named in 2k28.cfg. */
    snprintf(mods, sizeof mods, "%s/mods", ps5_root());
    snprintf(packs, sizeof packs, "%s%s%s", more ? more : "", more && *more && s_set.buttons ? ";" : "",
             s_set.buttons ? "playstation" : "");
    texture_pack_configure(getenv("RECOMP_TEXTURE_ROOT") ? NULL : mods, packs);
    port_set_fps(s_set.fps);
    pgraph_d3d11_set_aniso(s_set.aniso);
    ps5_profile_wanted(s_set.perf);
    /* The counter: the meter measures, the hub's overlay draws (hub/hud.cpp). */
    frame_meter_show(0);
    snprintf(assets, sizeof assets, "%s/hub", ps5_root());
    memset(&hud, 0, sizeof hud);
    hud.mode = s_set.meter;
    hud.assets = assets;
    hud.width = w; hud.height = h; hud.samples = aa;
    hud.aniso = s_set.aniso;
    hud.target_fps = s_set.fps;
    hud.effect = effect;
    hud_show(&hud);
    fprintf(stderr, "[PS5] build " PORT_VERSION ": %ux%u%s%s, %u sample%s a pixel, anisotropic %d, %d pictures a second, %s buttons,"
                    " counter %s, performance log %s\n", w, h, *effect ? ", " : "", effect, aa, aa == 1 ? "" : "s", s_set.aniso,
            s_set.fps, s_set.buttons ? "PlayStation" : "Xbox",
            s_set.meter == 2 ? "advanced" : s_set.meter ? "basic" : "off", s_set.perf ? "on" : "off");
}

/* Picture and sound on a thread of their own, which then stays, as on Windows. In three steps, the game's main thread
 * going on between them: 1 the device and the hub (no game file is needed yet); 2 after the game's memory is laid
 * out, the sound chip and the translator of the game's drawing; then the frame-rate hold, for good. */
static pthread_mutex_t s_step_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t s_step_cond = PTHREAD_COND_INITIALIZER;
static int s_step;
static void step_set(int n)
{
    pthread_mutex_lock(&s_step_lock);
    s_step = n;
    pthread_cond_broadcast(&s_step_cond);
    pthread_mutex_unlock(&s_step_lock);
}
static void step_wait(int n)
{
    pthread_mutex_lock(&s_step_lock);
    while (s_step < n)
        pthread_cond_wait(&s_step_cond, &s_step_lock);
    pthread_mutex_unlock(&s_step_lock);
}

static void *devices_thread(void *unused)
{
    const char *hub = getenv("PORT_HUB");
    int ok;
    (void)unused;
    ok = video_open();
    if (!ok)
        fprintf(stderr, "[BOOT] no video output\n");
    if (ok && !(hub && *hub == '0'))
        run_hub();
    if (ok)
        settings_apply();
    step_set(1);
    step_wait(2);
    port_sound_init();
    if (ok) {
        pgraph_d3d11_init();
        pgraph_d3d11_set_frame_end_callback(frame_end);
    }
    step_set(3);
    port_hold_frame_rate();                 /* does not return */
    return NULL;
}

static int start_devices(void)
{
    pthread_t th;
    pthread_attr_t a;
    pthread_attr_init(&a);
    pthread_attr_setstacksize(&a, 8u << 20);
    if (pthread_create(&th, &a, devices_thread, NULL) != 0)
        return 0;
    pthread_detach(th);
    step_wait(1);
    return 1;
}

static int host_main(void)
{
    InputHostConfig pads;
    void *xbe;
    size_t size = 0;

    xbox_GuestCpuSetSection(0x00AF5888u);
    install_fault_handler();
    settings_read();

    /* The screen and the hub first: until the player starts the game, none of its files is needed. */
    if (!start_devices()) {
        host_fatal("could not start the sound and picture thread");
        return 1;
    }
    xbe = port_load_file(ps5_game_xbe(), &size);
    if (!xbe) {
        host_fatal("cannot read GameData/default.xbe: install the game from your ISO on the hub's Install page");
        return 1;
    }
    if (!port_supported_xbe(xbe, size)) {
        host_fatal("GameData/default.xbe is not the SOFTDRINK 2K28 build this program was made from");
        return 1;
    }
    xbox_SetTotalRam(XBOX_DEVKIT_RAM);
    if (!xbox_MemoryLayoutInit(xbe, size)) {
        host_fatal("could not set up the game's memory");
        return 1;
    }
    g_xbox_mem_offset = xbox_GetMemoryOffset();
    xbox_HostInputDefaults(&pads);
    xbox_HostInputStart(&pads);
    step_set(2);
    step_wait(3);
    port_boot(ps5_game_dir(), ps5_save_dir());
    (fflush)(stderr);
    xbox_PinToGuestCore();
    xbe_entry_point();
    fprintf(stderr, "[BOOT] the game returned\n");
    return 0;
}

int main(void)
{
    /* Every setenv here, while this is the only thread: a getenv on another thread beside one is not safe. */
    read_config();
    default_env("RECOMP_VBLANK", "1");
    default_env("RECOMP_PB_EXEC", "1");
    default_env("RECOMP_PB_D3D11", "1");
    default_env("RECOMP_USB", "1");
    default_env("RECOMP_HEAP_RECLAIM", "1");
    default_env("RECOMP_AC97_READY", "1");
    default_env("RECOMP_GUEST_CPU", "1");
    default_env("RECOMP_NET_LINK", "0");
    default_env("RECOMP_USB_PADS", "1");
    default_env("RECOMP_APU_MIXDOWN", "fold");      /* centre and rears folded to both sides, effect sends left out */
    default_env("RECOMP_APU_HRTF", "1");            /* the 3D voices' head-related filter, as the game sets it */
    default_env("RECOMP_APU_GAIN", "1.4");          /* the mix now peaks 3.5 dB under full scale: 3 dB of that back */
    return host_posix_run(host_main);
}
