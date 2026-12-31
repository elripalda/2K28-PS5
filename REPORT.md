# SOFTDRINK 2K28: executable comparison and first lift

2026-12-28 and 29. Addresses, sizes, counts and hashes only; no game bytes. Sections 1 to 4 are the first pass, done before anything ran; section 5 is the Windows build that now plays.

## 1. Inputs (both ISOs opened read-only)

| | original.xbe | modded.xbe |
|---|---|---|
| Source on Desktop | `ESPN NFL 2K5 (USA).iso` | `SOFTDRINK 2K28.xiso.iso` |
| XDVDFS volume starts at | 0x18300000 | 0x0 |
| Size | 11,948,032 | 13,791,232 |
| SHA-256 | `73105b17a3161c546fea792a1c84ce37f9966a67c416f474cdbfab74b911a4a9` (expected retail hash: match) | `d6a89dca55845830328c42f65f59e74b17459321a270eb4a352c6c7a49430030` |
| Entry point | 0x00016BD1 (`.text`) | 0x014ED014 (`.AS0003`, mod stub) |
| Init flags (0x124) | 0x5 | 0x1 (64 MB limit flag 0x4 cleared) |
| Image size | 0xEC17C0 | 0x1667000 (image ends at 0x01677000) |
| Header size / sections | 0xCC4 / 22 | 0x1000 / 30 |
| Kernel thunk table / TLS | 0x4E3AE0 / 0x4E4DEC | same |

## 2. Edition: Full (128 MB)

- The mod's own allocation parser (cruuz/2k-football-mod-tools, commit `b10c8b7a88fb`) validates the file and its seals, and reports the 128 MB module (`nfl2k5_k128`) as applied.
- Its option word is 0xF: 128 MB, roster heap, early form, and "require 128 MB" are all on.
- The entry is that module's "other kernel" stub (module at 0x014ECA70, +0x5A4).
- The MyCareer home section is present (`.AS0007`), which LITE drops.
- The mod version (v0.10) was not read from the disc. This hash is one build; a disc made with Customize may differ.

## 3. What changed

### Retail sections

| Section | Holds | Changed bytes | Ranges |
|---|---|---:|---:|
| `.text` | code (with embedded tables) | 81,184 | 1,641 |
| `XONLINE` | code | 684 | 2 (0x004D3805-0x004D3911, 0x004D44AF-0x004D4661) |
| `.rdata` | data | 11,065 | 783 |
| `.data` | data | 959 | 159 |
| `.string_` | UTF-16 text | 5,030 | 204 |
| `.XTLID` | data | 792 | 44 |

- Code total 81,868 bytes; data total 17,846 bytes. The other 16 retail sections are identical.
- Changes less than 16 bytes apart are merged into one range. In `.text`, 1,231 ranges are 16 bytes or less (typical hooks), 333 are 17-256, and 77 are larger; the largest is 0x0015F790-0x0016028F.
- `.XTLID` (VA 0x00ED0380) grew from 0x1440 to 0x13970, flags 0x38 to 0x3A. It is data, not code.
- Every range is listed in `analysis/diff-full.txt`.

### Added sections

| Section | VA range | Size | Flags | Role |
|---|---|---:|---|---|
| `.AS0000` | 014BA000-014BB000 | 0x1000 | 0x36 X | code |
| `.AS0001` | 014BB000-014BC000 | 0x1000 | 0x03 W | data, starts zeroed |
| `.AS0007` | 014BC000-014C9000 | 0xD000 | 0x05 WX | MyCareer home, code and data |
| `.AS0002` | 014D9000-014DA000 | 0x1000 | 0x36 X | code |
| `.AS0003` | 014DA000-014F2000 | 0x18000 | 0x36 X | code, new entry point |
| `.AS0004` | 014F2000-01506000 | 0x14000 | 0x03 W | data, starts zeroed |
| `.AS0005` | 01506000-0150B000 | 0x5000 | 0x36 X | directory, read-only data, some code |
| `.AS0006` | 0150B000-01677000 | 0x16C000 | 0x07 WX | the pool: code and data mixed |

The mod's directory lists 237 allocations: 152 code (1,374,664 bytes), 64 data (122,800), 21 read-only (149,172). `analysis/mod-allocations.json` has each one's owner and address.

## 4. Lift (first pass, checked by compiling only)

Toolkit: copied from local `Documents/Source Code/defjam-ps5/v1.0-rc3/defjam-ps5-v1.0-rc3-source.zip`. All 553 files under `tools/` and `scripts/` match `elripalda/defjam-ps5` main (`572bcab1`). Def Jam's `pipeline.py` was not used as is, because it checks for Def Jam's disc and feeds in Def Jam's addresses; the same stages were run directly. Python 3.14, capstone 5.0.7.

| | original | modded | modded, 47 hooks seeded |
|---|---:|---:|---:|
| Functions found | 32,628 | 37,837 (4,342 in mod sections) | 37,924 (4,392 in mod sections) |
| Functions translated | 32,672 of 32,672 | 37,903 of 37,905 | 38,019 of 38,021 |
| Lines of C | 6,074,884 | 7,073,029 | 7,062,501 |
| Unresolved call targets (stubs) | 594 | 1,005 | 957 |
| Retail hooks into mod code that end in a stub | 0 | 47 | 0 |
| Unimplemented instructions (emitted as no-ops) | 736 | 5,797 | 5,794 |
| C files passing a clang syntax check | 35 of 35 | 38 of 40 | 39 of 41 |

- The two C files that fail do so only because `cr3` is undeclared: `sub_014ECA9E` (the 128 MB stub) and `sub_000334E0` (a game function the mod patched at 0x0003352A). `cr3` is a CPU paging register; a no-op should be right here.
- Function counts are inflated. The tool also decodes tables and text as code, which likely explains most of the odd unimplemented instructions (`outsb`, `insb`, `arpl`).
- The second pass added `analysis/seed-mod-hooks.json`: the 47 mod addresses that retail code jumps to directly and the detector had missed. Of the 957 stubs left, 33 point outside the image (misread data); 184 are in the mod's code allocations. The 594 in the unmodded game show most of the rest is not caused by the mod.
- A stub skips the code it stands for, so a stubbed hook is a real bug at run time.

### The mixed pool

- **Coverage:** the lifter does process the pool. Lifted functions cover 1,060,551 of the 1,374,664 bytes (77%) the mod declares as code. Some of the rest is tables stored inside code allocations. Three small allocations had no coverage: `nfl2k5_moment_coaches`, `nfl2k5_qb_break`, `nfl2k5_roster_storage`.
- **Modified at run time?** Mod code writes to fixed addresses in four code allocations: `nfl2k5_qb_room`, `nfl2k5_my_career_home`, `nfl2k5_sim_qb_injuries`, `nfl2k5_team_building_pace`. The targets are mostly zero on disc and are all referenced as data elsewhere, so they look like variables, not patched instructions. No self-modifying code was found. This is a static check: writes through pointers would not show up.

