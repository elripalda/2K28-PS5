#!/bin/bash
# In Linux: type-check files with the PS5 compiler. ps5check.sh FILE...
export PS5_PAYLOAD_SDK=$HOME/ps5/src/ps5-plume-triangle/.deps/native/ps5-payload-sdk; cd "$(dirname "$0")/.."; T=recomp/defjam-ps5/tools/xboxrecomp
one() { $PS5_PAYLOAD_SDK/bin/prospero-clang -fsyntax-only -std=gnu11 -march=znver2 -femulated-tls -Wall -Wno-unused-function -Wno-unused-variable -Wno-unknown-pragmas -DXBOXRECOMP_HAVE_VULKAN=1 -DRECOMP_REG_BLOCK -DRECOMP_RET_TRACK -DRECOMP_ESP_CHECK -DRECOMP_CAVE_BASE=0x14BA000u -DXBOX_RUNTIME_BASE=0x01680000u \
 -I$T/src -I$T/src/d3d -I$T/src/platform -I$T/src/nv2a -I$T/src/kernel -I$T/src/apu -I$T/src/input -I$T/src/audio -I$T/src/video -I$T/src -I$T/include -I$HOME/ps5/src/Vulkan-Headers/include -Irecomp/defjam-ps5/ps5/shaderc/include -Iport/src -Iport/src/recomp -I$HOME/ps5/src/SDL/include "$1" > /tmp/ck.$$.$2 2>&1
 echo "$1: $(grep -c 'error:' /tmp/ck.$$.$2) errors, $(grep -c 'warning:' /tmp/ck.$$.$2) warnings"; grep -E "error:" /tmp/ck.$$.$2 | head -8; [ -n "$W" ] && grep "warning:" /tmp/ck.$$.$2 | head -20; }
i=0; for f in "$@"; do i=$((i+1)); one "$f" $i & done; wait
