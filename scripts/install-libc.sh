#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .tools/work .tools/root
if ! compgen -G '.tools/work/picolibc-riscv64-unknown-elf_*.deb' >/dev/null; then
 (cd .tools/work && apt-get download picolibc-riscv64-unknown-elf)
fi
base=./usr/lib/picolibc/riscv64-unknown-elf
dpkg-deb --fsys-tarfile .tools/work/picolibc-riscv64-unknown-elf_*.deb |
 tar -xf - -C .tools/root "$base/include" "$base/lib/rv32im/ilp32"
