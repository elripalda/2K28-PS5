#!/bin/bash
# Stability run: soak.sh N MINUTES GAP -- starts copy N, plays to kickoff, then keeps pressing A every GAP seconds or so.
# Prints how long it lasted and the first line that shows a broken stack. Stops only the copy it started.
cd "$(dirname "$0")/.."; n=$1; mins=$2; gap=$3; L=port/logs/live-$n.log
EVERY=600 RES=1080 bash port/live.sh start $n $((mins*60+240)) "PORT_DUMP_RAM='$(cygpath -m "$PWD")/port/logs/soak-$n.ram';$4" > /dev/null 2>&1 &
run=$!; sleep 48
t() { echo "$1" >> port/logs/live-$n.txt; sleep "$2"; }
for b in start start w a start w; do [ $b = w ] && sleep 3.5 || t $b 3.5; done
for b in a a w a; do [ $b = w ] && sleep 4 || t $b 4; done; sleep 42
end=$((SECONDS+mins*60)); s=$SECONDS
while kill -0 $run 2>/dev/null && [ $SECONDS -lt $end ]; do t a "$gap"; done
echo "copy $n: $((SECONDS-s)) s of play, $(kill -0 $run 2>/dev/null && echo STILL RUNNING || echo ENDED BY ITSELF)"
grep -a -n "^\[ESP\]\|FELL\|Failed to res\|not code\|\[CRASH\] acc" $L | grep -v "sub_000162F8\|sub_00373630\|sub_014D9FD8" | cut -c1-140 | head -4
