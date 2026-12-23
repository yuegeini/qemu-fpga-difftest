#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
tmp=$(mktemp -d)
export SCR1_SOCKET="$tmp/jtag"
.tools/work/obj/Vscr1_top_axi "$SCR1_SOCKET" &
pid=$!
cleanup() {
 kill "$pid" 2>/dev/null || true
 wait "$pid" 2>/dev/null || true
 unlink "$SCR1_SOCKET" 2>/dev/null || true
 rmdir "$tmp"
}
trap cleanup EXIT
for i in {1..100}; do [[ -S "$SCR1_SOCKET" ]] && break; sleep .02; done
[[ -S "$SCR1_SOCKET" ]] || { echo "No virtual JTAG socket"; exit 1; }
timeout 30 gdb-multiarch -nx -q -batch .tools/work/probe.elf \
 -ex 'target extended-remote | openocd -f tests/preflight/virtual.cfg' \
 -ex "monitor halt" -ex "info registers pc x5 misa mtvec mstatus mhartid marchid mimpid" -x tests/preflight/step.gdb -ex detach
