/*
 * SOFTDRINK 2K28 (ESPN NFL 2K5, Xbox) -- Windows bring-up host.
 *
 * Loads the player's own default.xbe, maps it, brings up the emulated devices
 * and calls the lifted entry point. The lifted code only matches the exact
 * executable it came from, so the file's SHA-256 is checked first.
 */
#include "host.h"
#include <dbghelp.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <xbox/xboxrecomp.h>
#include "port_common.h"
#pragma comment(lib, "bcrypt.lib")

#ifndef RECOMP_REG_BLOCK
extern RECOMP_TLS uint32_t g_eax, g_ecx, g_edx, g_esp, g_ebx, g_esi, g_edi;
#endif
extern ptrdiff_t g_xbox_mem_offset;
extern volatile uint32_t g_icall_trace[16];
extern volatile uint32_t g_icall_trace_idx;

void xbe_entry_point(void);
int  host_video_init(void);
void xbox_PinToGuestCore(void);

void host_fatal(const char *message)
{
    fprintf(stderr, "[FATAL] %s\n", message);
    fflush(stderr);
}

static const uint32_t *guest(uint32_t va) { return (const uint32_t *)((uintptr_t)g_xbox_mem_offset + va); }

static void print_context(void *rip)
{
    char buf[sizeof(SYMBOL_INFO) + 256];
    SYMBOL_INFO *sym = (SYMBOL_INFO *)buf;
    DWORD64 disp = 0;
    static const char *const names[] = { "eax", "ecx", "edx", "ebx", "esi", "edi" };
    const uint32_t regs[] = { g_eax, g_ecx, g_edx, g_ebx, g_esi, g_edi };
    int r, w, i, shown = 0;

    memset(buf, 0, sizeof(buf));
    sym->SizeOfStruct = sizeof(SYMBOL_INFO);
    sym->MaxNameLen = 255;
    if (SymFromAddr(GetCurrentProcess(), (DWORD64)(uintptr_t)rip, &disp, sym))
        fprintf(stderr, "  in %s+0x%llX\n", sym->Name, (unsigned long long)disp);
    if (!g_xbox_mem_offset)
        return;
    for (r = 0; r < 6; r++) {
        fprintf(stderr, "  %s 0x%08X", names[r], regs[r]);
        if (regs[r] >= 0x10000u && (uint64_t)regs[r] + 32 <= g_xbox_total_ram)
            for (w = 0; w < 8; w++)
                fprintf(stderr, " %08X", guest(regs[r])[w]);
        fprintf(stderr, "\n");
    }
    if (g_esp >= 0x10000u && (uint64_t)g_esp + 2048 <= g_xbox_total_ram) {
        fprintf(stderr, "  guest esp 0x%08X; code addresses above it (a scan, so some are stale):\n", g_esp);
        for (i = 0; i < 512 && shown < 24; i++) {
            uint32_t v = guest(g_esp)[i];
            if (v > g_xbox_code_lo && v < g_xbox_code_hi) {
                fprintf(stderr, "    [esp+%-4d] 0x%08X\n", i * 4, v);
                shown++;
            }
        }
    }
    fprintf(stderr, "  recent indirect calls:");
    for (i = 0; i < 16; i++)
        fprintf(stderr, " %08X", g_icall_trace[(g_icall_trace_idx + i) & 15]);
    fprintf(stderr, "\n");
}

/* PORT_GUARD_CODE=1: the game's code sections are read-only, and whoever writes
 * there is named. Translated code never runs those bytes, but it does read the
 * jump tables kept among them. Each page is reported once, then released. */
#define CODE_LO 0x00011000u
#define CODE_HI 0x0041F000u   /* the XDK libraries after it keep variables among their code */
static int s_guard;

static void guard_code(void)
{
    DWORD old;
    if (!getenv("PORT_GUARD_CODE"))
        return;
    s_guard = VirtualProtect((void *)guest(CODE_LO), CODE_HI - CODE_LO, PAGE_READONLY, &old) != 0;
    fprintf(stderr, "[GUARD] code sections %s\n", s_guard ? "read-only" : "could not be protected");
}

