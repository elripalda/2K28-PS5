#!/bin/bash
# In Ubuntu, after run.sh build and pic.sh: trace.sh NAME... | trace.sh off NAME... -- builds those translated files (recomp_0024 ...)
# with -finstrument-functions so that LX_TRACE_FN (port/linux/trace.c) can follow them, and links game-vk again.
P="$(cd "$(dirname "$0")/../.." && pwd)"; T="$P/recomp/defjam-ps5/tools/xboxrecomp"; B=~/ps5/build/lx; . ~/ps5/host/env.sh
D="-DXBOX_RUNTIME_BASE=0x01680000u -DRECOMP_ESP_CHECK -DRECOMP_FELL_OFF_LOG -DRECOMP_RET_TRACK -DRECOMP_CAVE_BASE=0x014BA000u -DRECOMP_REG_BLOCK -DXBOX_GUEST_CPU_POSIX -DXBOXRECOMP_HAVE_SDL3=1"
CF="-c -O1 -g1 -w -std=gnu11 -march=znver2 -fno-strict-aliasing -fwrapv -ffp-contract=off -D_GNU_SOURCE $D"
X="-finstrument-functions"; [ "$1" = off ] && { X=""; shift; }
for n in "$@"; do clang-18 $CF $X -I$B/gen $B/gen/$n.c -o $B/obj/$n.o && echo "$n ${X:-plain}" || exit 1; done
clang-18 $CF -I"$P/port/src" -I$B/gen -I"$T/src" -I"$T/src/platform" -I"$T/src/kernel" -I"$T/src/d3d" -I"$T/src/nv2a" -I"$T/src/input" -I"$T/src/audio" -I"$T/src/apu" -I"$T/include" -I$B/sdl/include "$P/port/linux/trace.c" -o $B/vk/trace.o || exit 1
bash "$P/port/linux/pic.sh" | tail -1
