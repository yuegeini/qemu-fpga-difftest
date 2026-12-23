#!/usr/bin/env bash
# Collect only completed runs with the updated SRAM image.
set -euo pipefail
dir=$(realpath "${1:?Vivado source directory required}")
id=${2:?Build identifier required}
cd "$(dirname "$0")/../.."
runs=$dir/nexys4ddr_scr1/nexys4ddr_scr1.runs
log=logs/$id
out=artifacts/fpga/$id
mkdir -p "$log"
cp "$dir"/{timing,utilization,drc,routing,clocks}.rpt "$log/"
for rpt in "$dir"/{hierarchy,capture-max,capture-min,registers-max,registers-min}.rpt; do
    if [[ -f $rpt ]]; then cp "$rpt" "$log/"; fi
done
cp "$dir/nexys4ddr_scr1/updatemem.log" "$log/"
cp "$runs/impl_1/nexys4ddr_scr1_bus_skew_routed.rpt" "$log/bus-skew.rpt"
cp "$runs/impl_1/nexys4ddr_scr1_methodology_drc_routed.rpt" "$log/methodology.rpt"
cp "$runs/impl_1/nexys4ddr_scr1_io_placed.rpt" "$log/pins.rpt"
if [[ -f $dir/cdc.rpt ]]; then cp "$dir/cdc.rpt" "$log/"; fi
cp "$runs/synth_1/runme.log" "$log/synthesis.log"
cp "$runs/impl_1/runme.log" "$log/implementation.log"
grep -q 'update_mem completed successfully' "$log/updatemem.log"
grep -q 'All user specified timing constraints are met' "$log/timing.rpt"
grep -Eq 'nets with routing errors.*: +0 :' "$log/routing.rpt"
if grep -q 'VIOLATED' "$log/bus-skew.rpt"; then echo "Bus skew violation" >&2; exit 1; fi
python3 scripts/fpga/check_image.py "$runs/impl_1" "$dir/scbl.mem" | tee "$log/check-image.log"
mkdir -p artifacts/fpga
mkdir "$out"
cp "$runs/impl_1"/{nexys4ddr_scr1_new.bit,nexys4ddr_scr1_new.mcs,blk_mem_gen_0.mmi} "$out/"
cp "$dir/scbl.mem" "$out/"
(cd "$out"; sha256sum *.bit *.mcs *.mem *.mmi > SHA256SUMS; sha256sum -c SHA256SUMS)
echo "SCR1: $PWD/$out/nexys4ddr_scr1_new.bit"
echo "Check timing and DRC reports under $PWD/$log before using on hardware."
