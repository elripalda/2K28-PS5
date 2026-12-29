/* The log goes through memory to a writer thread of its own. A log line written
 * straight to disk can take a long time, and the thread that writes it may be
 * the one that delivers the console's interrupts. */
#include "host.h"
#include <fcntl.h>
#include <io.h>
#include <stdio.h>
#include <stdlib.h>

static HANDLE s_from, s_file, s_idle;

static DWORD WINAPI writer(LPVOID unused)
{
    static char buf[1 << 16];
    DWORD n, done;
    (void)unused;
    while (ReadFile(s_from, buf, sizeof(buf), &n, NULL) && n)
        WriteFile(s_file, buf, n, &done, NULL);
    SetEvent(s_idle);
    return 0;
}

/* Close the pipe and wait until everything in it is in the file. */
static void finish(void)
{
    fflush(stderr);
    _close(_fileno(stderr));
    WaitForSingleObject(s_idle, 2000);
}

void host_log_start(void)
{
    HANDLE to, old = GetStdHandle(STD_ERROR_HANDLE), th;
    int fd;
    if (GetFileType(old) != FILE_TYPE_DISK
            || !DuplicateHandle(GetCurrentProcess(), old, GetCurrentProcess(), &s_file, 0, FALSE, DUPLICATE_SAME_ACCESS)
            || !CreatePipe(&s_from, &to, NULL, 8 << 20))
        return;
    s_idle = CreateEventW(NULL, TRUE, FALSE, NULL);
    fd = _open_osfhandle((intptr_t)to, _O_BINARY);
    if (fd < 0 || _dup2(fd, _fileno(stderr)) != 0)
        return;
    _close(fd);
    th = CreateThread(NULL, 0, writer, NULL, 0, NULL);
    if (th)
        CloseHandle(th);
    atexit(finish);
}
