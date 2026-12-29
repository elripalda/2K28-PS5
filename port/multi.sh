#!/bin/bash
# Several test runs side by side: multi.sh TAG RUNS SECS [Env entries, PowerShell syntax]
cd "$(dirname "$0")/.."; tag=$1; n=$2; secs=$3; extra=$4
res=(${RES:-1440 1440 1440 1440})      # RES="1080 1440 2160": lines per copy
scr=($SCRIPTS)      # SCRIPTS="40000:start,46000:a 40000:start,46000:down": pad script per copy
for i in $(seq 1 $n); do sx=; [ -n "${scr[i-1]}" ] && sx="RECOMP_PAD_SCRIPT='${scr[i-1]}';"; powershell -NoProfile -ExecutionPolicy Bypass -Command "& port/run.ps1 -Secs $secs -Tag $tag-$i -Save \"\$PWD\\port\\save-$i\" -Env @{RECOMP_WATCHDOG_SECS='3600';RECOMP_PAD_HOST='0';RECOMP_GUEST_CPU_STATS='1';PORT_SHOT_EVERY='${EVERY:-60}';PORT_RES='${res[i-1]}';RECOMP_GUEST_CORE='$((i*4-2))';$sx$extra}" > /dev/null & done; wait
for i in $(seq 1 $n); do L=port/logs/$tag-$i.log; echo "=== $tag-$i"; grep "GCPU" $L | tail -2 | cut -c1-260; grep "\[CRASH\]" $L | head -3 | cut -c1-300
py -3.14 analysis/scripts/callers.py $L | head -${LINES_CALLERS:-12}; grep "\[VIDEO\]" $L | tail -1 | cut -c1-100; echo "reads $(grep -c "\[READ\]" $L), last file $(grep "\[PATH\]" $L | tail -1 | cut -c1-80)"
grep "THREAD.*sub_" port/logs/$tag-$i-frames/threads.txt 2>/dev/null | cut -c1-300 | tail -3; py -3.14 analysis/scripts/sheet.py port/logs/$tag-$i-frames port/logs/sheet$i.png 9; done
py -3.14 - $n <<'P'
import sys
from PIL import Image
a=[Image.open("port/logs/sheet%d.png"%(i+1)) for i in range(int(sys.argv[1]))]
s=Image.new("RGB",(1278,sum(x.height+10 for x in a)),"white"); y=0
for x in a: s.paste(x,(0,y)); y+=x.height+10
s.save("port/logs/sheet.png")
P
