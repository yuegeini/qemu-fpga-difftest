#!/usr/bin/env bash
# Test the unmodified Syntacore build using the same ELF and eight GDB steps as the RTL.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
mkdir -p logs .tools/work
log=logs/$(date +%F-%H%M%S)-scdt
elf=.tools/work/probe.elf
if [[ ! -s "$elf" || tests/preflight/probe.S -nt "$elf" || scr1-sdk/sw/hello/common/tcm.ld -nt "$elf" ]]; then
riscv64-unknown-elf-gcc -march=rv32imc -mabi=ilp32 -nostdlib -T scr1-sdk/sw/hello/common/tcm.ld tests/preflight/probe.S -o "$elf"
fi
qemu='scripts/qemu-scdt -M scr1,nexys=on,core-freq=30,ipic=on,clk-blob=off -cpu syntacore-scr1 -m 128M -nic none -bios default'
plugin=.tools/vendor/sc-dt/tools/bin/contrib/plugins/libexeclog.so
timeout -k 2 20 gdb-multiarch -nx -q -batch "$elf" \
 -ex "target remote | $qemu -S -gdb stdio -display none -serial none -monitor none -d plugin -D $log-trace.log -plugin $plugin" \
 -ex 'info registers pc misa marchid mimpid mtvec mstatus' \
 -ex 'x/wx 0xff000000' -ex 'x/wx 0xff001000' -ex 'x/wx 0xff002000' -ex 'x/wx 0xf0040000' \
 -ex 'set $mstatus=0x1880' -ex 'set $mtvec=0xffffff80' -ex 'info registers mstatus mtvec' \
 -x tests/preflight/step.gdb -x tests/reference/stop.gdb 2>&1 | tee "$log-gdb.log"
grep -q '^PASS:' "$log-gdb.log"
python - "$log-trace.log" <<'PY'
import csv, sys
with open(sys.argv[1]) as f:
    rows = list(csv.reader(f, skipinitialspace=True))
assert [int(r[1],16)-0xf0000000 for r in rows] == [0,2,4,8,10,14,18,22]
assert [(r[4], int(r[5],16)) for r in rows if len(r)>4] == [
    ('store',0xf0000100),('store',0xf0000101),('load',0xf0000100)]
print('PASS: eight PCs and three memory accesses',sys.argv[1])
PY
