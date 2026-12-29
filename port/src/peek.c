/* PORT_PEEK=addr[:words],...  (hex guest addresses): logs those words when they
 * change, looking every 5 ms, with the time since start. Reads only. */
#include "host.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern ptrdiff_t g_xbox_mem_offset;
enum { MAX_WORDS = 256 };

static DWORD WINAPI peek_thread(LPVOID unused)
{
    static uint32_t va[MAX_WORDS], old[MAX_WORDS];
    static unsigned shown[MAX_WORDS];
    int n = 0, i, first = 1;
    ULONGLONG t0 = GetTickCount64();
    const char *s = getenv("PORT_PEEK");
    (void)unused;
    while (s && *s) {
        char *end;
        uint32_t a = (uint32_t)strtoul(s, &end, 16);
        int words = 1;
        if (end == s)
            break;
        if (*end == ':')
            words = (int)strtoul(end + 1, &end, 10);
        for (i = 0; i < words && n < MAX_WORDS; i++)
            va[n++] = a + 4 * (uint32_t)i;
        s = *end == ',' ? end + 1 : end;
    }
    for (;; Sleep(5), first = 0)
        for (i = 0; i < n; i++) {
            uint32_t v = *(volatile uint32_t *)((uintptr_t)va[i] + g_xbox_mem_offset);
            if ((first || v != old[i]) && shown[i]++ < 200) {
                float f;
                memcpy(&f, &v, 4);
                fprintf(stderr, "[PEEK] %7.2f s  %08X = %08X (%g)\n", (GetTickCount64() - t0) / 1000.0, va[i], v, f);
            }
            old[i] = v;
        }
}

void host_peek_start(void)
{
    HANDLE h;
    if (!getenv("PORT_PEEK"))
        return;
    h = CreateThread(NULL, 0, peek_thread, NULL, 0, NULL);
    if (h)
        CloseHandle(h);
}
