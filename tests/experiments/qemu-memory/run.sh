#!/usr/bin/env bash
# Exercise both UART write widths outside the controller's TCM-only test profile.
set -euo pipefail
cd "$(dirname "$0")/../../.."
source scripts/env.sh
src=tests/experiments/qemu-memory
w=.tools/work/qemu-memory
mkdir -p "$w" logs
dep=$SCR1_USR
if [[ ! -f $dep/include/glib-2.0/glib.h ]]; then dep=/usr; fi
gcc -shared -fPIC -O2 -Wall -I.tools/vendor/sc-dt/tools/bin/include \
    -I"$dep/include/glib-2.0" -I"$dep/lib/x86_64-linux-gnu/glib-2.0/include" "$src/mem.c" -o "$w/mem.so"
qemu='scripts/qemu-scdt -M scr1,nexys=on,core-freq=30,ipic=on,clk-blob=off -cpu syntacore-scr1 -m 128M -nic none -bios default'
for test in test test-sb; do
    riscv64-unknown-elf-gcc -nostdlib -march=rv32imc -mabi=ilp32 -T scr1-sdk/sw/hello/common/tcm.ld "$src/$test.S" -o "$w/$test.elf"
    log=logs/$(date +%F-%H%M%S)-memory-$test
    timeout -k 2 25 gdb-multiarch -nx -q -batch "$w/$test.elf" \
      -ex "target remote | $qemu -S -gdb stdio -display none -serial file:$log-uart.log -monitor none -d plugin -D $log-trace.log -plugin $w/mem.so" \
      -x "$src/test.gdb" -x tests/reference/stop.gdb 2>&1 | tee "$log-gdb.log"
    cat "$log-trace.log"
    printf A | cmp - "$log-uart.log"
done
