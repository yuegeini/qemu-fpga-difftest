#!/usr/bin/env bash
# Fetch only the fixed Digilent board definition if it is absent locally.
set -euo pipefail
cd "$(dirname "$0")/../.."
manifest=$PWD/scripts/fpga/boards.sha256
rev=d8d43ed9f3f7e367ee3de82782ed601d88305677
base=https://raw.githubusercontent.com/Digilent/vivado-boards/$rev
mkdir -p .tools/boards/nexys4_ddr/C.1
cd .tools/boards
while read -r hash path; do
    if [[ ! -s $path ]]; then
        url=$base/new/board_files/$path
        if [[ $path == License.txt ]]; then url=$base/License.txt; fi
        curl -fsSL --retry 2 --max-time 60 "$url" -o "$path.part"
        echo "$hash  $path.part" | sha256sum -c -
        mv "$path.part" "$path"
    fi
done < "$manifest"
sha256sum -c "$manifest"
