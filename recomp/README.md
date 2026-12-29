# recomp/defjam-ps5

What this build takes from two other projects, kept at the paths the build files expect.

- `tools/xboxrecomp`: [xboxrecomp](https://github.com/sp00nznet/xboxrecomp) by sp00nz (MIT, with LGPL-2.1-or-later parts from xemu: see its `NOTICE` and `LICENSES`), as it came with [DefJamFFNY-recomp](https://github.com/vyanhursky/DefJamFFNY-recomp) and its PS5 port, with this project's changes applied. Every one of those changes is a script in `analysis/scripts/patch_*.py`, so they can be read one at a time.
- `ps5/`: the PS5 toolchain file, the shader compiler wrapper, the Vulkan loader generator and three host files from the Def Jam PS5 port (MIT: see `LICENSE`).

No game is in here. The translated code of a game is made on your own PC from your own disc and is never committed.
