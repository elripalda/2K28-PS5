#!/bin/bash
# Re-lift the player's executable into port/src/recomp/gen with the patched lifter.
LIFT=${1:-modded-v2}; GEN=${2:-src/recomp/gen}  # analysis folder under lift/, output folder under port/
P="$(cd "$(dirname "$0")/.." && pwd)"; cd "$P/recomp/defjam-ps5/tools/xboxrecomp"; L=../../../../lift/$LIFT/toolkit; Q=../../../../port
RECOMP_CAVE_BASE=0x14BA000 RECOMP_LIFT_WORKERS=${LIFT_WORKERS:-10} py -3.14 -m tools.recomp $L/game_files/default.xbe --all --split 500 --gen-dir $Q/$GEN --exclude-manual $Q/src/recomp_manual.c \
  --disasm-dir $L/tools/disasm/output --func-id-dir $L/tools/func_id/output --abi-dir $L/tools/abi_analysis/output -o $Q/logs/lift -v > $Q/logs/lift.log 2>&1
r=$?; echo "lift exit $r"; exit $r
