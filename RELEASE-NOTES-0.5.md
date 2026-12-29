# SOFTDRINK 2K28-PS5 (NFL 2K28 for PS5): build 0.5

The first release. ESPN NFL 2K5 with the SOFTDRINK 2K28 mod as a native PS5 program: you bring your own ISO, the hub installs it, and the game runs at 60 frames a second at up to 4K.

`NFL-2K28-PS5-0.5.zip`, 76 MB.

**Zero game files.** This is only a translation layer that runs the SOFTDRINK 2K28 project natively on the PS5. You make your own ISO with [2K5 Mod Studio](https://github.com/cruuz/2k-football-mod-tools) from your own ESPN NFL 2K5 disc.

**The easiest way to get it is [RecompStore](https://recompstore.com/)**, the free homebrew app store for jailbroken PS5: it installs and updates the app right from the console.

## What you get

**The game**
- Exhibition games, MyNFL (the franchise mode) and MyCareer (the season before, Create Player, the draft, your games) play
- 60 frames a second, in replays and cut scenes too (the Xbox dropped to 30 there; the original behaviour is a setting)
- Saves on the console's own disk, kept when you update

**The picture**
- Resolution from 480p to 4K, drawn at that size by the game, with 2x or 4x anti-aliasing and 16x texture filtering
- AMD FSR 1 for a lower Resolution scaled up to your TV, and a Sharpness setting that works at any resolution
- A CRT filter, Flat or Curved: scan lines, phosphor stripes, and on Curved the bulge and darker edges of an old set

**On screen**
- PlayStation button prompts drawn in the game's own glossy style, black with white symbols, or the original Xbox ones
- A frame counter: Basic (the rate) or Advanced (a graph, the resolution, where the time goes)

**The hub**
- Install: finds your ISO on a USB drive and copies the game's files onto the console
- Settings, Saves (back up, restore, import from an Xbox or an emulator), Controls, About

## Install

Install NFL 2K28 from RecompStore, or copy the `PPSA92028` folder to `/data/homebrew/` on a jailbroken PS5 by hand. Then put your own SOFTDRINK 2K28 ISO (made with 2K5 Mod Studio) on a USB drive, start NFL 2K28 and use the Install page. The README has the steps.

## Good to know

- **One game program.** This build is made from the SOFTDRINK 2K28 Full edition whose `default.xbe` has SHA-256 `d6a89dca...430030`. The hub tells you if your ISO holds another one; it will not start it.
- **Not everything has been played.** Exhibition, MyNFL and MyCareer are reported working on a PS5. NFL Moments and practice were tried on a PC test rig only. Situation, 2-Minute Drill, Tournament and whole seasons have not been tried.
- **If a mode sends you back to the menu or the game closes**, send the `logs` folder from the app with what you pressed. The log says what the game asked for and did not find.
- 2x anti-aliasing is untested. Online play is not there. The home screen shows the app's name as text.
- Defaults: 4K, FSR 1 for when you lower it, Sharpness off, CRT off, PlayStation buttons, Basic counter.

## Thanks

Soft Drink TV for SOFTDRINK 2K28 and 2K5 Mod Studio; sp00nz and the xemu project for xboxrecomp; Vlad Yanhursky for DefJamFFNY-recomp; mihawk-99, Nazky, BlackBearReloaded and ps5-payload-dev for what makes a Vulkan app run on the PS5; Zacksly for the hub's button icons. The full list and the licences are in the README and THIRD-PARTY.md.

*An unofficial fan project, not affiliated with or endorsed by 2K, Visual Concepts, Sega, ESPN, the NFL, Microsoft or Sony.*
