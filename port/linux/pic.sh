#!/bin/bash
# In Ubuntu, after "run.sh build": pic.sh -- links ~/ps5/build/lx/game-vk, the same program with the PS5's Vulkan renderer (d3d8_vk.c).
P="$(cd "$(dirname "$0")/../.." && pwd)"; T="$P/recomp/defjam-ps5/tools/xboxrecomp"; B=~/ps5/build/lx; . ~/ps5/host/env.sh; J=${JOBS:-6}; S=~/ps5/src; mkdir -p $B/vk
if [ ! -f $B/gl/lib/libglslang.a ]; then cmake -S $S/glslang -B $B/glb -G Ninja -DCMAKE_C_COMPILER=clang-18 -DCMAKE_CXX_COMPILER=clang++-18 -DCMAKE_BUILD_TYPE=Release -DENABLE_HLSL=ON -DENABLE_OPT=OFF -DENABLE_GLSLANG_BINARIES=OFF -DGLSLANG_TESTS=OFF -DBUILD_SHARED_LIBS=OFF -DCMAKE_INSTALL_PREFIX=$B/gl > $B/gl.log 2>&1 && ninja -j $J -C $B/glb install >> $B/gl.log 2>&1 || { tail -8 $B/gl.log; exit 1; }; fi
I=(-I"$T/src" -I"$T/src/platform" -I"$T/src/kernel" -I"$T/src/d3d" -I"$T/src/nv2a" -I"$T/include" -I"$P/recomp/defjam-ps5/ps5/shaderc/include" -I$S/Vulkan-Headers/include -I"$P/port/src" -I$B/sdl/include -I$B/gl/include)
F="-c -O2 -g1 -w -march=znver2 -fno-strict-aliasing -fwrapv -ffp-contract=off -D_GNU_SOURCE -DXBOX_RUNTIME_BASE=0x01680000u -DRECOMP_REG_BLOCK -DLX_VK"
clang-18 $F -std=gnu11 "${I[@]}" "$T/src/d3d/d3d8_vk.c" -o $B/vk/d3d8_vk.o || exit 1
clang-18 $F -std=gnu11 "${I[@]}" "$P/port/linux/host_linux.c" -o $B/vk/host.o || exit 1
clang-18 $F -std=gnu11 "${I[@]}" "$P/port/ps5/post_fx.c" -o $B/vk/post_fx.o || exit 1
[ $B/vk/fsr1_text.o -nt "$P/port/ps5/third_party/fsr1/fsr1_text.c" ] || clang-18 -c -O1 -w "$P/port/ps5/third_party/fsr1/fsr1_text.c" -o $B/vk/fsr1_text.o || exit 1
clang++-18 $F -DENABLE_HLSL -std=c++17 "${I[@]}" "$P/recomp/defjam-ps5/ps5/shaderc/shaderc_glslang.cpp" -o $B/vk/shaderc.o || exit 1
# the hub: Dear ImGui, its Vulkan backend and port/ps5/hub, as the PS5 build has them
H="$P/port/ps5"; X=(-I"$H/third_party/imgui" -I"$H/third_party/imgui/backends" -I"$H/third_party/stb" -I"$H/hub" -DIMGUI_DISABLE_DEBUG_TOOLS -DIMGUI_DISABLE_DEMO_WINDOWS -DIMGUI_DISABLE_DEFAULT_SHELL_FUNCTIONS)
cxx() { o=$B/vk/hub_$(basename "$1" .cpp).o; [ "$o" -nt "$1" ] && [ "$o" -nt "$H/hub/hub_ui.h" ] && [ "$o" -nt "$H/hub/hub_core.h" ] && [ "$o" -nt "$H/hub/hud.h" ] && return 0; clang++-18 $F -std=c++20 "${I[@]}" "${X[@]}" "$1" -o "$o" || { rm -f "$o"; echo "FAILED $1"; return 1; }; }
fail=0; for f in "$H"/third_party/imgui/imgui*.cpp "$H"/third_party/imgui/backends/imgui_impl_vulkan.cpp "$H"/hub/*.cpp; do cxx "$f" & done; wait
for f in "$H"/third_party/imgui/imgui*.cpp "$H"/third_party/imgui/backends/imgui_impl_vulkan.cpp "$H"/hub/*.cpp; do [ -f $B/vk/hub_$(basename "$f" .cpp).o ] || exit 1; done
mkdir -p $B/app/hub; rsync -rt --delete "$H/hub/assets/" $B/app/hub/; mkdir -p $B/app/mods; rsync -rt --delete "$H/mods/" $B/app/mods/
clang++-18 -fuse-ld=lld-18 -rdynamic -Wl,--wrap=frame_meter_draw -o $B/game-vk $B/obj/*.o $(ls $B/rt/*.o | grep -v host_linux) $B/vk/*.o $B/sdl/lib/libSDL3.a $(ls $B/gl/lib/*.a) -Wl,--start-group $(ls $B/gl/lib/*.a) -Wl,--end-group -l:libvulkan.so.1 -lm -lpthread -ldl > $B/vk.log 2>&1 || { grep -E "undefined|duplicate|error" $B/vk.log | sort | uniq -c | head -20; exit 1; }
ls -la $B/game-vk
