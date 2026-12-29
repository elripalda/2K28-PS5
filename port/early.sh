#!/bin/bash
# early.sh TAG BATCHES: batches of 4 short runs; counts those that do not get past the first file
cd "$(dirname "$0")/.."; bad=0; all=0
for b in $(seq 1 $2); do bash port/multi.sh $1$b 4 15 "PORT_THREADS='8'" > /dev/null 2>&1
for i in 1 2 3 4; do r=$(grep -c "\[READ\]" port/logs/$1$b-$i.log); printf "$r "; all=$((all+1)); [ $r -le 1 ] && { bad=$((bad+1)); echo "<- $1$b-$i stalled"; }; done; done; echo; echo "stalled early: $bad of $all"