static void print_host_stack(PCONTEXT from)
{
    CONTEXT c = *from;
    int n;
    fprintf(stderr, "  host stack:");
    for (n = 0; n < 24 && c.Rip; n++) {
        char buf[sizeof(SYMBOL_INFO) + 128];
        SYMBOL_INFO *s = (SYMBOL_INFO *)buf;
        DWORD64 disp = 0, base, est;
        void *hd;
        PRUNTIME_FUNCTION f = RtlLookupFunctionEntry(c.Rip, &base, NULL);
        memset(buf, 0, sizeof(buf));
        s->SizeOfStruct = sizeof(SYMBOL_INFO);
        s->MaxNameLen = 127;
        if (SymFromAddr(GetCurrentProcess(), c.Rip, &disp, s))
            fprintf(stderr, " %s", s->Name);
        else
            fprintf(stderr, " %llX", (unsigned long long)c.Rip);
        if (f) {
            RtlVirtualUnwind(UNW_FLAG_NHANDLER, base, c.Rip, f, &c, &hd, &est, NULL);
        } else {
            c.Rip = *(DWORD64 *)c.Rsp;
            c.Rsp += 8;
        }
    }
    fprintf(stderr, "\n");
}

/* The chain of game functions that led here. */
void host_stack_here(void)
{
    CONTEXT c;
    RtlCaptureContext(&c);
    print_host_stack(&c);
}

/* PORT_DUMP_RAM=file: the guest's whole memory as it was at the crash, for reading afterwards. Local only: it holds game data. */
static void dump_ram(void);
void port_dump_ram_now(void) { dump_ram(); }
static void dump_ram(void)
{
    const char *path = getenv("PORT_DUMP_RAM");
    static unsigned char page[0x10000];
    uint32_t va, i;
    FILE *f = path ? fopen(path, "wb") : NULL;
    if (!f)
        return;
    for (va = 0; va < g_xbox_total_ram; va += sizeof(page)) {
        SIZE_T got = 0;
        if (!ReadProcessMemory(GetCurrentProcess(), guest(va), page, sizeof(page), &got)) {
            memset(page, 0, sizeof(page));
            for (i = 0; i < sizeof(page); i += 0x1000)
                ReadProcessMemory(GetCurrentProcess(), guest(va + i), page + i, 0x1000, &got);
        }
        fwrite(page, 1, sizeof(page), f);
    }
    fclose(f);
    fprintf(stderr, "[CRASH] memory written to %s\n", path);
}

static LONG CALLBACK on_fault(PEXCEPTION_POINTERS ep)
{
    static volatile LONG reported;
    DWORD code = ep->ExceptionRecord->ExceptionCode;

    if (code == EXCEPTION_ACCESS_VIOLATION) {
        uintptr_t addr = ep->ExceptionRecord->ExceptionInformation[1];
        uint32_t va = (uint32_t)(addr - (uintptr_t)g_xbox_mem_offset);
        int wr = ep->ExceptionRecord->ExceptionInformation[0] != 0;

        if (s_guard && wr && va >= CODE_LO && va < CODE_HI) {
            static volatile LONG told;
            DWORD old;
            VirtualProtect((void *)((uintptr_t)guest(va) & ~(uintptr_t)0xFFF), 0x1000, PAGE_READWRITE, &old);
            if (InterlockedIncrement(&told) <= 12) {
                fprintf(stderr, "[GUARD] write to code at 0x%08X, thread %lu, eax %08X ecx %08X edx %08X ebx %08X"
                                " esi %08X edi %08X esp %08X\n", va, GetCurrentThreadId(),
                        g_eax, g_ecx, g_edx, g_ebx, g_esi, g_edi, g_esp);
                print_host_stack(ep->ContextRecord);
                fflush(stderr);
            }
            return EXCEPTION_CONTINUE_EXECUTION;
        }
        /* Device registers are left unmapped on purpose; the fault is how the
         * guest's access reaches the device model. */
        if (port_device_fault(ep->ContextRecord, addr, va, wr))
            return EXCEPTION_CONTINUE_EXECUTION;
        if (InterlockedIncrement(&reported) > 3)
            return EXCEPTION_CONTINUE_SEARCH;
        fprintf(stderr, "[CRASH] access violation (%s) at guest 0x%08X, host RIP 0x%llX, thread %lu\n",
                wr ? "write" : "read", va, (unsigned long long)ep->ContextRecord->Rip, GetCurrentThreadId());
    } else if (code == EXCEPTION_STACK_OVERFLOW || code == EXCEPTION_ILLEGAL_INSTRUCTION
               || code == EXCEPTION_INT_DIVIDE_BY_ZERO) {
        if (InterlockedIncrement(&reported) > 3)
            return EXCEPTION_CONTINUE_SEARCH;
        fprintf(stderr, "[CRASH] exception 0x%08lX, host RIP 0x%llX\n", code,
                (unsigned long long)ep->ContextRecord->Rip);
    } else {
        return EXCEPTION_CONTINUE_SEARCH;
    }
    print_host_stack(ep->ContextRecord);
    print_context((void *)ep->ContextRecord->Rip);
    dump_ram();
    fflush(stderr);
    Sleep(700);     /* the log's writer thread gets it out before the process ends */
    return EXCEPTION_CONTINUE_SEARCH;
}

