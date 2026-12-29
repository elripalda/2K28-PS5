#!/bin/bash
# Build; prints the errors and fails if it did not work
cd "$(dirname "$0")/.."
# the generated code reads its own copy of the runtime header: keep it the toolkit's
H=recomp/defjam-ps5/tools/xboxrecomp/templates/runtime/recomp_types.h; G=port/src/recomp/gen/recomp_types.h
cmp -s "$H" "$G" || cp "$H" "$G"
powershell -NoProfile -ExecutionPolicy Bypass -File port/build.ps1 -Jobs 14 > port/logs/build.log 2>&1; r=$?
echo "build $r"; grep -n "error C\|error LNK\|guest_cpu.c.*warning" port/logs/build.log | head; exit $r
