/* SOFTDRINK 2K28 PS5 - the hub, as the program's start-up sees it (hub_host.cpp). */
#ifndef HUB_HOST_H
#define HUB_HOST_H

#ifdef __cplusplus
extern "C" {
#endif

typedef struct HubPaths {
    const char *assets;       /* <app>/hub: logo.png, hero.jpg, buttons/, fonts/ */
    const char *game;         /* GameData: the game's files */
    const char *save;         /* the save folder (UserData and TitleData in it) */
    const char *home;         /* backups go in SaveBackups here */
    const char *config;       /* settings.cfg */
    const char *iso_places;   /* folders an ISO is looked for in, ':' between them */
    const char *save_places;  /* folders saves to import are looked for in */
    const char *version;      /* "0.5" */
} HubPaths;

/* Shows the hub and returns when the player presses START GAME. The Direct3D device exists; call it on the thread
 * that made the device, before the game draws. Returns at once when there is no screen to draw on. */
void hub_run(const HubPaths *paths);

/* The first controller, as softdrink::hub::Button bits: up 1, down 2, left 4, right 8, cross 16, circle 32,
 * square 64, triangle 128, L1 256, R1 512, options 1024, R3 2048. The left stick counts as the d-pad.
 * (host_ps5.c on the console, host_linux.c for tests) */
unsigned ps5_hub_pad(void);

#ifdef __cplusplus
}
#endif
#endif
