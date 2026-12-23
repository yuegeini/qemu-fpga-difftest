#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
work=${1:?Windows work directory required}
dir=$work/f/n/s
mkdir -p "$dir" "$work/scr1/src"
cp -r .tools/boards "$work/"
cp -r scr1-sdk/scr1/src/{core,top,includes} "$work/scr1/src/"
cp -r scr1-sdk/fpga/nexys4ddr/scr1/{constrs,src,*.tcl,scbl.mem} "$dir/"
cp scripts/fpga/*.tcl "$dir/"
# The board button already drives CPU_RESETn (C12) through the top-level XDC.
# proc_sys_reset.ext_reset_in is internal and must not claim a package pin.
printf "\n" >> "$dir/constrs/nexys4ddr_scr1_physical.xdc"
cat scripts/fpga/jc.xdc >> "$dir/constrs/nexys4ddr_scr1_physical.xdc"
sed -e 's/CONFIG.RESET_BOARD_INTERFACE {reset}/CONFIG.RESET_BOARD_INTERFACE {Custom}/' \
    -e '/CONFIG.C_SELECT_XPM /d' \
    -e 's/CONFIG.ASSOCIATED_RESET {rstn}/CONFIG.ASSOCIATED_RESET {cpu_reset_o}/' \
    -e 's/-dir I -type clk osc_clk/-dir I -type clk -freq_hz 100000000 osc_clk/' \
    -e '/^  save_bd_design/i\  validate_bd_design' \
    -e 's/Vivado Synthesis 2018/Vivado Synthesis 2023/g' -e 's/Vivado Implementation 2018/Vivado Implementation 2023/g' "$dir/nexys4ddr_scr1.tcl" > "$dir/project.tcl"
if [[ ${2:-} == --monitor ]]; then
    python3 scripts/fpga/stage-monitor.py "$work"
fi
