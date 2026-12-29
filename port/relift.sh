#!/bin/bash
# Full pass: find functions with all seeds, trim, classify, lift into the staging folder, swap it in. Usage: relift.sh [lift folder]
P="$(cd "$(dirname "$0")/.." && pwd)"; V=${1:-modded-v2}; T="$P/lift/$V/toolkit"; A="$P/analysis"; X=game_files/default.xbe
cd "$T" || exit 1; s=$SECONDS
# KEEP=1: reuse the disassembly of the last pass (functions.json.orig) and redo everything after it
if [ -z "$KEEP" ]; then rm -f tools/disasm/output/functions.json.orig
py -3.14 -m tools.disasm $X --force -v --seed-functions "$A/seed-mod-hooks.json" --seed-functions "$A/seed-branch-targets.json" --seed-functions "$A/seed-pointers.json" > ../disasm.log 2>&1 || { echo disasm failed; exit 1; }
fi
cd "$P"; py -3.14 analysis/scripts/trim_functions.py "$T/tools/disasm/output" analysis/mod-allocations.json analysis/modded.xbe lift/original/toolkit/tools/disasm/output/functions.json analysis/original.xbe analysis/seed-branch-targets-alias.json analysis/seed-pointers-alias.json | grep -v "^cut:\|^dropped" | cut -c1-300
py -3.14 analysis/scripts/extend_ends.py "$T/tools/disasm/output/functions.json" analysis/modded.xbe recomp/defjam-ps5/tools/xboxrecomp | cut -c1-600 || exit 1
py -3.14 analysis/scripts/gap_sweep.py "$T/tools/disasm/output/functions.json" analysis/modded.xbe analysis/mod-allocations.json || exit 1
py -3.14 analysis/scripts/close_targets.py "$T/tools/disasm/output/functions.json" analysis/modded.xbe analysis/mod-allocations.json --original analysis/original.xbe || exit 1
cd "$T"; py -3.14 -m tools.func_id $X -v > ../func_id.log 2>&1 && py -3.14 -m tools.abi_analysis $X -v > ../abi.log 2>&1 || { echo classify failed; exit 1; }
echo "analysis $((SECONDS-s))s"; [ -n "$NOLIFT" ] && exit 0; cd "$P"; mkdir -p port/gen-next; bash port/lift.sh $V gen-next || exit 1
grep -E "failed\)|unresolved call|unimplemented" port/logs/lift.log
py -3.14 analysis/scripts/reg_block_gen.py port/gen-next || exit 1
# NOSWAP=1: leave the result in port/gen-next, to compare before it is used
[ -n "$NOSWAP" ] && { echo "staged in port/gen-next, $((SECONDS-s))s"; exit 0; }
# copy only what changed, so an incremental build stays incremental
for f in port/gen-next/*; do b=$(basename "$f"); cmp -s "$f" "port/src/recomp/gen/$b" || cp "$f" "port/src/recomp/gen/$b"; done
for f in port/src/recomp/gen/*; do [ -e "port/gen-next/$(basename "$f")" ] || rm "$f"; done
echo "lift done $((SECONDS-s))s"; [ -n "$NOBUILD" ] && exit 0      # NOBUILD=1: the Windows build is not wanted (the PS5 has its own)
bash port/b.sh; r=$?; echo "total $((SECONDS-s))s"; exit $r
