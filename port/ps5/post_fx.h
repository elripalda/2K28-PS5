/* SOFTDRINK 2K28 PS5 - what happens to the game's picture on its way to the TV (post_fx.c). */
#ifndef POST_FX_H
#define POST_FX_H
#ifdef __cplusplus
extern "C" {
#endif

/* The player's choices, to the Vulkan device's presentation effects (d3d8_vk_set_post). After the picture's size is
 * set, on the thread that draws, between frames.
 *   upscale  0 the plain (bilinear) scale, 1 AMD FSR 1 when the picture is smaller than the TV's
 *   sharp    0 off, 1 low, 2 medium, 3 high (FSR 1's sharpening pass, RCAS, on its own or after the upscale)
 *   crt      0 off, 1 a flat tube, 2 a curved one
 * Returns a few words for the frame counter: what the picture goes through ("FSR 1", "CRT", "Sharpened", ""). */
const char *post_fx_apply(int upscale, int sharp, int crt);

#ifdef __cplusplus
}
#endif
#endif