**Now** (after the work in section 5): 61,978 functions translated of 61,984 (the 6 left are misread data), 8,783,183 lines of C in 124 files, 148 call targets stubbed, 2,555 instructions emitted as no-ops (44 kinds, mostly in misread data). The whole pass, from the disassembly to a linked program, takes about 15 minutes (`port/relift.sh`).

## 5. First boot on Windows

The game now builds and runs as a native Windows program (`port/`). Blockers found in the first pass and since, all fixed in the working copy of the toolkit (`recomp/defjam-ps5/tools/xboxrecomp`; the original Def Jam folder is untouched). Each toolkit change has its own script in `analysis/scripts/patch_*.py`.

| Problem | Effect | Fix |
|---|---|---|
| Runtime memory at 0x700000-0xF80000+ overlapped the game image | the loader overwrote the game's data | runtime memory moved above 0x01680000 |
| 64 MB hard-coded | the mod's 128 MB check failed | 128 MB reported and backed |
| `cr3` undeclared | two files did not compile | declared, no-op |
| Guest threads ran in parallel on several cores | races the console never had | one-core scheduler (`src/kernel/guest_cpu.c`) |
| Windows raised the main thread's priority during device setup | black screen on 6 of 20 starts | devices set up on their own thread: 0 of 24 stalled |
| CPU flags lost when a jump leads to another jump (0x0006E39A) or when a call returns a result in the flags (232 call sites) | Start did not leave the title screen | flags carried across (`patch_flag_chain.py`, `patch_flag_return.py`, tests in `test_flag_return.py`) |
| Functions reached only through pointers (0x014E9F6A, 0x00123B20 and others) | calls failed at run time | wider pointer scan (`pointer_seeds.py`) |
| Jumps into the middle of a neighbouring function (492 targets, original and mod code) | code silently skipped; endless loop at 0x015781CC when the Main Menu draws | every direct jump target gets an entry (`close_targets.py`, 609 added) |
| Real functions refused by the trim step, or hidden inside a longer neighbour (0x002B4230, 0x00327A90, 0x000B4A60 and about 100 more) | a skipped function that should clean up its arguments shifts the stack; crash on Start Game | trim and pointer scan accept starts after padding or a jump table |
| Jump tables with a single entry (0x000CB348, 0x0008D3C6, 0x00204DC8) | endless recursion on the matchup loading screen | lifted like any other table (`patch_one_arm.py`) |
| Text placed inside a function and jumped over (0x000BAB17, 0x00477BB8) | decoding lost step; wild call | decoding restarts at jump targets (`patch_resync_jump.py`, own test) |
| `fcmov` and `ficom` left out (1,047 places: 1,021 + 26) | every minimum or maximum written that way kept its old value; the mod's menu code sizes its rows with it | lifted, with a test (`patch_fcmov.py`) |
| Graphics chip's window clip not implemented | nothing was cut at the picture's edges | implemented (`patch_window_clip.py`) |
| Jump tables with an arm in another function (0x000B1574: 9 of 25 arms kept) or without a checked index | the arms after it were lost; failed jump as loading ends | arms in other functions are passed over, and every arm gets an entry (`patch_foreign_arm.py`, `close_targets.py`) |
| Functions cut short: 0x000BA940 ended at 0x000BAB45 where the mod's text sits, 220 bytes before its real end; 38 like it | the translated function returned with its 836-byte frame still on the stack; crash right after the loading screen | ends found by decoding on to the real return (`extend_ends.py`); any that remain report themselves (`[FELL OFF]`) |
| `push K; jmp F` detours (the mod's QB spy on 0x002FDF30 and six more) lifted as a tail jump | the moved original function at K never ran and the caller's return address stayed on the stack | lifted as a call of F that returns to K, or past it when F drops K (`patch_detour_calls.py`) |
| Detour code that drops its return address (17 mod functions) | the caller went on as if the call had returned to it | every lifted `ret` notes where it returns; a call into mod code that returned elsewhere makes the caller return too |
| `fxsave`, `fxrstor`, `fnsave`, `frstor`, `fninit`, `fnstenv`, `fldenv` left out (78 places) | the mod's hooks wrap their work in `fxsave` + `fninit` ... `fxrstor`; their arithmetic ran in the game's x87 state and their changes to it stayed | implemented with the real memory layouts (`patch_fpu_state.py`, compiled test) |
| Code no function covered (about 364,000 bytes in 21,000 pieces, mostly small accessors with no caller in the file) | a call through a pointer computed at run time would have failed | everything in a gap that decodes cleanly is a function (`gap_sweep.py`) |
| `push K; jmp [table]` (the coin toss, 0x001BDDA3) lifted as a jump | the routine picked from the table never came back to K | lifted as an indirect call that returns to K (`patch_push_jmp_table.py`, own test) |
| Mod drawing routines written in pieces that share one frame, and calls that never come back to their call site (0x003DDD78 and three more) | crash as the game proper starts | every direct call checks where the callee returned; pieces that inherit a frame publish it (`patch_ret_elsewhere.py`) |
| A function cut off right after a `call` (0x0014FA36) | a stale return note unwound eight callers; crash two plays in | a trailing call only ends a function when another function follows; notes are ignored when the callee never took its return slot |
| `jmp cave` in the middle of a game function, where the cave returns to an address in that same function (0x0023477A to 0x0150C000 and back to 0x00234781) | lifted as a tail call: the function left with its frame on the stack, 80 bytes; the game stopped at a wild pointer during the coin toss | after a jump from game code into mod code, a return into the jumping function resumes it there (`patch_tail_into_detour.py`, test in `test_detour_calls.py`) |
| `push K` as a function's last instruction, running on into the next function (the hook on 0x001A5090: 0x014E29B7 pushes 0x014E2DA9 and continues into the shared wrapper at 0x014E29BC) | nothing ran K, so the hooked function never ran; crash some plays into a game | lifted as a call that returns to K (`patch_push_fallthrough.py`; one place) |
| A detour that ends in `push F; ... ret` (0x0150C01F replaces a call of 0x002DAF10: it pushes that address, does its own work and returns into it) | the original function never ran and the call's return address stayed on the stack; crash after several plays | every `ret` notes the slot it used; after a call into mod code that comes back at the call's return address with the last `ret` taken from the slot under it, the target is run (`patch_ret_jump.py`, compiled test `test_ret_jump.py`) |
| `pop reg; push value; jmp reg` (0x01564C80, called at 0x002DAED8 in place of two pushes; three more like it) | the jump back to the caller was taken for a wild call: its fallback dropped the value and moved the stack 4 bytes; crash some plays in, not every time | a tail jump to an address with a call right before it is a return (`patch_jmp_return.py`, in `test_ret_jump.py`) |
| `mul`, `div`, `idiv` and one-operand `imul` always lifted as the 32-bit form (58 places are 8-bit) | `div bl` took its dividend from edx:eax: the jersey numbers on the play-call screen were whatever edx held, different every frame | lifted by operand width, with a compiled test (`patch_muldiv_width.py`, `test_muldiv_width.py`) |
| `aam` and `aad` left out | the mod joins a jersey number's digits with one (0x00117531) and splits numbers for its icons with the other (0x01565707, 0x01566924): wrong lookups, and a call through a null entry | lifted, tested with the divides (`patch_aam_aad.py`) |
| 16-bit `push` and `pop` | did not compile | `patch_pop16.py`, own test |

### Where it stands (2026-12-29)

**Stability:** long scripted runs crashed after minutes of downs until their causes in the translation were found (below: `push K` run-on, `push F ... ret`, the jump back to a caller). With those fixed, two copies at two stadiums each played 14 minutes, into the second quarter, with no crash and no failed call. Earlier runs that passed (14 and 9 minutes) did so by luck: they hit the last of these and survived it.

Reached by script on the Windows build, 1280x720 test window: title, menus, VIP, Team Select, Coach Matchup, loading, pre-game show, coin toss, kickoff and return, play-call screens, and downs with a snap, a pass, a fumble and a penalty.

- Two copies at once, 1080 lines: 81-82% of 2-second windows in the game at 57-60 pictures a second, 2-3% under 40, average 57. Not locked at 60. In the dips the drawing thread mostly works 9-12 ms of the 16.7, so the time goes to the game's own code or to waits.
- Uniforms, shadows, the field, the play-call screens with their jersey numbers, and the stadium video board (which shows the game) draw as intended.
- Not checked: a whole game, halftime, saving, the franchise and career modes, sound quality, an Xbox controller's button layout, 1080/1440/2160 in play (only on the title screen), flicker the owner saw on parts of the stadium outside the field.


### Picture and speed

| Problem | Effect | Fix |
|---|---|---|
| The two display buffers were taken for off-screen targets | black intro | the buffers the video chip is pointed at (PCRTC_START) and their pitch decide (`patch_offscreen_targets.py`) |
| Cube maps uploaded as flat textures; dot-product texture modes missing; the final combiner read the last stage's constants and the fog colour's alpha | players' uniforms black in play (their lighting pass multiplied by zero) | `patch_cube_maps.py`, `patch_dot_texture_modes.py`, `patch_final_combiner.py` |
| Texture caches of 256 and 512 entries, searched from the first entry; shader cache keyed by the colours as well as the formula | a football scene binds more textures than that per frame: 737,000 evictions and 684,000 palette expansions in 9,400 frames, a shader compiled per player colour; 23 ms of work a frame | 4,096 entries found by hash, indices re-hashed at most every 300 ms, shaders keyed by formula only (`patch_texture_cache.py`, `patch_combiner_cache.py`) |
| The game asks for one picture per two refreshes in the pre-game show, cut scenes and replays (count at 0x00A6A9AC, set by 0x00027880) | 30 fps there | the port holds the count at 1; the game's time step follows the same count, so speed is unchanged. `PORT_FPS=30` gives the game's own choice back |
| The screen's own buffer bound as a texture (0x032E4000, 720x480): the stadium video board shows the game | flat grey board: the frame is on the GPU, not in guest memory | each finished frame is copied to a texture while a display buffer is being sampled (`patch_screen_as_texture.py`) |
| Lines with an end behind the camera drawn as they came out of the divide. The game outlines blended ground decals (shadows, scrimmage and first-down lines, goal posts) with smoothed one-pixel lines | dashed black lines across the field | lines are clipped at the camera plane in clip space, like triangles (`patch_clip_lines.py`) |
| Vertex programs: both devices kept 256 and the game uses at least 372 | evicted and compiled again during play, a hitch each | 2,048, found by hash (`patch_program_cache.py`) |
| Textures uploaded as their top level alone | anything drawn smaller than its texture (crowd, signs, far yard lines) sparkled as the camera moved | the title's mip levels are uploaded (palettised ones expanded level by level) and filtered as the title asks, with 8x anisotropic filtering (`patch_mip_levels.py`); steadier by eye, not measured on matching camera shots |
| Polygon offset (methods 0x338, 0x384, 0x388) never applied | none seen in this game (it leaves the offset off); needed by titles that offset decals | passed to the rasterizer state (`patch_polygon_offset.py`) |

### 16:9 and resolution

- The mod draws a 16:9 picture squeezed into the console's 720x480 frame; the port shows it at 16:9.
- 3D is rendered above console resolution, in whole steps of 480 lines:

  | Setting (`PORT_RES`) | Rendered at | Shown at |
  |---|---|---|
  | 1080 | 2560x1440 | 1920x1080 |
  | 1440 | 2560x1440 | 2560x1440 |
  | 2160 | 4268x2400 | screen size |

- The title screen ran at 59-60 fps at all three. It is a single flat picture, so the extra resolution does not show there.
- Checked in a normal run on the 2560x1440 screen: 1920x1080 window and 2560x1440 full screen. A larger window than the screen can hold takes the largest 16:9 size that fits. 4K output itself needs a 4K screen to check.

### Running it

- `Play.cmd` starts full screen at 1440; `Play.cmd 1080 window` for a window. F11 or Alt+Enter switches.
- Needs `disc-modded/`, unpacked from the player's own ISO. Nothing here builds or changes an ISO.
- Keyboard: Enter = Start, Space or K = A, L = B, J = X, I = Y, arrows = D-pad, WASD = left stick, Q and E = triggers, U and O = Black and White, Backspace = Back, numpad 8/4/6/2 = right stick. The keyboard was checked with Enter on the title screen. Xbox controllers go through Windows' standard pad support and have not been tried yet.

### Checks

- The build checks itself while it runs: a call that comes back with the guest stack pointer in the wrong place (`[ESP]`), a call that returns somewhere other than its call site (`[RET]`) and a function that runs off its end (`[FELL OFF]`) are each named once in the log, with the chain of calls. A crash can write the whole guest memory to a file (`PORT_DUMP_RAM`), which is how the cut-short function was found.

- Toolkit unit tests: 688 tests, 4 failures, 1 skipped; the same 4 fail in the untouched toolkit (a missing Python module, two overflow corner cases, one test that does not compile). `pytest` is not installed, so `analysis/scripts/run_tests.py` runs them.

## 6. PS5 build (started 2026-12-29)

Straight into the game, no launcher. `port/ps5/`: `main_ps5.c` (start-up), `host_ps5.c` (from the Def Jam port, without its menu and frame generation), `gen.sh` (compiles the translated game), `build.sh`, `package.sh`, `hosttools.sh` (build tools unpacked into `~/ps5/host` in Ubuntu, nothing installed system-wide). Title ID PPSA92028; saves go to `/data/SOFTDRINK2K28`. The start-up steps are shared with Windows (`port/src/port_common.c`).

- All 126 translated files and every runtime file the build uses compile with the PS5 compiler.
- The PS5 draws through the toolkit's Vulkan device, not Direct3D 11. `patch_vk_parity.py` brings it level: cube textures (the entry was null: a crash at the first lit player), float4 texture coordinates between the shaders, a shader cache not keyed by colours, the screen as a texture (video board), anisotropic filtering.
- With 128 MB of console memory, a mirror of RAM would have been mapped over the graphics memory at 0x80000000 (`patch_mirror_contig.py`).
- All 381 shaders a run generates (9 pixel, 372 vertex) compile with the PS5's shader compiler (`port/ps5/shaders.sh`).
- The one-CPU scheduler and real thread suspension were Windows-only (`patch_guest_cpu_ps5.py`).
- **test1 (2026-12-29) crashed on the owner's PS5 as the game's audio started.** Before that it opened 4K output on the console's GPU, mapped memory, booted the kernel, found the DualSense and started the sound chip. Cause: the current-thread handle (-2) read as an address in `GetExitCodeThread` (`patch_self_thread.py`).
- **test2** (`port/ps5/out/PPSA92028-test2.zip`, `eboot.bin` SHA-256 add53a16…c562fa) has that fix and the faster register handling (`patch_reg_block.py`). Not run on a console yet.
- **The PS5 code runs in Ubuntu** (`port/linux/`): `run.sh build`, `play.sh N MINUTES GAP`, and `pic.sh` for the PS5's own Vulkan renderer on a software driver, with no window. With the old `GetExitCodeThread` put back it stops exactly as test1 did (address -2, call at 0x003CB1D6, same stack). It also found a hang test2 would have had: the hand-written audio section called translated functions without the register block.
  Checked there: two copies from start-up to kickoff and 3 more minutes of play each with no crash; one copy with pictures through intro, menus, coin toss, kickoff and plays, all drawn correctly. Not covered there: the console's graphics driver, 16 KB pages, thread-local access, thread priorities, speed.
- **Open, rare:** at start-up a pad request kept on the main thread's stack can complete after its function returned (0x004DFCBE calls a leftover return address, 0x00039480). Seen in 3 PC logs and 1 Ubuntu run; the call is refused and play goes on.
- Every game register was a thread-local variable of its own, and thread-local storage is a function call on the PS5: nine lookups in an average translated function. The registers are now one block handed to each function by pointer (`patch_reg_block.py`, `reg_block_gen.py`, build setting `RECOMP_REG_BLOCK`, on Windows too). In three files compiled for the PS5: 14,089 lookups before, 0 after; 45% fewer instructions; half the memory operands.
- Settings: `2k28.cfg` beside `eboot.bin`, NAME=value lines (`PORT_FPS_METER`, `PORT_FPS`, `PORT_SCALE`).
- 60 fps there is a goal, not a result: nothing has been measured on a console.

### Build 0.5 (2026-12-29): the hub, real settings, two speed fixes

**test2 ran on the owner's PS5** ("worked amazing, some drops to 40 fps in action bits"). No log from that run was seen.
Builds are no longer called test: this one is **0.5** (`port/ps5/out/SOFTDRINK-2K28-PS5-0.5.zip`).
**0.5 ran on the owner's PS5 on 2026-12-29: "smooth at 60"** (their answer; no log or counter photo was seen, and which
resolution they played at is not known).

