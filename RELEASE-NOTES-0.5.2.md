# SOFTDRINK 2K28-PS5 (NFL 2K28 for PS5): build 0.5.2

Sound and speed, from reports on 0.5 and 0.5.1. Same hub, same settings, same game files.

`NFL-2K28-PS5-0.5.2.zip`, 74 MB.

**Zero game files.** This is only a translation layer that runs the SOFTDRINK 2K28 project natively on the PS5. You make your own ISO with [2K5 Mod Studio](https://github.com/cruuz/2k-football-mod-tools) from your own ESPN NFL 2K5 disc.

## Changed

- **The commentary is easier to hear.** The crowd and the sounds on the field were about 6 dB too loud against the commentary, and loud enough that the output clipped. The game sets up a left/right filter for each of those sounds and the port was not running it; now it does, so they are at the level the game meant and come from where they are on the field instead of from the middle. The game also sends the commentary to the centre speaker, which was played in the left channel only; it is now on both sides. Against the crowd the commentary gains about 8 dB. The game as a whole is about as loud as before, and loud moments are rounded off instead of cut.
- **Less wasted work while drawing.** The thread that draws the picture was checking nine sound-chip registers on every pass of its loop, and each check was answered through a fault: about 30,000 of them a second during play, and up to 440,000 a second in menus. It no longer checks them; what is left, 2,000 to 8,000 a second, is the game's own. How many frames a second that is worth on a console has not been measured.
- **More in the log.** The log now says how many textures are loaded and how much memory they take, and how many register accesses went through a fault. If you send a log about slow play, it says more than before.

## Looked into, and already working in 0.5.1

- **Deleting a save, and saving over one.** "Deleting ... failed" and "there are less than 0 blocks available" are the 0.5 fault that 0.5.1 fixed. Checked again: deleting a save, and saving over a MyNFL, a MyCareer and a VIP save. If you still see either message, you are on 0.5: update.
- **MyNFL and MyCareer.** No crash was found in either on 0.5.1 or 0.5.2. Played or walked on the PC test rig: one whole game in each with the pages after it, most pages of both hubs, weekly preparation, a simulated season and playoffs, then the whole offseason (retirements, re-signing with an offer, free agency, the combine, the draft with a pick, undrafted free agents) into the second season, and about two hours of random button presses (some 10,000), most of them inside the two modes. The crashes reported there match the ones 0.5.1 fixed (contracts, the owner's page, the player card).

## Switches

For `2k28.cfg` in the app folder, if something sounds or runs worse than before. Each line puts one thing back to how 0.5.1 did it:

```
RECOMP_APU_HRTF=0        the crowd and field sounds without the left/right filter
RECOMP_APU_MIXDOWN=all   the old mix to two channels
RECOMP_APU_GAIN=1.0      no extra loudness (1.4 is the default)
PORT_AC97_POLL=1         the drawing thread checks the sound-chip registers again
```

## Updating

Install it over 0.5 or 0.5.1: RecompStore updates it for you, or copy the `PPSA92028` folder to `/data/homebrew/` again. Your game files, saves and settings stay where they are. You do not need to install the ISO again.

## Good to know

- **Where this was checked.** On the PC test rig, which runs the PS5 program's own code. The sound was measured there: levels, clipping and left/right balance come from recordings of the output. After release it was also heard on a PS5, where it sounds right (the project owner's report, 2026-12-30). That is the only console result for this build so far; nothing else in it has been confirmed on a console.
- **Slow moments with a zoomed-out camera** were reported on a base PS5. That could not be measured without a console. If you see it, send `logs/2k28.log.err` from the app folder: it has the frame rate and what the graphics chip was waiting for, every two seconds.
- **One game program.** This build is made from the SOFTDRINK 2K28 Full edition whose `default.xbe` has SHA-256 `d6a89dca...430030`, the same as 0.5.
- **Not everything has been played.** Situation, 2-Minute Drill and Tournament have not been tried. A whole season played game by game has not been tried either; the season here was simulated.
- 2x anti-aliasing is untested. Online play is not there.

*An unofficial fan project, not affiliated with or endorsed by 2K, Visual Concepts, Sega, ESPN, the NFL, Microsoft or Sony.*
