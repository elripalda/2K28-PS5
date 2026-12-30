# SOFTDRINK 2K28-PS5 (NFL 2K28 for PS5): build 0.5.1

Three fixes for MyNFL, found by people playing 0.5. Nothing else changes: same settings, same hub, same game files.

`NFL-2K28-PS5-0.5.1.zip`, 74 MB.

**Zero game files.** This is only a translation layer that runs the SOFTDRINK 2K28 project natively on the PS5. You make your own ISO with [2K5 Mod Studio](https://github.com/cruuz/2k-football-mod-tools) from your own ESPN NFL 2K5 disc.

## Fixed

- **Contracts and the owner's page.** Re-negotiating a contract (Front Office, Roster & Contracts) and opening MyNFL Status, the page that says how the owner sees your season, closed the game. Both now open, and an offer can be sent and accepted.
- **Saving over a save.** The first save of a MyNFL worked, but saving again under the same name failed with "there are less than 0 blocks available", and the old save stayed. Saving over a save works now. (Tried with MyNFL saves; VIP and playbook saves go the same way and were not tried.)
- **The player card.** Opening a player's card gave a black screen that never went away. The card opens now, from the roster, Injured Reserve and Player Progress, with all its tabs. (Tried for thirteen positions; cornerback, free safety and kicker were not among them.)

## Updating from 0.5

Install it over 0.5: RecompStore updates it for you, or copy the `PPSA92028` folder to `/data/homebrew/` again. Your game files, saves and settings stay where they are. You do not need to install the ISO again.

## Good to know

- **Where these were checked.** All three faults showed on the PC test rig, which runs the PS5 program's own code, and all three are gone there. A result from a console is still to come.
- **One game program.** This build is made from the SOFTDRINK 2K28 Full edition whose `default.xbe` has SHA-256 `d6a89dca...430030`, the same as 0.5.
- **Not everything has been played.** Exhibition, MyNFL and MyCareer are reported working on a PS5. NFL Moments and practice were tried on a PC test rig only. Situation, 2-Minute Drill, Tournament and whole seasons have not been tried.
- **If the game closes or a page stays black**, send the `logs` folder from the app with what you pressed. All three fixes here came from reports like that; the log names what the game asked for and did not find.
- 2x anti-aliasing is untested. Online play is not there.

*An unofficial fan project, not affiliated with or endorsed by 2K, Visual Concepts, Sega, ESPN, the NFL, Microsoft or Sony.*