- **The hub** (`port/ps5/hub/`): the owner's Hub Kit (`Source Code/THE HUB`), its drawing code unchanged, drawn with Dear
  ImGui 1.92.5 through the Vulkan device's overlay hook, before the game starts. Pages: Home, Install, Settings, Saves,
  Controls, About (no Trophies: an original Xbox game has none). `PORT_HUB=0` in `2k28.cfg` skips it.
  - **Install** finds Xbox disc images on USB drives, in `/data/SOFTDRINK2K28`, the app folder and `/data` (XISO, or a
    dump with the video partition in front), reads their file tables, and copies the game into `GameData`, `default.xbe`
    last. An image is offered only when its `default.xbe` has the SHA-256 this program was translated from. The ISO is
    only read. Checked against the owner's ISO, read-only: 19 files, 6.8 GB, and the copy is byte-for-byte the folder the
    port has been run from.
  - **Settings** are written to `/data/SOFTDRINK2K28/settings.cfg`: `PORT_LINES` 480/720/1080/1440/2160 (default 1440),
    `PORT_AA` 1/2/4 (1: off), `PORT_ANISO` 1/4/8/16 (16), `PORT_FPS` 60/30, `PORT_FPS_METER`, `PORT_PERF_LOG` (the console's
    sampling profiler into `logs/ps5.log`).
  - **Saves**: back up and restore `UserData` and `TitleData` (`/data/SOFTDRINK2K28/SaveBackups`), and import the game's
    save folder `53450030` from a USB drive or `/data/SOFTDRINK2K28/Import` (a backup is made first). Whether the game
    accepts a save signed on another console is not known.
