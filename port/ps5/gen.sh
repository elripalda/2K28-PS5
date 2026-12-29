#!/bin/bash
# In Ubuntu: compile the translated game for the PS5. gen.sh [jobs] -- objects in ~/ps5/build/gen, only what changed.
# Works on a copy inside Ubuntu (the Windows disk is slow from there). Local only: this is code from the player's disc.
P="$(cd "$(dirname "$0")/../.." && pwd)"; J=${1:-16}; B=~/ps5/build/gen; mkdir -p $B/src $B/obj
export PS5_PAYLOAD_SDK=~/ps5/src/ps5-plume-triangle/.deps/native/ps5-payload-sdk
rsync -rt "$P/port/src/recomp/gen/" $B/src/; rsync -t "$P/recomp/defjam-ps5/tools/xboxrecomp/src/kernel/recomp_regs.h" $B/src/; T="$P/recomp/defjam-ps5/tools/xboxrecomp"
export F="-c -O2 -g1 -march=znver2 -femulated-tls -fno-stack-protector -fno-plt -fdenormal-fp-math=ieee -fno-strict-aliasing -fwrapv -ffp-contract=off -ffunction-sections -fdata-sections -std=gnu11 -w -DRECOMP_GENERATED_CODE=1 -DRECOMP_ESP_CHECK -DRECOMP_FELL_OFF_LOG -DRECOMP_RET_TRACK -DRECOMP_CAVE_BASE=0x014BA000u -DXBOX_RUNTIME_BASE=0x01680000u -DRECOMP_REG_BLOCK"
cd $B; s=$SECONDS
build() { o=obj/$(basename "$1" .c).o; [ "$o" -nt "$1" ] && [ "$o" -nt src/recomp_types.h ] && [ "$o" -nt src/recomp_regs.h ] && exit 0
  $PS5_PAYLOAD_SDK/bin/prospero-clang $F -Isrc "$1" -o "$o" > "$o.log" 2>&1 && echo "ok $1" || { rm -f "$o"; echo "FAILED $1: $(grep -m1 'error' "$o.log")"; }; }
export -f build; ls src/*.c | xargs -P "$J" -I{} bash -c 'build {}' > result.txt
echo "$(ls obj/*.o | wc -l) objects of $(ls src/*.c | wc -l), $((SECONDS-s)) s"; grep FAILED result.txt | head -12
