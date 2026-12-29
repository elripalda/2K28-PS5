/* host.h -- what the host-side files need from Windows, or from what stands in for it. */
#ifndef PORT_HOST_H
#define PORT_HOST_H
#include <stdint.h>
#if defined(_WIN32)
#include <windows.h>
#define HOST_TLS        __declspec(thread)
#define HOST_PC(ctx)    ((uint64_t)((PCONTEXT)(ctx))->Rip)
#define HOST_VIEW(p)    (p)
#else
#include "win32_compat.h"
#include "mmio_trap.h"
#define HOST_TLS        __thread
#define HOST_PC(ctx)    ((uint64_t)mmio_trap_pc(ctx))
/* Pages are 16 KB there: closing a device page closes its neighbours, and a copy from one goes through the open view. */
#define HOST_VIEW(p)    mmio_trap_view(p)
#endif
void host_fatal(const char *message);
#endif