- **The picture** (`patch_vk_frames_target.py`): any height in lines, drawn natively at that size; multisampling with the
  picture resolved when it is shown, copied to a texture or read back; the target can be made again after the hub.
  (FSR 1 came with the second issue, below.)
- **Speed, 1: two frames in flight.** Every frame used to end with a wait for the GPU. Each of two sets now holds what a
  frame writes; a frame is waited for when its set comes round again. `RECOMP_VK_FRAMES=0` restores the wait.
- **Speed, 2: host priorities** (`patch_host_priority_ps5.py`). The game keeps a thread at idle priority (0x359B0) that
  loops over its background jobs without waiting: about 12 million scheduling points a second. On the PS5 it ran round
  robin at 700 like the main thread, so the main thread coming back from a wait queued behind it. Title threads now get
  668 (time critical), 680 to 695, 700 (normal), 705 to 720, 732 (idle).
- **Profile in Ubuntu** (`LX_PROF`, `port/linux/prof.py`), during plays on this PC: drawing thread 4.1 ms a picture (about
  1.5 ms of it the port's own code), the game's main thread about 1.2 ms. Neither is near 16.7 ms, which is why the two
  fixes above are about waiting, not about work. What the PS5 itself measures is not known until 0.5 is run there.
- **The Ubuntu copy** now has a screen nobody sees (`LX_WINDOW`, VK_EXT_headless_surface), so the swap chain, the hub and
  the composed picture run as on the TV: `port/linux/hub.sh NAME "KEYS"` drives the hub with a scripted controller and
  saves pictures. lavapipe has 1 and 4 samples a pixel, not 2: **2x anti-aliasing has not been drawn anywhere yet**.
- **Open:** this program plays one exact `default.xbe`. The owner's ISO is 6.8 GB; the mod's README gives 7.3 GB for
  v0.10 Full, so an ISO built today with 2K5 Mod Studio may carry a different program, which the hub will refuse.

### Build 0.5, second issue (2026-12-29): PlayStation buttons, FSR 1, a CRT filter, the new counter

The owner ran the first 0.5 at 4K with everything up and called it smooth at 60. This issue keeps the name 0.5 and adds
what they asked for next. The app is now called **NFL 2K28** on the home screen; the zip is `NFL-2K28-PS5-0.5.zip`.
(`port/ps5/out`, 72,286,793 bytes, 44 files, eboot.bin SHA-256 `8acbec4c...0593e3`; the first issue's zip is kept beside it).

- **PlayStation button pictures.** The game draws every button prompt from two small sheets of 32x32 pictures (128x128
  for the menus, 128x64 on the field; texture ids `7e406507...` and `5a1658a0...`, found with `RECOMP_TEXTURE_DUMP_DIR`).
  `port/ps5/tools/make_ps_buttons.py` draws the same two sheets four times as sharp: glossy black plastic in the look
  of the game's own buttons, white symbols, each where the game's picture sits (`ps_buttons.json`: cell, centre, size,
  numbers only). No game pixel is read or shipped. A is Cross, B Circle, X Square, Y Triangle, the triggers L2 and R2,
  white R1, black L1, Start is OPTIONS, Back the touch pad, the stick clicks L3 and R3. It ships as a texture pack
  (`mods/playstation` in the app); `patch_texpack_setting.py` lets the program name the packs after the hub closes
  (`texture_pack_configure`), since the environment cannot be changed once threads run. Setting: Button Prompts,
  PlayStation (default) or Xbox.
- **Presentation effects** (`patch_vk_post.py`): the Vulkan device copied the picture to the TV's image with one blit.
  A host can now put one or two GLSL fragment shaders in between (`d3d8_vk_set_post`): a scaling pass into an image the
  size of the picture's place on the TV, and a final pass onto the TV's image. They are compiled on the console when
  first used; if one does not compile the picture is copied as before. `port/ps5/post_fx.c` uses it for:
  - **FSR 1**: AMD's own `ffx_a.h` and `ffx_fsr1.h` (MIT, `port/ps5/third_party/fsr1`, unchanged; `fsr1_text.c` is the
    same text as C strings). EASU scales up, RCAS sharpens. Only when the picture is smaller than the TV's.
  - **Sharpness** (Off, Low, Medium, High): RCAS alone, at any resolution.
  - **CRT filter** (Off, Flat, Curved): 480 scan lines drawn by a beam that is narrow in the dark and wide in the light
    and carries the same light either way, an aperture grille of about 640 phosphor triads across, a little light
    scattered in the glass; Curved adds the bulge, rounded corners and darker edges. Written for this port.
  With Resolution at the TV's own, Sharpness off and no CRT filter (the defaults on a 4K TV) none of this runs: the
  picture takes the same path as in the first issue.
- **The frame counter** is drawn by the hub's ImGui over the finished picture (`port/ps5/hub/hud.cpp`), not into the
  game's picture: Basic is the rate in a small dark tile; Advanced adds milliseconds, a graph of the last 240 pictures
  against 16.7 ms, the resolution drawn, the TV's and what scales between them, anti-aliasing, filtering, 1% low,
  the slowest picture, the drawing thread's work and its wait for the GPU, draw calls. `frame_meter.c` still measures.
- **Home screen**: `tools/make_ps5_art.py` makes `sce_sys/icon0.png` (512x512) and `pic0.dds`/`pic1.dds` (3840x2160
  BC7, packed by the script itself, mode 6; Pillow reads it back at 47 dB) from the owner's pictures in `port/ps5/art`.
  **The logo in place of the name is not done**: no file was found that makes the PS5 home screen show a logo for a
  homebrew app; store games get theirs from PlayStation's servers.
- **Defaults**: 4K, FSR 1 for when the Resolution is lowered, Sharpness off, CRT off, PlayStation buttons, Basic counter.
- **Checked in Ubuntu** (lavapipe): 720p to 1080p through FSR 1 from the intro to a kickoff and two minutes of plays;
  the curved CRT the same way; the flat CRT on a 3840x2160 screen; RCAS alone; the hub's new rows; hub to game with the
  counter. The PlayStation pictures show in the menus, on team select and on the play-call screen. Toolkit suite:
  688 tests, the same 4 old failures. **Not checked on a PS5**: any of the above, and 2x anti-aliasing still.

### Build 0.5, third issue (2026-12-29): the other game modes

The owner's report on the second issue: an exhibition game plays, but MyNFL answers "starting a new game mode will lose
any unsaved data" and goes back to its options, and MyCareer's draft ends the game. Their logs (no `[CRASH]`: the game
itself asked to leave, `HalReturnToFirmware`, after a run of `[ESP]` and `[RET]` lines) and the Ubuntu copy agree line
for line. None of it is about saving: in every case the translator had missed mod code, the game ran half a routine,
the stack was left wrong and every caller up to the main loop returned early. Six shapes, found one after another by
walking MyNFL and MyCareer in the Ubuntu copy:

