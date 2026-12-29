#!/bin/bash
# In Ubuntu: the whole PS5 build. build.sh deps [radv] (once: graphics driver, SDL3, glslang; radv = only the driver) | build.sh app (compile only) | build.sh (game and app folder)
# Everything is made in ~/ps5; the finished app folder is copied to port/ps5/out/PPSA92028.
set -eo pipefail; [ -f ~/ps5/host/env.sh ] && . ~/ps5/host/env.sh; set -u
H="$(cd "$(dirname "$0")" && pwd)"; W=~/ps5; TRI=$W/src/ps5-plume-triangle; PRE=$W/prefix; B=$W/build/app
export PATH=$PATH:/usr/lib/llvm-18/bin; export PS5_PAYLOAD_SDK=$TRI/.deps/native/ps5-payload-sdk; TC=$H/../../recomp/defjam-ps5/ps5/cmake/ps5-toolchain.cmake
lib() { echo "== $1"; cmake -S $W/src/$1 -B $W/build/$1 -G Ninja -DCMAKE_TOOLCHAIN_FILE="$TC" -DPS5_PAYLOAD_SDK=$PS5_PAYLOAD_SDK -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=$PRE "${@:2}" > $W/build/$1.log 2>&1 \
  && ninja -C $W/build/$1 install >> $W/build/$1.log 2>&1 && echo "   ok" || { echo "   FAILED"; tail -15 $W/build/$1.log; return 1; }; }
if [ "${1:-}" = deps ]; then
  mkdir -p $W/build $PRE; s=$SECONDS
  if [ "${2:-}" != radv ]; then
  lib Vulkan-Headers
  lib glslang -DENABLE_HLSL=ON -DENABLE_OPT=OFF -DENABLE_GLSLANG_BINARIES=OFF -DGLSLANG_TESTS=OFF -DBUILD_SHARED_LIBS=OFF
  lib SDL -DSDL_SHARED=OFF -DSDL_STATIC=ON -DSDL_TESTS=OFF -DSDL_EXAMPLES=OFF -DSDL_UNIX_CONSOLE_BUILD=ON -DSDL_VIDEO=ON -DSDL_X11=OFF -DSDL_WAYLAND=OFF
  fi
  echo "== RADV (the PS5 graphics driver)"; bash $TRI/tools/build-radv.sh release > $W/build/radv.log 2>&1 && echo "   ok" || { echo "   FAILED"; tail -15 $W/build/radv.log; exit 1; }
  ls -la $TRI/.deps/native/radv-release/lib/*.a; echo "$((SECONDS-s)) s"; exit
fi
bash "$H/gen.sh" ${JOBS:-18}
cmake -S "$H" -B $B -G Ninja -DCMAKE_TOOLCHAIN_FILE="$TC" -DPS5_PAYLOAD_SDK=$PS5_PAYLOAD_SDK -DCMAKE_BUILD_TYPE=Release -DDEFJAM_PS5_PREFIX=$PRE -DGEN_OBJ=$W/build/gen/obj > $W/build/app-configure.log 2>&1 || { tail -20 $W/build/app-configure.log; exit 1; }
ninja -C $B -k 0 nfl2k28 > $W/build/app.log 2>&1 || true          # package.sh does the real link
grep -E "error:|FAILED:" $W/build/app.log | grep -v "nfl2k28$" | head -20 || true
[ "${1:-}" = app ] && { ls $B/CMakeFiles/nfl2k28.dir/*.o | wc -l; exit; }
bash "$H/package.sh" $B $TRI PPSA92028
# Only the program's own files are replaced: whatever else is in the app folder (GameData, saves) stays.
O="$H/out/PPSA92028"; mkdir -p "$O"; for f in $(ls -A $B/ps5-app/PPSA92028); do [ $f = GameData ] || { rm -rf "$O/$f"; cp -r $B/ps5-app/PPSA92028/$f "$O/"; }; done
[ -d "$O/GameData" ] || cp -r $B/ps5-app/PPSA92028/GameData "$O/"; mkdir -p $W/elf; cp $B/ps5-link/build/llvm-pie.elf $W/elf/latest.elf; du -sh "$O"
