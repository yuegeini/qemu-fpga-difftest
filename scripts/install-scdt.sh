#!/usr/bin/env bash
# Extract only the tested SC-DT host tools from a locally supplied archive.
set -euo pipefail
archive=$(realpath "${1:?Usage: scripts/install-scdt.sh /path/to/sc-dt-2025.12.tar.gz}")
cd "$(dirname "$0")/.."
sha=503cb65a7982e08fc5ebc335ca7a437103a5f68fbc50e54c574417ebcbe90c7d
printf '%s  %s\n' "$sha" "$archive" | sha256sum -c -
mkdir -p .tools/vendor .tools/work logs
tar -xzf "$archive" --no-same-owner -C .tools/vendor \
  sc-dt/tools/bin/qemu-system-riscv32 \
  sc-dt/tools/bin/include/qemu-plugin.h \
  sc-dt/tools/bin/contrib/plugins/libexeclog.so
scripts/qemu-scdt --version