- **Calls in disguise** (`patch_ret_jump_wide.py`, the runtime header). The mod calls a function by pushing a return
  address and "returning" into the function. `0x002BF8A0` (MyNFL start) and `0x002BCF60` do it behind a retail
  function's first jump, so the call was not "into detour code"; `0x015E548E` does it into the middle of a retail
  function from a detour with a frame of its own, so the stack pointer comes back below the return address, not at it.
- **A return address written over** (same patch): `mov dword ptr [esp], K; jmp F` at `0x01563035`, `0x015638A1`,
  `0x0152AF43`: the wrapped function returns into the wrapper's second half, which jumps on to the call site. Every
  simulated game goes through one ("draft preparation failed" after the season before the draft).
  The rule for both is now one function, `recomp_ret_jumped`, asked after any call whose last `ret` went elsewhere
  than the call site; `tools/recomp/test_ret_jump.py` compiles and runs all the shapes.
- **Mod code in data** (`close_targets.py --original`). The mod's rewritten player generator (`0x000E6780`, used by the
  draft) ends with a jump to `0x004F5082`: 178 bytes of code written over a table in `.rdata`. The function finder
  took `.rdata` for data and the lifter made an empty stub. Helpers kept in a read-only block of the mod's (classic
  teams, `0x01509980`) had the same fate. A direct branch from code into bytes the mod changed in a data section, or
  into any block of the mod's, now gets an entry when clean code starts there.
