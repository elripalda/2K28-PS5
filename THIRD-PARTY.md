# What SOFTDRINK 2K28-PS5 (NFL 2K28 for PS5) is built with

This project's own code (`port/`, `analysis/scripts/`, the hub, the tools) is under the MIT License: see [LICENSE](LICENSE). Everything below is other people's work, used under its own licence. The licence texts are in `port/ps5/licenses`, and the same folder ships inside the app as `PPSA92028/licenses`.

The PS5 app links GPL-3.0-or-later start-up code and LGPL-2.1-or-later hardware code (the first two rows), so **the app as a whole is shared under GPL-3.0-or-later**, with this source. None of these licences cover the game or the mod, and no part of either is in this project.

## Linked into the app

| What | Whose | Used for | Licence | Text |
|---|---|---|---|---|
| ps5-native-app-boilerplate | BlackBearReloaded | The app's start-up code and C++ allocation runtime (linked into `eboot.bin`), and the generator of `sce_module/libc.prx` | GPL-3.0-or-later | `GPL-3.0-or-later.txt` |
| MCPX APU core and NV2A register definitions, from [xemu](https://github.com/xemu-project/xemu) | espes, Jannik Vogel, Matt Borgerson | The Xbox sound chip and graphics chip registers, inside xboxrecomp | LGPL-2.1-or-later | `LGPL-2.1.txt`, `xboxrecomp-NOTICE.txt` |
| [xboxrecomp](https://github.com/sp00nznet/xboxrecomp) | sp00nz | The static recompiler and the runtime the game runs on | MIT | `xboxrecomp-LICENSE.txt` |
| [DefJamFFNY-recomp](https://github.com/vyanhursky/DefJamFFNY-recomp) and its PS5 port | Vlad Yanhursky, elripalda | The Vulkan Direct3D 8 device, the PS5 host pieces, the shader compiler wrapper | MIT | `DefJamFFNY-recomp-LICENSE.txt` |
| RADV, from [PS5_Mesa](https://github.com/mihawk-99/PS5_Mesa) | the Mesa authors, mihawk-99 | The Vulkan driver | Mesa's licences (MIT for the most part) | `Mesa-license.rst` |
| [SDL3](https://github.com/libsdl-org/SDL) | Sam Lantinga and contributors | Controllers and sound | zlib | `SDL3-LICENSE.txt` |
| [glslang](https://github.com/KhronosGroup/glslang) | Khronos, Google, LunarG and others | Compiling shaders on the console | BSD-3-Clause, BSD-2-Clause, MIT, Apache-2.0 | `glslang-LICENSE.txt` |
| [Vulkan-Headers](https://github.com/KhronosGroup/Vulkan-Headers) | Khronos | The Vulkan API headers | Apache-2.0 OR MIT | `Vulkan-Headers-LICENSE.md` |
| [zlib](https://zlib.net) | Jean-loup Gailly, Mark Adler | Used by the driver | zlib | `zlib-LICENSE.txt` |
| [Dear ImGui](https://github.com/ocornut/imgui) 1.92.5 | Omar Cornut | Draws the hub and the frame counter | MIT | `DearImGui-LICENSE.txt` |
| [stb_image](https://github.com/nothings/stb) | Sean Barrett | Reads the hub's pictures | public domain or MIT | `stb-LICENSE.txt` |
| FidelityFX Super Resolution 1 (`ffx_a.h`, `ffx_fsr1.h`) | AMD | Upscaling and sharpening | MIT | `AMD-FSR1-LICENSE.txt` |

## Shipped beside it

| What | Whose | Licence | Text |
|---|---|---|---|
| Oswald | The Oswald Project Authors | SIL Open Font License 1.1 | `OFL-Oswald.txt` |
| Inter | The Inter Project Authors | SIL Open Font License 1.1 | `OFL-Inter.txt` |
| DualSense button icons in the hub (`hub/assets/buttons`) | [PS5 Button Icons and Controls](https://zacksly.itch.io/ps5-button-icons-and-controls) by Zacksly, adapted for the hub (resized and re-saved) | CC BY 3.0, as the author states on the pack's page: "Button Icons and Controls by Zacksly (CC BY 3.0 Licensed \| zacksly.itch.io)" | https://creativecommons.org/licenses/by/3.0/ |
| PlayStation button pictures in the game (`mods/playstation`) | this project: drawn by `port/ps5/tools/make_ps_buttons.py` from positions and sizes only | MIT | |
| Home-screen icon and backdrop, the hub's cover and logo | supplied by the port's author; in the app, not in this repository | not covered by this project's licences | |

## Used to build it, not shipped

| What | Whose | Notes |
|---|---|---|
| [ps5-plume-triangle](https://github.com/Nazky/ps5-plume-triangle), at `d54d9ad` | Nazky | The PS5 Vulkan app setup: link recipe, signing tool (the tool's sources are GPL-3.0-or-later), and the script that builds the driver |
| [ps5-payload-sdk](https://github.com/ps5-payload-dev/sdk) | ps5-payload-dev | Compiler and system library stubs |
| SDL `release-3.4.18`, Vulkan-Headers `v1.4.372`, glslang (main), zlib 1.3.2 | their authors | The versions the 0.5 app was built from |
| [Capstone](https://github.com/capstone-engine/capstone), Python, Pillow, NumPy | their authors | The analysis scripts and the art tools |

## The game and the mod

ESPN NFL 2K5 belongs to its owners. SOFTDRINK 2K28 and 2K5 Mod Studio are Soft Drink TV's ([cruuz/softdrink-2k28](https://github.com/cruuz/softdrink-2k28), [cruuz/2k-football-mod-tools](https://github.com/cruuz/2k-football-mod-tools), the tools under MIT with a NOTICE of their own sources). The app holds the translation of the modded game's program that this project's tools produce from a player's own disc; the game's files themselves come only from the player's ISO.
