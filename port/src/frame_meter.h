#ifndef FRAME_METER_H
#define FRAME_METER_H
#include "d3d8_xbox.h"
/* Call once a picture, last thing before Present. now_ms: a steady clock; busy_ms: how much of the time since the last
 * call the drawing thread was at work; draws: draw calls since the start; w, h: the title's frame (720x480). */
void frame_meter_draw(IDirect3DDevice8 *dev, double now_ms, double busy_ms, unsigned draws, float w, float h);
/* On or off, whatever PORT_FPS_METER says (a launcher's setting). */
void frame_meter_show(int on);
/* Before frame_meter_draw, on hosts that measure it: milliseconds this picture's drawing waited for the GPU. */
void frame_meter_gpu_wait(double ms);
/* A few letters beside it: the picture's lines and samples ("2160P 2X"). Capitals P and X and digits only. */
void frame_meter_note(const char *text);
#include "frame_stats.h"
#endif
