#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
profile=$(cd /mnt/c && cmd.exe /d /c 'echo %USERPROFILE%' | tr -d '\r')
parent=${SCR1_BUILD_ROOT:-$(wslpath -u "$profile")}
[[ $parent != *' '* && $parent == /mnt/[a-z]/* ]]
work=$(mktemp -d "$parent/scr1_XXXXXX")
dir=$work/f/n/s
log=$root/logs/$(date +%F-%H%M%S)-vivado-monitor
mkdir -p "$log"
printf 'Windows build directory: %s\nLog: %s\n' "$work" "$log" | tee "$log/location.txt"
(cd .tools/boards && sha256sum -c "$root/scripts/fpga/boards.sha256")
bash scripts/fpga/stage.sh "$work" --monitor
cp "$work/scr1/src/wiring.diff" "$dir"/{project.tcl,monitor.tcl,synth-only.tcl} "$log/"
cd "$dir"
trap 'for f in synth.log *-synth.rpt; do if [[ -f $f ]]; then cp "$f" "$log/"; fi; done' EXIT
cmd.exe /d /c 'C:\Xilinx\Vivado\2023.1\bin\vivado.bat -mode batch -notrace -source synth-only.tcl > synth.log 2>&1' || { tail -30 synth.log; exit 1; }
grep '^SCR1:' synth.log
grep -q '^SCR1: synthesis reports ready' synth.log
cp nexys4ddr_scr1/nexys4ddr_scr1.runs/synth_1/runme.log "$log/synthesis.log"
