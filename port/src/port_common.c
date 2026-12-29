/* The steps the Windows program (main.c) and the PS5 one (port/ps5/main_ps5.c) share. No host calls beyond C's. */
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <xbox/xboxrecomp.h>
#include "port_common.h"

/* SOFTDRINK 2K28 Full (128 MB), the build in REPORT.md. */
static const char XBE_SHA256[] = "d6a89dca55845830328c42f65f59e74b17459321a270eb4a352c6c7a49430030";
#define D3D_DEVICE_PTR_VA 0x004409A8u   /* D3D8's g_pDevice; Put at +0x2C, GetPtr at +0x30 */

extern ptrdiff_t g_xbox_mem_offset;
#ifndef RECOMP_REG_BLOCK
extern RECOMP_TLS uint32_t g_esp;
#endif
struct MCPXAPUState;
extern struct MCPXAPUState *g_apu_state;
struct MCPXAPUState *mcpx_apu_init_standalone(unsigned char *ram_ptr);
bool apu_hook_handle_mmio(void *ctx, uintptr_t fault_addr, uint32_t va, int is_write);
void xbox_OhciInit(void);
int  xbox_OhciOwnsAddress(uint32_t va);
int  xbox_OhciHandleMmio(void *ctx, uint32_t va);
void ac97_bm_init(ptrdiff_t off);
int  ac97_bm_owns_address(uint32_t va);
int  ac97_bm_handle_mmio(void *ctx, uint32_t va);
void nv2a_regs_init(ptrdiff_t off);
int  nv2a_regs_owns_address(uint32_t va);
int  nv2a_regs_handle_mmio(void *ctx, uint32_t va);
void xbox_path_init(const char *game_dir, const char *save_dir);
int  recomp_dispatch_init(void);

void *port_load_file(const char *path, size_t *size)
{
    FILE *f = fopen(path, "rb");
    void *p = NULL;
    long n;
    if (!f)
        return NULL;
    fseek(f, 0, SEEK_END);
    n = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (n > 0 && (p = malloc((size_t)n)) != NULL && fread(p, 1, (size_t)n, f) != (size_t)n) {
        free(p);
        p = NULL;
    }
    fclose(f);
    *size = n > 0 ? (size_t)n : 0;
    return p;
}

/* ---- SHA-256 (FIPS 180-4) ---- */
static uint32_t ror(uint32_t v, int n) { return v >> n | v << (32 - n); }
static void sha_block(uint32_t h[8], const uint8_t *p)
{
    static const uint32_t k[64] = {
        0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,
        0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
        0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,
        0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
        0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,
        0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2 };
    uint32_t w[64], v[8];
    int i;
    for (i = 0; i < 16; i++)
        w[i] = (uint32_t)p[i * 4] << 24 | (uint32_t)p[i * 4 + 1] << 16 | (uint32_t)p[i * 4 + 2] << 8 | p[i * 4 + 3];
    for (; i < 64; i++)
        w[i] = w[i - 16] + (ror(w[i - 15], 7) ^ ror(w[i - 15], 18) ^ w[i - 15] >> 3) + w[i - 7]
             + (ror(w[i - 2], 17) ^ ror(w[i - 2], 19) ^ w[i - 2] >> 10);
    memcpy(v, h, sizeof v);
    for (i = 0; i < 64; i++) {
        uint32_t a = v[7] + (ror(v[4], 6) ^ ror(v[4], 11) ^ ror(v[4], 25)) + ((v[4] & v[5]) ^ (~v[4] & v[6])) + k[i] + w[i];
        uint32_t b = (ror(v[0], 2) ^ ror(v[0], 13) ^ ror(v[0], 22)) + ((v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]));
        memmove(v + 1, v, 7 * sizeof v[0]);
        v[4] += a;
        v[0] = a + b;
    }
    for (i = 0; i < 8; i++)
        h[i] += v[i];
}

