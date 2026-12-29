/* SOFTDRINK 2K28 PS5 - the frame counter drawn over the game (hud.cpp), in the hub's style. */
#ifndef HUD_H
#define HUD_H

#ifdef __cplusplus
extern "C" {
#endif

typedef struct HudInfo {
    int mode;                   /* 0 off, 1 basic (the rate), 2 advanced (the rate, a graph, the picture's details) */
    const char *assets;         /* <app>/hub: the fonts are in fonts/ there */
    unsigned width, height;     /* the picture the game is drawn with */
    unsigned samples;           /* samples a pixel: 1, 2, 4 */
    int aniso;                  /* anisotropic filtering: 1 off, 4, 8, 16 */
    int target_fps;             /* 60, or 30 for the game's own choice */
    const char *effect;         /* what the picture goes through to the TV: "FSR 1", "CRT curved", "" */
} HudInfo;

/* Shows it from the next picture on (mode 0 takes it away). The numbers are the frame meter's (frame_stats.h),
 * which main keeps measuring. After the hub has closed, on the thread that draws. */
void hud_show(const HudInfo *info);

#ifdef __cplusplus
}
#endif
#endif
