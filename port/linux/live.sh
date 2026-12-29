#!/bin/bash
# In Ubuntu, after pic.sh: the game driven by hand, one step at a time, on a screen nobody sees.
#   live.sh start N [NAME=value ...]   game-vk until killed (run it in the background); its folder is ~/ps5/build/lx/live-N,
#                                      with settings.cfg there (480 lines, no counter, unless one exists)
#   live.sh N "start,w4,a,down,a"      presses in order (a b x y black white lt rt up down left right start back; wN = wait
#                                      N seconds; GAP seconds between presses, 1.2), then the newest picture is copied
#                                      to port/logs/lx/live-N.bmp and the log's warnings are printed
# The window is 1280x720 (LX_WINDOW); every 40th picture is saved (EVERY) and all but the last three are deleted.
P="$(cd "$(dirname "$0")/../.." && pwd)"; B=~/ps5/build/lx
if [ "$1" = start ]; then n=$2; shift 2; R=$B/live-$n; mkdir -p $R; cd $R; find . -maxdepth 1 -name "shot-*.bmp" -delete; : > live.txt
  [ -f settings.cfg ] || printf 'PORT_LINES=480\nPORT_AA=1\nPORT_FPS_METER=0\nPORT_BUTTONS=0\n' > settings.cfg
  export PORT_HUB=0 LX_ROOT=$R LX_APP=$B/app LX_GAME=$HOME/ps5/disc LX_WINDOW=${LX_WINDOW:-1280x720} SDL_AUDIODRIVER=dummy RECOMP_PAD_HOST=0 RECOMP_PAD_LIVE=$R/live.txt RECOMP_WATCHDOG_SECS=3600
  export RECOMP_WINDOW_SHOT=$R/shot RECOMP_WINDOW_SHOT_EVERY=${EVERY:-40} LP_NUM_THREADS=${LP_NUM_THREADS:-10} VK_ICD_FILENAMES=/usr/share/vulkan/icd.d/lvp_icd.json "$@"
  timeout -s KILL ${SECS:-2400} ../game-vk > out.log 2> err.log; echo "ended: $?"; grep -a -A30 "CRASH" err.log | cut -c1-220 | head -60; exit; fi
n=$1; R=$B/live-$n; cd $R || exit 1
IFS=',' read -ra K <<< "$2"
for k in "${K[@]}"; do case $k in w*) sleep ${k#w};; "") ;; *) echo "$k" >> live.txt; sleep ${GAP:-1.2};; esac; done
sleep ${AFTER:-1.5}
last=$(ls shot-*.bmp 2>/dev/null | tail -1); mkdir -p "$P/port/logs/lx"; [ -n "$last" ] && cp "$last" "$P/port/logs/lx/live-$n.bmp"
ls shot-*.bmp 2>/dev/null | head -n -3 | xargs -r rm -f
pgrep -f "game-vk" > /dev/null && echo "running, picture $last" || echo "NOT RUNNING"
grep -a -n "^\[ESP\]\|^\[RET\]\|FELL\|\[THUNK\]\|\[STUB\]\|\[ICALL\]\|CRASH\|launch data\|exit requested" err.log | grep -v "sub_000162F8\|sub_00373630" | tail -${TAILN:-8} | cut -c1-240
