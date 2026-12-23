#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
cd "$SCR1_SDK/scr1/src"
verilator --cc --exe --build -j 6 --top-module scr1_top_axi \
 -DSCR1_ARCH_CUSTOM=1 -I"$SCR1_BOARD/src" -Iincludes \
 --Mdir "$SCR1_ROOT/.tools/work/obj" -f core.files -f axi_top.files \
 -Wno-fatal "$SCR1_ROOT/tests/preflight/jtag.cpp"
