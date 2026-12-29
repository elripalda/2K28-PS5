/* What the Windows and PS5 programs share (port_common.c). */
#ifndef PORT_COMMON_H
#define PORT_COMMON_H
#include <stddef.h>
#include <stdint.h>
void *port_load_file(const char *path, size_t *size);
int   port_supported_xbe(const void *data, size_t size);          /* the build this program was made from? */
void  port_sound_init(void);
int   port_device_fault(void *ctx, uintptr_t addr, uint32_t va, int is_write);  /* a device register: handled? */
void  port_boot(const char *game_dir, const char *save_dir);      /* everything between memory and the entry point */
void  port_hold_frame_rate(void);                                 /* never returns */
void  port_set_fps(int fps);                                      /* 30 = the game's own choice; before the hold starts */
#endif
