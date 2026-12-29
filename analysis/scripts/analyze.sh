#!/bin/bash
# usage: analyze.sh <original|modded> ; runs the toolkit analysis on its own copy
set -e
cd "$(cd "$(dirname "$0")/../.." && pwd)/lift/$1/toolkit"
step(){ local n=$1; shift; local t=$SECONDS; echo "== $n"; py -3.14 "$@" > ../$n.log 2>&1 && r=0 || r=$?; echo "   exit $r, $((SECONDS-t))s"; tail -8 ../$n.log | cut -c1-220; return $r; }
X=game_files/default.xbe
step parser -m tools.xbe_parser $X --json game_files/default_analysis.json
step disasm -m tools.disasm $X --force -v
step func_id -m tools.func_id $X -v
step abi -m tools.abi_analysis $X -v
