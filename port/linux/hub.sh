#!/bin/bash
# In Ubuntu, after pic.sh: hub.sh NAME "KEYS" [SECONDS [NAME=value ...]] -- the hub with a scripted controller on a
# screen nobody sees (LX_WINDOW, default 1920x1080), every 30th picture saved to ~/ps5/build/lx/hub-NAME/shot-*.bmp and
# copied to port/logs/lx/hub-NAME. KEYS as host_linux.c's ps5_hub_pad takes them. The run's folder starts empty unless
# KEEP=1: no game installed, no saves, no settings.
P="$(cd "$(dirname "$0")/../.." && pwd)"; B=~/ps5/build/lx; n=$1; keys=$2; secs=${3:-30}; shift; shift; shift
R=$B/hub-$n; [ "$KEEP" = 1 ] || rm -rf $R; mkdir -p $R; cd $R; rm -f shot-*.bmp
export LX_ROOT=$R LX_APP=$B/app LX_GAME=${LX_GAME:-$R/GameData} LX_WINDOW=${LX_WINDOW:-1920x1080} LX_HUB_KEYS="$keys" SDL_AUDIODRIVER=dummy
export RECOMP_WINDOW_SHOT=$R/shot RECOMP_WINDOW_SHOT_EVERY=${EVERY:-30} LP_NUM_THREADS=8 VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/lvp_icd.json RECOMP_PAD_HOST=0 "$@"
timeout -s KILL $secs ../game-vk > out.log 2> err.log; echo "exit $? after $secs s"
grep -a "HUB\]\|CRASH\|D3D8-VK\] \(ready\|llvm\|two\|one\|swap\|the picture\|no room\)\|\[PS5\] build\|FATAL\|BOOT\] no\|Assert\|assert" err.log | cut -c1-200 | head -30
grep -a -A12 "CRASH" err.log | head -30 | cut -c1-170
D="$P/port/logs/lx/hub-$n"; mkdir -p "$D"; rm -f "$D"/*.bmp; [ "$NOCOPY" = 1 ] || cp shot-*.bmp "$D/" 2>/dev/null; ls shot-*.bmp 2>/dev/null | wc -l
