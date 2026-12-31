![NFL 2K28, SoftDrinkTV Edition, for PS5: build 0.5.2](docs/banner.png)

# SOFTDRINK 2K28-PS5

**NFL 2K28 for PS5: the SOFTDRINK 2K28 project (ESPN NFL 2K5 for the Xbox, rebuilt for the 2026 season) running natively on a jailbroken PS5**, at 60 frames a second and up to 4K, with PlayStation button prompts and a hub that installs the game from your own ISO.

> ### Zero game files
> This contains **zero game files**. It is only a translation layer that runs the SOFTDRINK 2K28 project natively on the PS5. **You make your own ISO with [2K5 Mod Studio](https://github.com/cruuz/2k-football-mod-tools)**, from your own ESPN NFL 2K5 disc, and the app installs the game from it.

## Get it on RecompStore

[![Get it on RecompStore](https://recompstore.com/assets/press/badge-dark.svg)](https://recompstore.com/game/PPSA92028)

**The easiest way to get it installed.** [RecompStore](https://recompstore.com/) is a free homebrew app store for jailbroken PS5. It installs and updates games, emulators, apps and tools right from the console: find **NFL 2K28** there, install it, and updates arrive the same way. You still bring your own ISO for the first run.

> ### Built on SOFTDRINK 2K28 by Soft Drink TV
> The game this plays is **[SOFTDRINK 2K28](https://github.com/cruuz/softdrink-2k28)**: the 2026 season built on top of ESPN NFL 2K5, with its teams, players, stadiums, MyNFL and MyCareer. It and **[2K5 Mod Studio](https://github.com/cruuz/2k-football-mod-tools)**, the tool that builds your ISO, are Soft Drink TV's work. This project only brings the finished game to the PS5.

Current build: **0.5.2**. See the [release notes](RELEASE-NOTES-0.5.2.md); before it came [0.5.1](RELEASE-NOTES-0.5.1.md) and [0.5](RELEASE-NOTES-0.5.md).

## What's in it

- The modded Xbox game recompiled into a native PS5 program, at 60 frames a second
- A picture drawn at 480p, 720p, 1080p, 1440p or 4K (the game itself is drawn sharper, not stretched), with anti-aliasing and 16x texture filtering
- AMD FSR 1 upscaling and a sharpness setting, for when you lower the resolution
- A CRT filter, flat or curved, for the look of a tube television
- PlayStation button prompts in the game's own glossy style, or the original Xbox ones
- A hub before the game: install from an ISO, settings, save backups and import, controls
- A frame counter in two sizes
- Saves, settings and installed game files that stay where they are when you update

## What you need

- A jailbroken PS5 that runs homebrew apps from `/data/homebrew/`
- Your **own** SOFTDRINK 2K28 ISO. You make it yourself with [2K5 Mod Studio](https://github.com/cruuz/2k-football-mod-tools) from your own ESPN NFL 2K5 disc (USA, Xbox). **No game files are included**, and this project does not build the ISO for you
- A USB drive for the ISO, and about 7 GB free on the console for the installed game

This build is made from one exact SOFTDRINK 2K28 program (the Full edition; `default.xbe` SHA-256 `d6a89dca55845830328c42f65f59e74b17459321a270eb4a352c6c7a49430030`). The hub checks your ISO and says so if it holds a different one: an ISO built from another version of the mod, or with different options in Mod Studio, will not start.

## Install

### From RecompStore (easiest)

1. Open [RecompStore](https://recompstore.com/) on your PS5, find **[NFL 2K28](https://recompstore.com/game/PPSA92028)** and install it.
2. Put your ISO on a USB drive, at the top or one folder down, and plug it into the console. (`/data/SOFTDRINK2K28/` and `/data/` are looked in too.)
3. Start **NFL 2K28**. The hub opens.
4. Go to **Install** (R1), choose your ISO and wait while the game's files are copied. Then press **Options** to start the game.

### By hand

1. Download `NFL-2K28-PS5-0.5.2.zip` from [Releases](../../releases) and copy the `PPSA92028` folder to `/data/homebrew/` on your PS5.
2. Start **NFL 2K28** from your homebrew launcher, then follow steps 2 to 4 above.

To update by hand, copy the new `PPSA92028` folder over the old one. The installed game (`GameData`), your saves and your settings stay.

Without the Install page: copy everything from the disc into `/data/homebrew/PPSA92028/GameData/`, `default.xbe` and all the files beside it.

## The hub

| Page | What it does |
|---|---|
| Home | Start the game |
| Install | Finds Xbox ISOs on USB drives and installs the game from one |
| Settings | Everything in the table below |
| Saves | Back up, restore, and import saves from an Xbox or an emulator |
| Controls | Which Xbox button each DualSense button is |
| About | Version and credits |

L1 and R1 change page, Options starts the game from any page.

### Settings

| Setting | Choices | Default |
|---|---|---|
| Resolution | 480p (Original), 720p, 1080p, 1440p, 4K | 4K |
| Upscaling | AMD FSR 1, Standard (only used when Resolution is below your TV's) | AMD FSR 1 |
| Sharpness | Off, Low, Medium, High | Off |
| Anti-Aliasing | Off, 2x, 4x | Off |
| Texture Filtering | Off, 4x, 8x, 16x | 16x |
| CRT Filter | Off, Flat, Curved | Off |
| Frame Rate | 60 everywhere, 30 or 60 (Original) | 60 everywhere |
| Button Prompts | PlayStation, Xbox (Original) | PlayStation |
| Frame Counter | Off, Basic, Advanced | Basic |
| Performance Log | Off, On | Off |

They are saved as you change them and take effect when the game starts.

### Controls

| DualSense | Xbox | |
|---|---|---|
| Cross | A | selects in the menus |
| Circle | B | goes back |
| Square | X | |
| Triangle | Y | |
| L1 | Black | |
| R1 | White | |
| L2 | Left trigger | |
| R2 | Right trigger | |
| Options | Start | pauses the game |
| Touch pad | Back | |

### Saves

The game saves on its own "Xbox hard disk", which is `/data/SOFTDRINK2K28/save/` on the console. The Saves page copies them to `/data/SOFTDRINK2K28/SaveBackups/` and back. To bring saves from an Xbox or an emulator, put the game's save folder, `53450030` (it is in `UDATA` on an Xbox), on a USB drive or in `/data/SOFTDRINK2K28/Import/` and press Import. Whether the game accepts a save signed on another console is not known.

## Where things are on the console

- The app: `/data/homebrew/PPSA92028`
- Game files: `PPSA92028/GameData`
- Saves, save backups and `settings.cfg`: `/data/SOFTDRINK2K28`
- Logs: `PPSA92028/logs` (`2k28.log.err`, and the two runs before it as `.prev` and `.prev2`)
- Extra switches: `PPSA92028/2k28.cfg`
- Texture packs: `PPSA92028/mods/<pack>` (the PlayStation buttons are one)

## If something goes wrong

If a mode backs out to the menu, or the game closes, copy the `logs` folder from the app and open an issue with it, saying what you pressed. The log names what the game asked for and did not get, which is usually enough to fix it. Turning on **Performance Log** first helps with slowdowns.

## Known in 0.5.2

- Reported working on a PS5: exhibition games, MyNFL and MyCareer, and the sound of 0.5.2 (heard there and reported right). Tried only on a PC test rig: NFL Moments, practice, and a simulated MyNFL season with its offseason. Not tried at all: Situation, 2-Minute Drill, Tournament, and a season played game by game
- Slow moments with a zoomed-out camera were reported on a base PS5 and have not been measured
- 2x anti-aliasing has not been tested
- Online play is not there
- The PS5 home screen shows the name as text; a logo there is not possible for a homebrew app as far as is known
- One exact game program is supported (see above)

## Building from source

The build is not a one-command setup yet. [REPORT.md](REPORT.md) is the full account: how the game's program is compared, lifted to C with [xboxrecomp](https://github.com/sp00nznet/xboxrecomp) and built. In short:

- `analysis/scripts/patch_*.py` are this project's changes to the toolkit, each with its test
- `port/relift.sh` turns your own `default.xbe` into C (`port/src/recomp/gen`, which is never published)
- `port/ps5/build.sh deps` builds SDL3, glslang and the PS5 Vulkan driver once; `port/ps5/build.sh` builds and packages the app, in Ubuntu. It expects the sources in `~/ps5/src`: [ps5-plume-triangle](https://github.com/Nazky/ps5-plume-triangle) (`d54d9ad`), SDL `release-3.4.18`, glslang and Vulkan-Headers `v1.4.372`
- `port/linux/` runs the same PS5 code on a PC with a software renderer, to test without a console
- `recomp/defjam-ps5` holds the toolkit as this build uses it (xboxrecomp with this project's changes applied) and the few PS5 files taken from the Def Jam port
- The app's own pictures (home-screen icon and backdrop, the hub's cover and logo) are not in the repository. Put yours at `port/ps5/art/icon.jpg`, `backdrop.jpg` and `logo.webp` and run `port/ps5/tools/make_ps5_art.py`; the hub reads `port/ps5/hub/assets/hero.jpg` and `logo.png`

You need your own copy of the game to build it. **Nothing from the game is stored here**: no ISO, no XBE, no extracted files, no translated code.

## Credits

- **[Soft Drink TV](https://github.com/cruuz)**: [SOFTDRINK 2K28](https://github.com/cruuz/softdrink-2k28) and [2K5 Mod Studio](https://github.com/cruuz/2k-football-mod-tools), the game this plays, and the sources listed in Mod Studio's NOTICE (nflverse, OpenStreetMap, Wikipedia, extract-xiso and others)
- **[sp00nz](https://github.com/sp00nznet)**: [xboxrecomp](https://github.com/sp00nznet/xboxrecomp), the Xbox static recompilation toolkit, with hardware work from the [xemu](https://github.com/xemu-project/xemu) project
- **[Vlad Yanhursky](https://github.com/vyanhursky)**: [DefJamFFNY-recomp](https://github.com/vyanhursky/DefJamFFNY-recomp), whose Vulkan renderer and runtime work this builds on
- **[elripalda](https://github.com/elripalda)**: the PS5 port, the hub and the art
- **[mihawk-99](https://github.com/mihawk-99)**: [PS5_Mesa](https://github.com/mihawk-99/PS5_Mesa), the PS5 Vulkan driver
- **[Nazky](https://github.com/Nazky)**: [ps5-plume-triangle](https://github.com/Nazky/ps5-plume-triangle), the PS5 Vulkan app setup this builds on
- **BlackBearReloaded**: ps5-native-app-boilerplate, the app's start-up code and C library module
- **[ps5-payload-dev](https://github.com/ps5-payload-dev)**: the PS5 payload SDK
- **AMD**: FidelityFX Super Resolution 1
- **[Zacksly](https://zacksly.itch.io/ps5-button-icons-and-controls)**: the DualSense button icons in the hub. Button Icons and Controls by Zacksly (CC BY 3.0 Licensed | zacksly.itch.io), adapted for the hub
- **[RecompStore](https://recompstore.com/)**: where it is easiest to get
- [SDL3](https://github.com/libsdl-org/SDL), [Dear ImGui](https://github.com/ocornut/imgui), [glslang](https://github.com/KhronosGroup/glslang), [stb](https://github.com/nothings/stb), and the [Oswald](https://fonts.google.com/specimen/Oswald) and [Inter](https://fonts.google.com/specimen/Inter) fonts
- Thanks to everyone who played the test builds

## License

This project's own code is under the [MIT License](LICENSE). What it is built with keeps its own licences, listed in [THIRD-PARTY.md](THIRD-PARTY.md); the texts are in `port/ps5/licenses` and in the app's `licenses` folder. The PS5 app links start-up code that is GPL-3.0-or-later and hardware code from xemu that is LGPL-2.1-or-later, so the app as a whole is shared under GPL-3.0-or-later, with this source. None of these licences cover the game or the mod.

*An unofficial fan project, not affiliated with or endorsed by 2K, Visual Concepts, Sega, ESPN, the NFL, Microsoft or Sony. No game files are included.*