- **Hooks reached only through pointers worked out at run time.** `gap_sweep.py` took `pushfd`, `pushal` and the
  like for signs of data, passed over the start of such hooks and guessed a function a few bytes in (`0x014DF2B3`,
  the franchise autosave hook; the guesses also hid the wrappers' second halves from `close_targets.py`, which now
  looks past them). In the mod's own code those instructions are allowed. `analysis/seed-observed.json` takes
  addresses a run asked for and did not find (`[ICALL] Failed to resolve VA ...` in any log, a player's included).
- **Mod code in the executable's header** (`patch_header_code.py`, `close_targets.py`): three pieces of code sit in the
  spare room of the header's page (`0x00010A10`, `0x00010B40`, `0x00010CAC`). The first is called in every game, an
  exhibition included: it was an empty stub all along, which nobody had noticed (found by the new `[STUB]` line). The
  lifter now reads the header's page, and a function may end at its `ret` when a branch leaves for separate code.
- **Tables of jumps** (`patch_jmp_thunk_lookup.py`, kernel_bridge.c): the mod's pages go through `jmp` entries five
  bytes apart (`0x01620A20`), reached by arithmetic. The last-resort lookup now follows a `jmp` (or `push imm; ret`)
  found at an unknown address to the function behind it, and says so once (`[THUNK]`).

**So that the next one shows in a log**: an `[ESP]` line says where the last `ret` went and from which slot; a stub
that is reached prints `[STUB] the game went to 0x...` once (`reg_block_gen.py` adds the call); `port/linux/trace.c`
and `trace.sh` follow one translated function in the Ubuntu copy (`LX_TRACE_FN`). `port/relift.sh` takes `NOLIFT=1`
(analysis only), `NOSWAP=1` (leave the result in `port/gen-next`) and `NOBUILD=1` (no Windows build).

Walked in the Ubuntu copy on the final build, with no `[ICALL]`, `[STUB]` or stack warning left other than the known
ones (`sub_000162F8`, `sub_00373630`, `sub_014D9FD8`, `sub_01546172`, a `+560` after `sub_0152AF3D` where the rest of
the caller runs inside the rule, `0x00039480` at start-up): MyCareer through the simulated season (a Super Bowl
result), Create Player (the mod's own pages), the draft (drafted in round 3) to the MyCareer hub, and Play Next Game
to the coin toss; MyNFL from the options to the franchise page; an exhibition game from boot through two minutes
of plays. On the build before the header code went in: MyNFL's whole preseason simulated (three results), a practice
scrimmage from inside it onto the field; NFL Moments into a play; saving a VIP. Not walked: Situation, 2-Minute Drill,
Tournament, a full game inside MyNFL or MyCareer, and everything past each mode's first pages. Toolkit suite: 688
tests, the same 4 old failures.

The zip is `port/ps5/out/NFL-2K28-PS5-0.5.zip` again (75,891,586 bytes, eboot.bin SHA-256 `c599e11f...9b6aa4`,
symbols `~/ps5/elf/0.5-third.elf`; the second issue's is kept as `NFL-2K28-PS5-0.5-before-modes-fix.zip`). The
translated code is a little smaller than before: the check after each call is a test and a call, not the whole rule.

### Build 0.5, released (2026-12-29)

The owner's answer on the third issue: all working on their PS5. What was added for the release, with one change to
the program since the build they played (the Controls page's wording, which still said the game shows Xbox buttons):

- `README.md`, `RELEASE-NOTES-0.5.md`, `LICENSE` (MIT, for this project's own code) and `THIRD-PARTY.md`.
- `port/ps5/licenses`: the licence texts of everything linked or shipped, copied into the app as `licenses/` with a
  `NOTICE.txt`. Two things decide the app's licence as a whole: the start-up code and C++ runtime it links
  (`app_crt.cpp`, `app_cpp_runtime.cpp` from ps5-native-app-boilerplate, through ps5-plume-triangle) and the generator
  of `sce_module/libc.prx` are GPL-3.0-or-later, and the APU and NV2A register code in xboxrecomp is LGPL-2.1-or-later
  from xemu. So the app is GPL-3.0-or-later as a whole and a release needs its source published with it. zlib 1.3.2
  is linked too (the driver uses it).
- `port/ps5/READ ME.txt`, at the top of the zip.
- `.gitignore`: the game, the ISO, executables, the lifted code, saves, logs, build output and the owner's art.
  There is still no repository.
- The zip: `port/ps5/out/NFL-2K28-PS5-0.5.zip`, 75,949,256 bytes, 62 files, eboot.bin SHA-256 `25fca34d...07d2a5`,
  made from the app's own files by name (the output folder now also holds a folder of the owner's with older builds).
  The zip they played is kept as `NFL-2K28-PS5-0.5-tested-on-console.zip`.
- The source is public at `github.com/elripalda/2K28-PS5` (the owner asked for it). In it: this project's code, the
  toolkit as this build uses it and the few Def Jam PS5 files it needs (`recomp/defjam-ps5`), addresses and hashes
  under `analysis/`. Not in it: any ISO, executable, game file, lifted code, save, log or build output; the app's
  pictures (`port/ps5/art`, `sce_sys`, the hub's cover and logo); the rest of the Def Jam port; the toolkit's
  synthetic test `.xbe`. Scripts that held this PC's paths now find the project folder from their own place.
- The hub's DualSense button icons are "PS5 Button Icons and Controls" by Zacksly, CC BY 3.0 by the author's statement
  on the pack's page (the local copy has no licence file); they are credited in the README, `THIRD-PARTY.md` and the
  app's `NOTICE.txt`.
- The README says first that there are zero game files and that the player makes the ISO with 2K5 Mod Studio, and
  points to RecompStore as the easiest install. The store had no page for PPSA92028 on 2026-12-29, so the badge links
  to the store's front page.

- The README's banner (`docs/banner.png`, 2000x560) is drawn by `port/ps5/tools/make_banner.py`: the owner's logo, "PS5"
  set to the logo's height and lean, and the build number from `PORT_VERSION` in a bar that carries on from the logo's.
  Run it again when the version changes. The logo itself stays out of the repository; the banner holds it as a picture.

### Build 0.5.1 (2026-12-29): contracts, the owner's page, saving over a save, the player card

Reports on 0.5: the owner's (re-negotiating a contract and MyNFL Status end the game) and one passed on from a player
on a PS5 Pro, firmware 14.42 (about 30 minutes of play, "crashed a few times", and the player card hangs on a black
screen; no log came with it). All three named faults reproduce in the Ubuntu copy. A fourth turned up while checking
saves.

- **Contracts and MyNFL Status** (`patch_push_ret_split.py`, the lifter). Both pages call the retail function at
  `0x0006C080`, which the mod hooks with a jump to `0x01577F0B`:
  `test ecx, ecx / je L / cmp dword [0x14FF750], 0 / jne L / mov eax, [ecx+0x100] / push 0x0006C08A / L: ret`.
  `push K; ret` is the mod's way of jumping, and the lifter knew it, but only inside one block: here two branches
  return through the same `ret`, so it begins a block of its own. The address was pushed, the `ret` took it for a
  return address, nothing ran `0x0006C08A`, and the caller got its stack back 4 bytes low (`[ESP] after sub_0006C080
  ... the last ret went to 0006C08A`); the game left through its own exit a moment later. The pair is now found in
  the function's whole list of instructions. `push_ret_left.py` reads the generated C for any pair still left as
  written: two before (this one and `0x0160426D`), none after.
- **Saving over a save** (`patch_posix_root_dir.py`, kernel_file.c). Before it writes over a save the XDK deletes the
  old one: it lists the save's folder and opens each file by its bare name with the folder's handle as
  `RootDirectory`. The Win32 backend resolved that; the POSIX one (PS5, Linux) gave "EXTRA" to the path translator
  as a whole path, so the delete failed and the game said "there are less than 0 blocks available" and kept the old
  save. A first save always worked; every later save to the same name did not. Marking a folder for deletion also
  removed nothing (`unlink` on a folder); `rmdir` is tried now.
- **The player card** (`analysis/seed-observed.json`). `[ICALL] Failed to resolve VA 0x015EF418`: the card page's
  handler is a GCC function with a stack-realigning start (`push edi / lea edi, [esp+8] / and esp, -16 / push
  [edi-4] / push ebp / mov ebp, esp`), named only by the page's descriptor at `0x015F3248`. The function finder took
  the `push ebp` in its middle for a start and the gap sweep made a three-instruction guess of the bytes before it,
  two bytes early, so no function began at the real entry; and the descriptor itself lay inside another guess, so
  the pointer scan never read it. Two scans for the same kind of miss:
  `entry_pointer_census.py` (every aligned word and every immediate that points into the mod's code where no
  function starts, and what the bytes there look like) found two more, the second entries of two hand-written
  routines (`0x014E1C63`, `0x014E1CCF`); `jt_mod_arms.py` (jump tables of the game's own that the mod points at its
  code) found two tables, `0x00320C28` (the card page chosen by the player's position: arms `0x0150C0BC`,
  `0x0150C0CD` and the game's own `0x00320C16` after them) and `0x0034C6AC` (arm `0x0034C4FB`), where the lifter
  stops listing arms at the first one outside the function and the rest go through the run-time lookup. All seven
  addresses are seeds now.

What was looked for and not found: uncovered stretches of the mod's code blocks are data (pointer tables and
strings, next to no calls or returns in them); the `[RET]` lines of a 12-minute exhibition game are returns the
rule already handles (`sub_0155D5F3` drops a frame and returns to `0x000E8B25` on purpose). The crashes in play that
the PS5 Pro report mentions did not show in that game; they need the player's `logs` folder.

Walked in the Ubuntu copy on the final build, with no `[ICALL]`, `[STUB]`, `[ESP]` or `[RET]` line from any of it (the two known ones at start-up apart):
MyNFL Status; Roster & Contracts with View Contract, Re-negotiate Contract through an accepted offer (the cap room
and the contract change), Release, Place on Trading Block and Begin Trade; Injured Reserve, Practice Squad, Cap
Management, Team Needs, Trades and Player Progress; the player card from the roster for thirteen positions (T, QB,
FB, RB, TE, LB, EDGE, DT, G, C, WR, SS, P), its Career, Awards and Contract tabs and the helmet button, and from
Injured Reserve and Player Progress; Save MyNFL to a new name, then over that save twice ("successfully saved", the
files' times change). Not walked: cards for CB, FS and K, VIP and playbook saves over old ones, and none of it on a
console. Toolkit: 691 tests, the same 4 old failures; `test_push_ret_split.py` fails before the patch and passes after; the file backend has no test
of its own, the save over a save in the Ubuntu copy is its check.

The lifter change alone moved two lines of generated C (`recomp_0116.c`, `recomp_0120.c`); the seven seeds add nine
functions (62,049) and shift 43 files. PS5 build: 0 errors, 412 imports as before, `eboot.bin` 114,718,621 bytes,
SHA-256 `c5d1a24e...483ef9`, symbols `~/ps5/elf/0.5.1.elf`. The zip is `port/ps5/out/NFL-2K28-PS5-0.5.1.zip`,
73,962,705 bytes, 62 files, SHA-256 `d1100378...989177`, made by the new `port/ps5/tools/make_zip.py` (the app's
own parts by name, and it stops if a game file would get in); against 0.5's zip only `code.bin`, `eboot.bin` and
`READ ME.txt` differ. `PORT_VERSION` is 0.5.1, the README, its banner and `RELEASE-NOTES-0.5.1.md` say so. Published on
2026-12-30 at the owner's word, before any console result: the source on `main` and release `v0.5.1` with the zip. RecompStore
has a page for the app now (`recompstore.com/game/PPSA92028`), so the README's badge links to it.

### Build 0.5.2 (2026-12-30): the sound mix, a polling loop, and what the reports were

Reports passed on by the owner after 0.5.1 went out (the store still listed 0.5): a player on a PS5 who can neither
delete a save nor save over one (two photos: "deleting ... failed" and "less than 0 blocks available"); a player on a
base PS5, firmware 14.42, for whom the commentary is too quiet whatever the settings and the frame rate drops with a
zoomed-out camera; crashes in MyCareer and MyNFL; and a wish for more stability and speed in general. No log came
with any of it. Everything below was done in the Ubuntu copy.

**What turned out to be 0.5.** Deleting a save and saving over one both go through `XDeleteSaveGame`, the fault
0.5.1 fixed (`patch_posix_root_dir.py`); the two photos show exactly its messages. Checked on 0.5.1: Delete from
Options, Load / Save ("deleted ... successfully", the folder is gone); saving over a MyNFL save, a MyCareer save and a
VIP file. No crash was found in either mode: MyCareer as an undrafted free agent (create player, choose team, sign)
to the hub, every hub entry (schedule, practice settings, the card, upgrades, trade + release, the five Around the
League pages, settings, save), one whole game as a starter (0-0 after overtime) and back to the hub with the result
and 25 XP; MyNFL from a save through one whole game (3-0) to the schedule with its box score, Gameplan (depth chart,
playbook manager, coach's card, coach gameplan), weekly preparation (scouting's four pages, set schedule, add
to a day), a simulated preseason, season and playoffs, and the whole offseason with each period opened: retirements
(talk him out of it), re-signings (an offer), the free-agent wire (an offer), the combine (scouting hours), the draft
(simulated to the pick, a player drafted, the CPU finishing it), undrafted free agents (an offer accepted), into the
second season's schedule. `monkey.sh` (scratchpad) pressed random buttons into five runs, about 10,700 presses over
two hours, from the main menu, the MyNFL hub, the MyCareer hub, weekly preparation and the offseason list, and saved
the screen at every new kind of warning line: none ended a run. The lines it met are returns the rule handles and five
helpers that leave a value on the caller's stack on purpose (the mod replaces a `push imm32` by a call to a routine
that ends `pop eax / push value / jmp eax` or `xchg [esp], eax / jmp eax`: `sub_014EE9E3`, `sub_01564C80`,
`sub_014EEA70`, `sub_01546100`, `sub_01569FA0`; the `[ESP]` line reads "-4 beyond the return address" and the
`ret` went to the call site). The reported mode crashes match the three 0.5.1 fixed. Runs here end after an hour by
`lxl.sh`'s own watchdog (`RECOMP_WATCHDOG_SECS=3600`), which is not a fault.

**The commentary** (`patch_apu_hrtf.py`, `patch_apu_fold.py`; `RECOMP_APU_LEVEL=<seconds>` from
`patch_apu_level_span.py` is what measured it). With everything but TV Broadcast Volume at 0, one voice is left: 2D
voice 0x46, sent to the front right and the centre mixbins and to nothing else (raw volumes `0:FFF 1:30A 2:2B8`); the
slider moves its gain (65 to 100: 0.143 to 0.177). So the setting works; the balance around it was wrong, in two ways.

- The game gives every 3D voice (crowd, field) a head-related filter through `NV1BA0_PIO_SET_VOICE_TAR_HRTF` (364
  voice frames with a filter set in one five-second report, none without). The toolkit carries xemu's filter but had
  it off in its settings stub; xemu has it on by default. Unfiltered, the 3D voices carried about four times the
  energy (6.2 dB: 1,275 to 1,362 a report in each of mixbins 6 and 7, against 320 with the filter) and the output sat at
  full scale for 13 to 19 seconds of each eight to ten minutes. The filter also has two outputs, one an ear, and the
  mix took the left one for every send, so every 3D voice was in the middle; the four HRTF mixbins are 6, 8, 7, 9
  (left, left, right, right), and each pair now takes its own ear. `RECOMP_APU_HRTF=1`, set by the port.
- The DSP is a stub, and the mixdown that stands in for it puts even mixbins left and odd ones right: the centre (2)
  in the left channel only, the subwoofer (3) in the right only, the reverb send (10) dry on the left. This game pans
  its 2D voices itself over five speakers whatever the console's speaker setting (the raw sends of voice 0x49 move
  through front left, centre, front right and the rears) and leaves the fold to the sound chip.
  `RECOMP_APU_MIXDOWN=fold` folds the six speaker bins and the 3D voices' four to two channels (centre and rears at
  0.7071, subwoofer at 0.5) and leaves the effect sends out.
- `RECOMP_APU_GAIN=1.4` gives back 3 dB of what the filter took, with a soft knee above three quarters of full scale
  in place of the hard clip (a quotient, not `tanhf`: the first version made the PS5 program import a 413th symbol).

Measured on recordings of the output (`RECOMP_APU_PCM`, never kept), each over minutes of play in an exhibition game:
before, RMS -23.3 dB left and -25.4 right, peaks at full scale, the two channels 0.91 alike; after, -26.5 and -25.1,
peak -0.9 dB, nothing at full scale, 0.003% of samples above the knee, 0.33 alike. The commentary gains 2.3 dB from
the fold and 2.9 from the gain; the crowd loses 6.2 and gets 2.9 back. The voice thread costs 4.9% of one of this PC's
cores with the filter on. Nobody had listened to it when it was published; see the console result below.

**The polling loop** (`patch_ac97_ack_owned.py`, `port/src/hooks/ac97_bm.c`). `fault_handler` was 5.5% of the
drawing thread in a profile. Counting what it answers (`g_port_fault_count`; with `LX_STATS=1` the busiest registers
and the code that touched them): nine AC'97 bus-master control registers, each about 3,000 times a second. The thread
that runs the game's graphics commands clears their reset bit on every pass of its loop, for titles whose reset
handshake waits on plain memory; this port traps those two pages (a reset written there never reads back set), so
every read was a signal: about 30,000 a second in play, 200,000 to 440,000 a second in the menus and during
start-up. The port now tells the runtime it owns the pages (`g_ac97_cr_owned`) and the loop leaves them alone: 2,000
to 8,000 a second are left, the game's own (DirectSound on the APU, Direct3D on PGRAPH). `PORT_AC97_POLL=1` brings
the polling back. Frame rate could not be compared here (three copies drawing in software share the cores, and the
two builds side by side gave 12 to 16 and 9 to 15 pictures a second in different scenes); the system time of the
thread fell by 0.7 s in 40 s. On a console the saving is the signals themselves; it has not been measured. The PS5's
heartbeat line printed a counter that this path never moved ("traps 0"); it prints the real one now.

**Looked at and left alone.** Texture memory (`patch_texture_age.py`): the cache holds 250 to 600 textures of about
25 to 66 MiB in play, about 75 new ones a minute; full, a few hundred MiB. The growth of the Ubuntu copy's memory in
play (1.9 to 2.8 GB) is the software renderer's own: 1.7 GB anonymous, against 147 MB for the console's memory. A
`[TEX]` line now reports the cache every 30 seconds, and `RECOMP_TEX_IDLE_SECS` releases unused textures (off unless
set; a game at 45 s drew correctly). The frame-rate drop with a zoomed-out camera could not be measured without a
console; a player's `logs/2k28.log.err` has the rate and the GPU's waits every two seconds.

Toolkit: 691 tests, the same 4 old failures. PS5 build: 0 errors, 412 imports as before, `eboot.bin` 114,726,845
bytes, SHA-256 `36391d21...32cabc`, symbols `~/ps5/elf/0.5.2.elf`. The zip is `port/ps5/out/NFL-2K28-PS5-0.5.2.zip`,
73,968,246 bytes, 62 files, SHA-256 `89c370a6...fecec2`; against 0.5.1's only `READ ME.txt`, `2k28.cfg`, `code.bin`
and `eboot.bin` differ. `2k28.cfg` lists the four switches that put each change back. Published on 2026-12-30 at the owner's
word ("release a patch"), before any console result: the source on `main` and release `v0.5.2` with the zip. RecompStore's
page still listed 0.5 that day.

**Console result (2026-12-30, after publication).** Asked how 0.5.2 sounds on their PS5, the owner answered "Sounds
right". So the build starts and runs on a console, and the new mix (the filter on the 3D voices, the fold, the gain)
is right by ear there. That is all this result says. It does not give the console model or firmware, what was played
or for how long, and it says nothing about the frame rate, the effect of the polling change, saves, or the two modes:
those still have no console result for 0.5.2. Whether it settles the quiet commentary for the player who reported it
is not known.

### Frame counter

On by default on both (`PORT_FPS_METER=0` hides it; `port/src/frame_meter.c`): rate, average milliseconds, longest of the last 120 pictures, 1% low over 1,000, milliseconds the drawing thread worked, draw calls, and a graph with a line at 16.7 ms. WORK well under 16.7 while the rate is below 60 means the game's own code is late, not the drawing.

## 7. Notes

- **PS5 build:** clang needs `-fwrapv`. Without it the sign of a negated 0x80000000 comes out wrong (checked with clang -O2). `port/ps5/gen.sh` passes it.
- **Prior work:** `BeyondTomrrow/2K5Remade` on GitHub is a Windows recompilation of the same game, built on a fork of the same toolkit. Its notes say it plays full games with SOFTDRINK v0.4/v0.5 by interpreting the mod's changed functions, and list v0.10 as not supported (its issue 25). It has no licence, so no code was taken; its published list of function starts was compared with ours (417 of 447 already found, 12 more added after checking the bytes). `TGP482/BLACK-XBERecomp` (MIT) is a polished example for another game.
- The launcher should check the XBE hash above before running a lifted build.
- Open questions for the owner: the toolkit is partly LGPL-2.1+, Def Jam's MihawkGen is GPL-3.0, and a compiled app contains translated game and mod code.
- `lift/`, `disc-modded/`, `analysis/*.xbe`, `port/save*`, `port/logs` and the generated C must stay out of any git repository. `.gitignore` lists them.
