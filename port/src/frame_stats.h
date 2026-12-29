#ifndef FRAME_STATS_H
#define FRAME_STATS_H
#ifdef __cplusplus
extern "C" {
#endif
/* What frame_meter_draw measured, for a host that draws a counter of its own (the PS5's, port/ps5/hub): pictures a
 * second and milliseconds a picture over the last half second, the longest of the last two seconds, the rate of the
 * slowest one in a hundred, the drawing thread's busy milliseconds, its wait for the GPU, draw calls. */
typedef struct FrameMeterStats {
    float fps, ms, worst_ms, low_fps, work_ms, gpu_ms;
    unsigned draws, frames;
    int have_gpu;
} FrameMeterStats;
void frame_meter_stats(FrameMeterStats *out);
/* The last n pictures' milliseconds, the newest last. Returns how many it wrote. */
unsigned frame_meter_history(float *ms, unsigned n);
#ifdef __cplusplus
}
#endif
#endif