int port_supported_xbe(const void *data, size_t size)
{
    uint32_t h[8] = { 0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19 };
    const uint8_t *p = (const uint8_t *)data;
    uint8_t end[128];
    size_t at, left;
    char hex[65];
    int i;
    for (at = 0; at + 64 <= size; at += 64)
        sha_block(h, p + at);
    left = size - at;
    memset(end, 0, sizeof end);
    memcpy(end, p + at, left);
    end[left] = 0x80;
    {
        size_t n = left < 56 ? 64 : 128;
        for (i = 0; i < 8; i++)
            end[n - 1 - i] = (uint8_t)((uint64_t)size * 8 >> (8 * i));
        for (at = 0; at < n; at += 64)
            sha_block(h, end + at);
    }
    for (i = 0; i < 8; i++)
        snprintf(hex + i * 8, 9, "%08x", (unsigned)h[i]);
    fprintf(stderr, "[BOOT] default.xbe SHA-256 %s\n", hex);
    return strcmp(hex, XBE_SHA256) == 0;
}

void port_sound_init(void)
{
    g_apu_state = mcpx_apu_init_standalone((unsigned char *)g_xbox_mem_offset);
}

/* Device registers are left unmapped on purpose; the fault is how the guest's access reaches the device model. */
int port_device_fault(void *ctx, uintptr_t addr, uint32_t va, int is_write)
{
    if (g_apu_state && va >= 0xFE800000u && va < 0xFE880000u && apu_hook_handle_mmio(ctx, addr, va, is_write))
        return 1;
    return (xbox_OhciOwnsAddress(va) && xbox_OhciHandleMmio(ctx, va))
        || (ac97_bm_owns_address(va) && ac97_bm_handle_mmio(ctx, va))
        || (nv2a_regs_owns_address(va) && nv2a_regs_handle_mmio(ctx, va));
}

void port_boot(const char *game_dir, const char *save_dir)
{
    xbox_OhciInit();
    ac97_bm_init(g_xbox_mem_offset);
    nv2a_regs_init(g_xbox_mem_offset);
    xbox_Nv2aMirrorFence(D3D_DEVICE_PTR_VA, 0x2Cu, 0x30u);

    xbox_kernel_init();
    xbox_path_init(game_dir, save_dir);
    xbox_kernel_bridge_init();
    g_esp = XBOX_STACK_TOP;
    if (!recomp_dispatch_init())
        fprintf(stderr, "[BOOT] flat dispatch unavailable\n");
    xbox_WatchdogStart();
    fprintf(stderr, "[BOOT] calling the entry point, esp 0x%08X\n", g_esp);
}

/* The game picks its own picture rate by scene: one picture per refresh in menus and some of play, one per two refreshes
 * (30 a second) in the pre-game show, cut scenes and replays, which is what the Xbox could manage. sub_00027880 stores
 * that count at 0xA6A9AC and the frame loop (0x28DE0) waits for that many vertical blanks; the time step comes from the
 * same count (0x74680), so holding it at 1 gives 60 pictures a second at the right speed. PORT_FPS=30 leaves the game's
 * choice alone. Only when the code at 0x27880 is the setter this was read from. */
static int s_fps;                   /* 0: PORT_FPS decides */
void port_set_fps(int fps) { s_fps = fps; }

void port_hold_frame_rate(void)
{
    static const unsigned char setter[7] = { 0x89, 0x0D, 0xAC, 0xA9, 0xA6, 0x00, 0xC3 };
    const char *e = getenv("PORT_FPS");
    volatile LONG *every = (volatile LONG *)((uintptr_t)0xA6A9AC + g_xbox_mem_offset);
    if (s_fps ? s_fps == 30 : (e && atoi(e) == 30))
        for (;;)
            Sleep(60000);
    for (;;) {
        Sleep(2);
        if (*every > 1 && memcmp((void *)((uintptr_t)0x27880 + g_xbox_mem_offset), setter, 7) == 0)
            InterlockedCompareExchange(every, 1, 2);
    }
}
