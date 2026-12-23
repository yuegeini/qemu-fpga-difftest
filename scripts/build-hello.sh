#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/env.sh
libc="$SCR1_USR/lib/picolibc/riscv64-unknown-elf"
mkdir -p .tools/work/hello
cp -R scr1-sdk/sw/hello/. .tools/work/hello/
make -B -C .tools/work/hello PLATFORM=nexys4ddr_scr1 MARCH=rv32imc_zicsr \
 CC="riscv64-unknown-elf-gcc -isystem $libc/include -L$libc/lib/rv32im/ilp32"
