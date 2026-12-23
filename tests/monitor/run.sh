#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
m=.tools/work/monitor/unit
mkdir -p "$m"
files=(rtl/monitor/{scr1_monitor_pkg,event_buffer,scr1_step_monitor,scr1_tcm_monitor,scr1_monitor}.sv)
verilator --lint-only -Wall --top-module scr1_monitor "${files[@]}"
verilator --binary --timing -j 4 --Mdir "$m" --top-module tb_monitor \
    "${files[@]}" tests/monitor/tb_monitor.sv
"$m"/Vtb_monitor
axi=rtl/monitor/scr1_monitor_axi_lite.v
verilator --lint-only -Wall "$axi"
verilator --binary --timing -j 4 --Mdir "$m/axi" --top-module tb_axi_lite \
    "$axi" tests/monitor/tb_axi_lite.sv
"$m"/axi/Vtb_axi_lite
