#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
work="$SCR1_ROOT/.tools/work/monitor"
python3 scripts/monitor-overlay.py
verilator --cc --exe --build -j 6 --top-module scr1_top_axi \
    -DSCR1_ARCH_CUSTOM=1 -I"$SCR1_BOARD/src" -I"$SCR1_SDK/scr1/src/includes" \
    --Mdir "$work/obj" -CFLAGS '-DSCR1_OBSERVE' -Wno-fatal \
    rtl/monitor/scr1_monitor_pkg.sv rtl/monitor/event_buffer.sv \
    rtl/monitor/scr1_step_monitor.sv rtl/monitor/scr1_tcm_monitor.sv \
    rtl/monitor/scr1_monitor.sv rtl/monitor/scr1_monitor_axi_lite.v -f "$work/sources.f" "$SCR1_ROOT/tests/preflight/jtag.cpp"