#pragma comment(lib, "winmm.lib")
static void default_env(const char *name, const char *value)
{
    if (!getenv(name))
        _putenv_s(name, value);
}

/* Sound and picture are set up on a thread of their own, which then stays (it
 * owns their COM apartment). Windows raises a thread's priority to 24 at some
 * points of that work, and the raise ends only when the thread next waits. The
 * game's main thread goes on to spin until the GPU's interrupt, delivered on
 * the same core at priority 15: one start in four stopped there. */
static HANDLE s_devices_up;
static DWORD WINAPI devices_thread(LPVOID unused)
{
    (void)unused;
    port_sound_init();
    if (!host_video_init())
        fprintf(stderr, "[BOOT] no video output\n");
    SetEvent(s_devices_up);
    port_hold_frame_rate();
    return 0;
}

static void start_devices(void)
{
    HANDLE th;
    s_devices_up = CreateEventW(NULL, TRUE, FALSE, NULL);
    th = CreateThread(NULL, 0, devices_thread, NULL, 0, NULL);
    if (!th) {
        host_fatal("could not start the sound and picture thread");
        exit(1);
    }
    CloseHandle(th);
    WaitForSingleObject(s_devices_up, INFINITE);
}

int main(int argc, char **argv)
{
    const char *dir = argc > 1 ? argv[1] : "..\\disc-modded";
    const char *save = argc > 2 ? argv[2] : "save";
    char path[MAX_PATH];
    void *xbe;
    size_t size = 0;

    {
        extern void host_log_start(void);
        host_log_start();
    }
    setvbuf(stdout, NULL, _IOFBF, 1 << 16);
    setvbuf(stderr, NULL, _IOFBF, 1 << 16);
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);  /* real pixels */
    default_env("RECOMP_VBLANK", "1");
    default_env("RECOMP_PB_EXEC", "1");
    default_env("RECOMP_PB_D3D11", "1");
    default_env("RECOMP_USB", "1");
    default_env("RECOMP_HEAP_RECLAIM", "1");
    default_env("RECOMP_AC97_READY", "1");
    default_env("RECOMP_GUEST_CPU", "1");
    default_env("RECOMP_NET_LINK", "0");
    {   /* the audio code's section counter (sub_003CB1C0, sub_003CB1F0) */
        extern void xbox_GuestCpuSetSection(uint32_t counter_va);
        xbox_GuestCpuSetSection(0x00AF5888u);
    }
    {   /* 1 ms sleeps, as on the console; Windows' default is 15.6 */
        __declspec(dllimport) unsigned __stdcall timeBeginPeriod(unsigned);
        timeBeginPeriod(1);
    }

    SymSetOptions(SYMOPT_DEFERRED_LOADS | SYMOPT_UNDNAME);
    SymInitialize(GetCurrentProcess(), NULL, TRUE);
    AddVectoredExceptionHandler(1, on_fault);

    snprintf(path, sizeof(path), "%s\\default.xbe", dir);
    xbe = port_load_file(path, &size);
    if (!xbe) {
        host_fatal("cannot read default.xbe from the game folder");
        return 1;
    }
    if (!port_supported_xbe(xbe, size)) {
        host_fatal("this default.xbe is not the build this program was made from");
        return 1;
    }

    /* The Full edition starts only when the kernel reports 128 MB. */
    xbox_SetTotalRam(XBOX_DEVKIT_RAM);
    if (!xbox_MemoryLayoutInit(xbe, size)) {
        host_fatal("could not set up guest memory");
        return 1;
    }
    g_xbox_mem_offset = xbox_GetMemoryOffset();
    {
        extern void host_input_start(void);
        host_input_start();
    }
    start_devices();
    port_boot(dir, save);
    guard_code();
    host_threads_start();
    {
        extern void host_peek_start(void);
        host_peek_start();
    }
    fflush(stderr);
    xbox_PinToGuestCore();
    xbe_entry_point();
    fprintf(stderr, "[BOOT] the entry point returned, eax 0x%08X\n", g_eax);
    fflush(stderr);
    return 0;
}
