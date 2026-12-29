/*
 * The window and Direct3D 11 device the push-buffer translator draws through.
 * The game's Direct3D is part of its own executable, so it never asks the
 * runtime for a device; the host makes one.
 *
 * PORT_SHOT=<folder> saves a BMP of the back buffer every PORT_SHOT_EVERY
 * frames (default 120).
 */
#include "frame_meter.h"
#include "host.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "d3d8_xbox.h"
#include "d3d8_present.h"
#include "nv2a_pgraph_d3d11.h"

/* The console's frame is 720x480 with a 16:9 picture squeezed into it (the mod
 * draws it that way). It is rendered on a 16:9 canvas of at least the asked-for
 * number of lines and shown at 16:9 in a window of any size.
 *
 * PORT_RES=1080|1440|2160 is that number of lines (default 1440). Rendering
 * goes in whole steps of 480 lines, so 1080 renders 1440 lines and 2160
 * renders 2400, and the picture is scaled down to the window.
 *
 * The window is as high as PORT_RES when the screen has room, and full screen
 * otherwise or with PORT_FULLSCREEN=1; F11 or Alt+Enter switches. Test runs
 * (PORT_SHOT set) keep a 1280x720 window. */
#define W 720
#define H 480
#define WINDOW_W 1280
#define WINDOW_H 720
static HWND s_window;
static HANDLE s_ready_event;

void host_input_message(UINT m, WPARAM w, LPARAM l);

static int port_lines(void)
{
    const char *e = getenv("PORT_RES");
    return e && atoi(e) >= H ? atoi(e) : 1440;
}

static void set_fullscreen(HWND h, int on)
{
    static WINDOWPLACEMENT before = { sizeof(before) };
    static int is_on;
    MONITORINFO mi = { sizeof(mi) };
    if (on == is_on || !GetMonitorInfoW(MonitorFromWindow(h, MONITOR_DEFAULTTONEAREST), &mi))
        return;
    is_on = on;
    if (on) {
        GetWindowPlacement(h, &before);
        SetWindowLongPtrW(h, GWL_STYLE, WS_POPUP | WS_VISIBLE);
        SetWindowPos(h, HWND_TOP, mi.rcMonitor.left, mi.rcMonitor.top, mi.rcMonitor.right - mi.rcMonitor.left,
                     mi.rcMonitor.bottom - mi.rcMonitor.top, SWP_FRAMECHANGED | SWP_NOOWNERZORDER);
    } else {
        SetWindowLongPtrW(h, GWL_STYLE, WS_OVERLAPPEDWINDOW | WS_VISIBLE);
        SetWindowPlacement(h, &before);
        SetWindowPos(h, NULL, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED);
    }
}

static LRESULT CALLBACK wndproc(HWND h, UINT m, WPARAM w, LPARAM l)
{
    if ((m == WM_KEYDOWN && w == VK_F11) || (m == WM_SYSKEYDOWN && w == VK_RETURN)) {
        if (!(l & (1 << 30)))
            set_fullscreen(h, GetWindowLongPtrW(h, GWL_STYLE) & WS_CAPTION ? 1 : 0);
        return 0;
    }
    if (m == WM_SYSCHAR && w == VK_RETURN)
        return 0;
    host_input_message(m, w, l);
    if (m == WM_CLOSE) {
        fprintf(stderr, "[VIDEO] window closed by the user\n");
        fflush(stderr);
        TerminateProcess(GetCurrentProcess(), 0);
    }
    if (m == WM_ERASEBKGND)
        return 1;
    return DefWindowProcW(h, m, w, l);
}

