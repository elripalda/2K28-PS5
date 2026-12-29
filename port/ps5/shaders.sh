#!/bin/bash
# In Ubuntu: shaders.sh LOG -- every shader a run printed, through the PS5's shader compiler
. ~/ps5/host/env.sh; cd "$(dirname "$0")/../.."; python3 analysis/scripts/check_shaders.py "$@"
