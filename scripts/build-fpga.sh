#!/usr/bin/env bash
# Ubuntu WSL with the Windows installation of Vivado 2023.1.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
mode=${1:-}
case "$mode" in
    ""|--monitor|--check-monitor) ;;
    *) echo "Usage: $0 [--monitor|--check-monitor]" >&2; exit 2 ;;
esac
vivado=/mnt/c/Xilinx/Vivado/2023.1/bin/vivado.bat
[[ -f $vivado ]] || { echo "Missing $vivado" >&2; exit 1; }
bash scripts/fpga/boards.sh
profile=$(cd /mnt/c && cmd.exe /d /c 'echo %USERPROFILE%' | tr -d '\r')
parent=${SCR1_BUILD_ROOT:-$(wslpath -u "$profile")}
if [[ $parent == *' '* || $parent != /mnt/[a-z]/* ]]; then
    echo "Set SCR1_BUILD_ROOT to a short writable Windows folder in /mnt/c without spaces" >&2
    exit 1
fi
work=$(mktemp -d "$parent/scr1_XXXXXX")
id=$(date +%F-%H%M%S)-vivado
log=$root/logs/$id
mkdir -p "$log"
dir=$work/f/n/s
printf 'Windows build directory: %s\nLog: %s\n' "$work" "$dir/build.log" | tee "$log/location.txt"
if [[ -n $mode ]]; then
    bash scripts/fpga/stage.sh "$work" --monitor
    cp "$work/scr1/src/wiring.diff" "$dir"/{project.tcl,monitor.tcl} "$log/"
    if [[ $mode == --check-monitor ]]; then
        touch "$dir/validate_only"
    fi
else
    bash scripts/fpga/stage.sh "$work"
fi
trap 'if [[ -f $dir/build.log ]]; then cp "$dir/build.log" "$log/"; fi' EXIT
(
    cd "$dir"
    cmd.exe /d /c "$(wslpath -w "$vivado") -mode batch -notrace -source build.tcl > build.log 2>&1"
) || { tail -25 "$dir/build.log"; exit 1; }
if [[ $mode == --check-monitor ]]; then
    grep '^SCR1: monitor AXI4LITE ' "$dir/build.log"
    grep '^SCR1: validated ' "$dir/build.log"
    exit 0
fi
grep -q '^SCR1: generated ' "$dir/build.log" || { tail -25 "$dir/build.log"; exit 1; }
bash scripts/fpga/collect.sh "$dir" "$id"