/* A window belongs to the thread that made it, so it gets one that only pumps. */
static DWORD WINAPI window_thread(LPVOID unused)
{
    WNDCLASSW wc;
    RECT r = { 0, 0, WINDOW_W, WINDOW_H };
    MSG msg;
    int full = 0;
    (void)unused;
    memset(&wc, 0, sizeof(wc));
    wc.lpfnWndProc = wndproc;
    wc.hInstance = GetModuleHandleW(NULL);
    wc.hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW);
    wc.lpszClassName = L"Nfl2k28Recomp";
    RegisterClassW(&wc);
    if (!getenv("PORT_SHOT")) {
        const char *f = getenv("PORT_FULLSCREEN");
        MONITORINFO mi = { sizeof(mi) };
        POINT zero = { 0, 0 };
        r.bottom = port_lines();
        r.right = r.bottom * 16 / 9;
        full = f && *f == '1';
        if (GetMonitorInfoW(MonitorFromPoint(zero, MONITOR_DEFAULTTOPRIMARY), &mi)) {
            RECT o = r;
            AdjustWindowRect(&o, WS_OVERLAPPEDWINDOW, FALSE);
            if (o.right - o.left > mi.rcWork.right - mi.rcWork.left || o.bottom - o.top > mi.rcWork.bottom - mi.rcWork.top) {
                full = full || !f;
                /* the largest 16:9 picture that fits, in steps of 72 lines */
                do {
                    r.bottom -= r.bottom % 72 ? r.bottom % 72 : 72;
                    r.right = r.bottom * 16 / 9;
                    o.left = o.top = 0;
                    o.right = r.right;
                    o.bottom = r.bottom;
                    AdjustWindowRect(&o, WS_OVERLAPPEDWINDOW, FALSE);
                } while (r.bottom > 360 && (o.right - o.left > mi.rcWork.right - mi.rcWork.left
                                            || o.bottom - o.top > mi.rcWork.bottom - mi.rcWork.top));
            }
        }
    }
    AdjustWindowRect(&r, WS_OVERLAPPEDWINDOW, FALSE);
    s_window = CreateWindowExW(0, wc.lpszClassName,
                               getenv("PORT_SHOT") ? L"TEST RUN (automated) - not for playing" : L"SOFTDRINK 2K28", WS_OVERLAPPEDWINDOW,
                               CW_USEDEFAULT, CW_USEDEFAULT, r.right - r.left, r.bottom - r.top,
                               NULL, NULL, wc.hInstance, NULL);
    if (s_window) {
        ShowWindow(s_window, getenv("PORT_SHOT") ? SW_SHOWNOACTIVATE : SW_SHOW);
        set_fullscreen(s_window, full);
    }
    SetEvent(s_ready_event);
    while (s_window && GetMessageW(&msg, NULL, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    return 0;
}

static unsigned s_scale;           /* internal resolution over 480 lines */

/* The picture as shown: 1280x720, or with PORT_SHOT_FULL=1 as rendered. */
static void save_shot(IDirect3DDevice8 *dev, unsigned frame)
{
    const char *dir = getenv("PORT_SHOT"), *full = getenv("PORT_SHOT_FULL");
    IDirect3DSurface8 *surf = NULL;
    D3DLOCKED_RECT lr;
    char path[MAX_PATH];
    uint8_t hdr[54] = { 'B', 'M' };
    const unsigned tw = d3d8_canvas_width(W, H, s_scale, 16, 9), th = H * s_scale;
    const unsigned w = full && *full == '1' ? tw & ~3u : WINDOW_W, h = full && *full == '1' ? th : WINDOW_H;
    uint32_t size = 54 + w * 3 * h;
    static uint8_t row[8192 * 3];
    FILE *f;
    unsigned x, y;
    if (!dir || w > 8192 || FAILED(dev->lpVtbl->GetBackBuffer(dev, 0, 0, &surf)) || !surf)
        return;
    memset(&lr, 0, sizeof(lr));
    if (FAILED(surf->lpVtbl->LockRect(surf, &lr, NULL, 0)) || !lr.pBits)
        return;
    snprintf(path, sizeof(path), "%s\\frame-%06u.bmp", dir, frame);
    if ((unsigned)lr.Pitch >= tw * 4 && (f = fopen(path, "wb")) != NULL) {
        memcpy(hdr + 2, &size, 4);
        hdr[10] = 54; hdr[14] = 40; hdr[26] = 1; hdr[28] = 24;
        memcpy(hdr + 18, &w, 4);
        memcpy(hdr + 22, &h, 4);
        fwrite(hdr, 1, 54, f);
        for (y = h; y-- > 0; ) {
            const uint8_t *src = (const uint8_t *)lr.pBits + (size_t)(y * th / h) * lr.Pitch;
            for (x = 0; x < w; x++) {
                const uint8_t *p = src + (size_t)(x * tw / w) * 4;
                row[x * 3] = p[2]; row[x * 3 + 1] = p[1]; row[x * 3 + 2] = p[0];
            }
            fwrite(row, 3, w, f);
        }
        fclose(f);
    }
    surf->lpVtbl->UnlockRect(surf);
}

volatile int g_port_diag;        /* a number while a burst runs: which of its pictures */
static void frame_end(void)
{
    static unsigned frame, every;
    static ULONGLONG last;
    PgraphD3D11Stats st;
    IDirect3DDevice8 *dev = xbox_GetD3DDevice();
    if (!dev)
        return;
    if (!every) {
        const char *e = getenv("PORT_SHOT_EVERY");
        every = e && atoi(e) > 0 ? (unsigned)atoi(e) : 120;
    }
    {
        extern double xbox_Nv2aBusyMs(void);
        static LARGE_INTEGER hz;
        LARGE_INTEGER t;
        if (!hz.QuadPart)
            QueryPerformanceFrequency(&hz);
        QueryPerformanceCounter(&t);
        pgraph_d3d11_get_stats(&st);
        frame_meter_draw(dev, (double)t.QuadPart * 1000.0 / (double)hz.QuadPart, xbox_Nv2aBusyMs(), st.draw_calls,
                         (float)W, (float)H);
    }
    {
        /* A file named "burst" in the PORT_SHOT folder: the next 16 pictures are all saved (to look at flicker). */
        static unsigned burst;
        const char *dir = getenv("PORT_SHOT");
        if (dir && !burst && frame % 8 == 0) {
            char f[MAX_PATH];
            snprintf(f, sizeof f, "%s\\burst", dir);
            if (DeleteFileA(f)) {
                extern void nv2a_pb_request_dump_frames(unsigned n);
                extern void port_dump_ram_now(void);
                burst = 16;
                nv2a_pb_request_dump_frames(getenv("PORT_BURST_BATCHES") ? 3 : 0);
                port_dump_ram_now();            /* PORT_DUMP_RAM names the file */
            }
        }
        g_port_diag = burst ? (int)(17 - burst) : 0;
        if (burst) {
            burst--;
            save_shot(dev, frame);
        } else if (frame % every == 0)
            save_shot(dev, frame);
    }
    dev->lpVtbl->Present(dev, NULL, NULL, NULL, NULL);
    frame++;
    if (GetTickCount64() - last > 2000) {
        last = GetTickCount64();
        pgraph_d3d11_get_stats(&st);
        fprintf(stderr, "[VIDEO] frames %u draws %u vertices %u methods %u ignored %u clears %u\n",
                st.frames, st.draw_calls, st.vertices_submitted, st.methods_handled, st.methods_ignored, st.clears);
        fflush(stderr);
    }
}

int host_video_init(void)
{
    IDirect3D8 *d3d;
    IDirect3DDevice8 *dev = NULL;
    D3DPRESENT_PARAMETERS pp;
    HANDLE th;

    s_ready_event = CreateEventW(NULL, TRUE, FALSE, NULL);
    th = CreateThread(NULL, 0, window_thread, NULL, 0, NULL);
    if (!th)
        return 0;
    CloseHandle(th);
    WaitForSingleObject(s_ready_event, INFINITE);
    if (!s_window || !(d3d = xbox_Direct3DCreate8(0)))
        return 0;
    {
        int lines = port_lines();
        d3d8_present_enable_scaling(1);
        d3d8_present_set_canvas_aspect(16, 9);
        d3d8_present_set_aspect(1, 16, 9);
        d3d8_present_set_linear_filter(1);
        s_scale = (unsigned)((lines + H - 1) / H);
        if (s_scale > 6)
            s_scale = 6;
        d3d8_present_set_render_scale(s_scale);
    }
    memset(&pp, 0, sizeof(pp));
    pp.BackBufferWidth = W;
    pp.BackBufferHeight = H;
    pp.BackBufferFormat = D3DFMT_A8R8G8B8;
    pp.BackBufferCount = 1;
    pp.SwapEffect = D3DSWAPEFFECT_DISCARD;
    pp.hDeviceWindow = s_window;
    pp.Windowed = TRUE;
    if (FAILED(d3d->lpVtbl->CreateDevice(d3d, 0, 1, s_window, 0x40, &pp, &dev)) || !dev)
        return 0;
    pgraph_d3d11_init();
    pgraph_d3d11_set_frame_end_callback(frame_end);
    return 1;
}
