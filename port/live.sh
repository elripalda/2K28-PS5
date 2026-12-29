#!/bin/bash
# Drive a run by hand: live.sh start N SECS ["ENV"]  |  live.sh N "press[;press...]" [gap secs]  (then shows the last frames)
# Presses are button[+button][:hold ms]; "wait" only waits. N picks the copy, its save folder and its core.
cd "$(dirname "$0")/.."
if [ "$1" = start ]; then n=$2; : > port/logs/live-$n.txt; rm -f port/logs/live-$n-frames/*.bmp
  powershell -NoProfile -ExecutionPolicy Bypass -Command "& port/run.ps1 -Secs $3 -Tag live-$n -Save \"\$PWD\\port\\save-$n\" -Env @{RECOMP_WATCHDOG_SECS='3600';RECOMP_PAD_HOST='0';PORT_SHOT_EVERY='${EVERY:-30}';PORT_RES='${RES:-1440}';RECOMP_GUEST_CORE='$((n*4-2))';PORT_PEEK='A84C18';RECOMP_PAD_LIVE=\"\$PWD\\port\\logs\\live-$n.txt\";$4}" > /dev/null; exit; fi
n=$1; IFS=';' read -ra p <<< "$2"; D=port/logs/live-$n-frames; shots=()
for b in "${p[@]}"; do [ "$b" = wait ] || echo "$b" >> port/logs/live-$n.txt; sleep ${3:-2.5}; shots+=("$(ls -t $D/*.bmp | sed -n 2p)"); done
py -3.14 - "port/logs/live-$n.png" "${shots[@]}" <<'P'
import sys
from PIL import Image
a=[Image.open(f).convert("RGB") for f in sys.argv[2:]]; c=1 if len(a)==1 else 2 if len(a)<5 else 3; w=[1280,800,560][c-1]; h=w*9//16
s=Image.new("RGB",(c*w,-(-len(a)//c)*h))
for i,x in enumerate(a): s.paste(x.resize((w,h)),(i%c*w,i//c*h))
s.save(sys.argv[1])
P
grep "Failed to resolve\|CRASH\|EXCEPTION" port/logs/live-$n.log | sort | uniq -c | tail -8 | cut -c1-160; ls -t $D/*.bmp | head -1
