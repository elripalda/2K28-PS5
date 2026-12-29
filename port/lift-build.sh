#!/bin/bash
# After a change to the translator only: lift with the existing analysis, copy what changed, build. Usage: lift-build.sh [lift folder]
cd "$(dirname "$0")/.."; s=$SECONDS; mkdir -p port/gen-next; bash port/lift.sh ${1:-modded-v2} gen-next || exit 1
grep -E "failed\)|unresolved call|unimplemented" port/logs/lift.log; echo "lift $((SECONDS-s))s"; n=0
for f in port/gen-next/*; do b=$(basename "$f"); cmp -s "$f" "port/src/recomp/gen/$b" || { cp "$f" "port/src/recomp/gen/$b"; n=$((n+1)); }; done
for f in port/src/recomp/gen/*; do [ -e "port/gen-next/$(basename "$f")" ] || rm "$f"; done
echo "$n files changed"; bash port/b.sh; r=$?; echo "total $((SECONDS-s))s"; exit $r
