#!/usr/bin/env bash
# Ubuntu 24.04 amd64. Use cached Ubuntu packages when available.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p .tools/{packages,work,root} logs docs
python3 -m venv .venv
source scripts/env.sh
if [[ ! -s .tools/packages/SHA256SUMS ]]; then
 (cd .tools/packages
 apt-get download gdb-multiarch openocd libusb-1.0-0 libcapstone4 libftdi1-2 libgpiod2t64 libjaylink0 libjim0.82t64 libhidapi-hidraw0 libpkgconf3 libtcl8.6 ninja-build pkgconf-bin pkgconf tcl8.6 tcl patchelf libfdt1 python3-pyelftools
 sha256sum *.deb > SHA256SUMS)
fi
(cd .tools/packages; sha256sum -c SHA256SUMS)
while read -r hash file; do
 dpkg-deb -x ".tools/packages/$file" .tools/root
done < .tools/packages/SHA256SUMS
python -c 'import sysconfig,os,pathlib; (pathlib.Path(sysconfig.get_path("purelib"))/"elftools.pth").write_text(os.environ["SCR1_USR"]+"/lib/python3/dist-packages\n")'
qdir=${1:?Specify the working directory containing build/ and src/ of the existing QEMU build}
mkdir -p "$SCR1_USR/share/qemu"
cp "$qdir"/build/qemu-system-riscv{32,64} "$SCR1_USR/bin/"
cp "$qdir"/src/pc-bios/opensbi-riscv{32,64}-generic-fw_dynamic.bin "$SCR1_USR/share/qemu/"
for binary in qemu-system-riscv{32,64} openocd tclsh8.6 pkgconf; do
 patchelf --set-rpath '$ORIGIN/../lib/x86_64-linux-gnu' "$SCR1_USR/bin/$binary"
done
gzip -dc "$SCR1_USR/share/doc/openocd/openocd.pdf.gz" > docs/openocd-0.12.pdf
bash scripts/install-libc.sh
