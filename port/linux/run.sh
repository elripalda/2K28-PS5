#!/bin/bash
# In Ubuntu: run.sh build | run.sh SECONDS [NAME=value ...] -- the PS5 code path without a picture (host_linux.c)
P="$(cd "$(dirname "$0")/../.." && pwd)"; T="$P/recomp/defjam-ps5/tools/xboxrecomp"; B=~/ps5/build/lx; . ~/ps5/host/env.sh; J=${JOBS:-16}
if [ "$1" = build ]; then mkdir -p $B/gen $B/obj $B/rt; s=$SECONDS
  if [ ! -f $B/sdl/lib/libSDL3.a ]; then cmake -S ~/ps5/src/SDL -B $B/sdlb -G Ninja -DCMAKE_C_COMPILER=clang-18 -DCMAKE_BUILD_TYPE=Release -DSDL_SHARED=OFF -DSDL_STATIC=ON -DSDL_TESTS=OFF -DSDL_UNIX_CONSOLE_BUILD=ON -DSDL_X11=OFF -DSDL_WAYLAND=OFF -DCMAKE_INSTALL_PREFIX=$B/sdl > $B/sdl.log 2>&1 && ninja -C $B/sdlb install >> $B/sdl.log 2>&1 || { tail -5 $B/sdl.log; exit 1; }; fi
  rsync -rt "$P/port/src/recomp/gen/" $B/gen/; rsync -t "$T/src/kernel/recomp_regs.h" $B/gen/
  D="-DXBOX_RUNTIME_BASE=0x01680000u -DRECOMP_ESP_CHECK -DRECOMP_FELL_OFF_LOG -DRECOMP_RET_TRACK -DRECOMP_CAVE_BASE=0x014BA000u -DRECOMP_REG_BLOCK -DXBOX_GUEST_CPU_POSIX -DXBOXRECOMP_HAVE_SDL3=1"
  export CF="-c -O1 -g1 -w -std=gnu11 -march=znver2 -fno-strict-aliasing -fwrapv -ffp-contract=off -D_GNU_SOURCE $D"
  c() { o="$2"; [ "$o" -nt "$1" ] && [ "$o" -nt "$HDR" ] && return 0; clang-18 $CF "${@:3}" "$1" -o "$o" > "$o.log" 2>&1 || { rm -f "$o"; echo "FAILED $1: $(grep -m2 error "$o.log")"; }; }; export -f c
  export HDR=$B/gen/recomp_types.h; ls $B/gen/*.c | xargs -P $J -I{} bash -c 'c {} '$B'/obj/$(basename {} .c).o -I'$B'/gen'
  export HDR=$T/src/kernel/guest_cpu.h INC="$T"
  R=""; for d in kernel apu audio input usb video nv2a settings platform; do for f in $(grep -oE "[A-Za-z0-9_/]+\.c\b" "$T/src/$d/CMakeLists.txt" | sort -u); do case $f in *test*|*pb_replay*) continue;; esac; [ -f "$T/src/$d/$f" ] && R="$R $d/$f"; done; done
  i() { f=$1; c "$INC/src/$f" $2/rt/$(echo $f | tr / _ | sed 's/\.c$/.o/') -I"$INC/src" -I"$INC/src/platform" -I"$INC/src/kernel" -I"$INC/src/d3d" -I"$INC/src/nv2a" -I"$INC/src/apu" -I"$INC/src/input" -I"$INC/src/audio" -I"$INC/include" -I$2/sdl/include; }; export -f i
  echo $R d3d/d3d8_formats.c d3d/d3d8_combiners.c | tr ' ' '\n' | xargs -P $J -I{} bash -c 'i {} '$B
  for f in ps5/main_ps5.c src/port_common.c src/recomp_manual.c src/frame_meter.c src/hooks/ac97_bm.c src/hooks/nv2a_regs.c linux/host_linux.c; do c "$P/port/$f" $B/rt/port_$(basename $f .c).o -I"$P/port/src" -I$B/gen -I"$T/src" -I"$T/src/platform" -I"$T/src/kernel" -I"$T/src/d3d" -I"$T/src/nv2a" -I"$T/src/input" -I"$T/src/audio" -I"$T/src/apu" -I"$T/include" -I$B/sdl/include; done
  clang-18 -fuse-ld=lld-18 -rdynamic -o $B/game $B/obj/*.o $B/rt/*.o $B/sdl/lib/libSDL3.a -lm -lpthread -ldl > $B/link.log 2>&1 || { grep -oE "undefined symbol: .*" $B/link.log | sort | uniq -c | sort -rn | head -40; grep -m5 "duplicate\|error:" $B/link.log | grep -v undefined; exit 1; }
  echo "built in $((SECONDS-s)) s"; exit; fi
S=$1; shift; mkdir -p $B/run; cd $B/run; export LX_ROOT=$B/run LX_GAME=${LX_GAME:-$HOME/ps5/disc} SDL_AUDIODRIVER=dummy "$@"
timeout -s INT -k 5 $S ../game > out.log 2> err.log; echo "exit $?  ($(wc -l < err.log) lines)"
