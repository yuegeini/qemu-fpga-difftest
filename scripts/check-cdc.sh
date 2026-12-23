#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
cd "$SCR1_SDK/scr1/src"
obj="$SCR1_ROOT/.tools/work/obj-cdc"
verilator --version
verilator --cc --exe --build -j 4 --top-module scr1_top_axi \
 -DSCR1_ARCH_CUSTOM=1 -I"$SCR1_BOARD/src" -Iincludes \
 --Mdir "$obj" -f core.files -f axi_top.files \
 -Wno-fatal "$SCR1_ROOT/tests/cdc/jtag.cpp"
"$obj/Vscr1_top_axi"
