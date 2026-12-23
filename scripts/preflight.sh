#!/usr/bin/env bash
# Rebuild the test ELF, check QEMU, then optionally build and test SCR1.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
mkdir -p logs .tools/work
log=logs/$(date +%F-%H%M%S)
exec > >(tee "$log-preflight.log") 2>&1
uname -sr
for bin in gcc g++ make cmake git ninja pkg-config python riscv64-unknown-elf-gcc riscv64-unknown-elf-ld gdb-multiarch openocd verilator qemu-system-riscv32 qemu-system-riscv64; do
 echo "$(command -v "$bin") $("$bin" --version 2>&1 | sed -n 1p)"
done
tclsh <<< 'puts "Tcl [info patchlevel]"'
git -C scr1-sdk rev-parse HEAD
git -C scr1-sdk submodule status
elf=.tools/work/probe.elf
riscv64-unknown-elf-gcc -march=rv32imc -mabi=ilp32 -nostdlib -T scr1-sdk/sw/hello/common/tcm.ld tests/preflight/probe.S -o "$elf"
riscv64-unknown-elf-objdump -d "$elf"
python - <<'PY'
import elftools
from elftools.elf.elffile import ELFFile
print("pyelftools", elftools.__version__)
with open(".tools/work/probe.elf","rb") as f:
    e = ELFFile(f)
    assert e.elfclass == 32 and e.little_endian and e["e_machine"] == "EM_RISCV"
    assert e["e_entry"] == 0xf0000000
    for seg in e.iter_segments(type="PT_LOAD"):
        assert 0xf0000000 <= seg["p_paddr"] < seg["p_paddr"]+seg["p_memsz"] <= 0xf0010000
PY
echo '=== QEMU virt ==='
timeout 30 gdb-multiarch -nx -q -batch "$elf" \
 -ex 'target remote | qemu-system-riscv32 -S -gdb stdio -M virt -m 2G -bios none -display none -serial none -monitor none' \
 -x tests/preflight/step.gdb -ex kill | tee "$log-qemu.log"
grep -q '^PASS:' "$log-qemu.log"
if [[ ${1:-} == --qemu-only ]]; then exit 0; fi
echo '=== SCR1 AXI / virtual JTAG ==='
scripts/build-probe.sh > "$log-build.log" 2>&1 || { tail -30 "$log-build.log"; exit 1; }
scripts/run-rtl.sh 2>&1 | tee "$log-rtl.log"
grep -q '^PASS:' "$log-rtl.log"
grep -qi '0xdeb11001' "$log-rtl.log"
