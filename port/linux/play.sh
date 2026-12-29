#!/bin/bash
# In Ubuntu: play.sh N MINUTES GAP [NAME=value ...] -- the Linux build (run.sh) from boot to kickoff, then A every GAP seconds.
# The game files come from ~/ps5/disc, a case-sensitive disk like the console's.
B=~/ps5/build/lx; n=$1; mins=$2; gap=$3; shift 3; R=$B/play-$n; mkdir -p $R; cd $R; : > live.txt
K=${SLOW:-1}; sl() { sleep $(awk "BEGIN{print $1*$K}"); }
export PORT_HUB=${PORT_HUB:-0} LX_ROOT=$R LX_GAME=$HOME/ps5/disc SDL_AUDIODRIVER=dummy RECOMP_PAD_HOST=0 RECOMP_PAD_LIVE=$R/live.txt RECOMP_WATCHDOG_SECS=3600 "$@"
../${GAME:-game} > out.log 2> err.log & run=$!; sleep ${BOOT:-48}
t() { echo "$1" >> live.txt; sl "$2"; }
for b in start start w a start w; do [ $b = w ] && sl 3.5 || t $b 3.5; done
for b in a a w a; do [ $b = w ] && sl 4 || t $b 4; done; sl 42
s=$SECONDS; end=$((SECONDS+mins*60)); while kill -0 $run 2>/dev/null && [ $SECONDS -lt $end ]; do t a $gap; done
echo "copy $n: $((SECONDS-s)) s of play, $(kill -0 $run 2>/dev/null && echo STILL RUNNING || echo ENDED BY ITSELF); CPU $(ps -o %cpu= -p $run)"
kill -9 $run 2>/dev/null; wait $run 2>/dev/null
grep -a -A24 "CRASH" err.log | cut -c1-150 | head -40
grep -a "^\[ESP\]\|^\[RET\]\|FELL\|Failed to res\|not code\|stays at the top" err.log | grep -v "sub_000162F8\|sub_00373630\|sub_014D9FD8" | sort | uniq -c | cut -c1-150 | head -8
echo "files opened: $(grep -a -c 'FILE\].*->' err.log), not found: $(grep -a 'not opened' err.log | grep -v '/save/' | sort -u | wc -l)"; grep -a "not opened" err.log | grep -v "/save/" | sort -u | cut -c1-170 | head -8; tail -2 err.log | cut -c1-150
