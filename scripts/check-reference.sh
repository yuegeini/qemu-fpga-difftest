#!/usr/bin/env bash
# Probe one CPU per run. These are measurements, not self-certification.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
elf=.tools/work/reference.elf
riscv64-unknown-elf-gcc -nostdlib -march=rv32imc_zicsr -mabi=ilp32 \
 -T scr1-sdk/sw/hello/common/tcm.ld tests/reference/observations.S -o "$elf"
gdb=(timeout -k 2 120 gdb-multiarch -nx -q -batch "$elf")
case "${1:-}" in
 rtl)
   tmp=$(mktemp -d)
   export SCR1_SOCKET="$tmp/jtag"
   .tools/work/obj/Vscr1_top_axi "$SCR1_SOCKET" &
   pid=$!
   trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; unlink "$SCR1_SOCKET" 2>/dev/null || true; rmdir "$tmp"' EXIT
   for i in {1..100}; do [[ -S "$SCR1_SOCKET" ]] && break; sleep .02; done
   [[ -S "$SCR1_SOCKET" ]]
   "${gdb[@]}" -ex 'target extended-remote | openocd -f tests/preflight/virtual.cfg' -ex 'monitor halt' -ex 'hbreak *0xf0000080' -x tests/reference/observations.gdb -ex detach
   exit 0 ;;
 scdt) qemu="scripts/qemu-scdt -M scr1,nexys=on,core-freq=30,ipic=on,clk-blob=off -cpu syntacore-scr1 -m 128M -nic none -bios default" ;;
 virt) qemu="qemu-system-riscv32 -M virt -m 2G -bios none" ;;
 none) qemu="qemu-system-riscv32 -M none -m 4G -cpu rv32,a=false,f=false,d=false,u=false,s=false,h=false,mmu=false,pmp=false,zicclsm=false,marchid=8,mimpid=0x22011200,resetvec=0xffffff00,zfa=false,zawrs=false,sstc=false,svadu=false,svvptc=false,zba=false,zbb=false,zbc=false,zbs=false,zicbom=false,zicboz=false,zicbop=false,zihpm=false" ;;
 *) echo "Use rtl, scdt, virt or none" >&2; exit 2 ;;
esac
"${gdb[@]}" -ex "target remote | $qemu -S -gdb stdio -display none -serial none -monitor none" -ex 'hbreak *0xf0000080' -x tests/reference/observations.gdb -x tests/reference/stop.gdb
