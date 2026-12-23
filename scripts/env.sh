# Bash: source scripts/env.sh
export SCR1_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export SCR1_SDK="$SCR1_ROOT/scr1-sdk"
export SCR1_BOARD="$SCR1_SDK/fpga/nexys4ddr/scr1"
export SCR1_USR="$SCR1_ROOT/.tools/root/usr"
source "$SCR1_ROOT/.venv/bin/activate"
export PATH="$SCR1_USR/bin:$PATH"
if [[ -d "$SCR1_USR/share/openocd/scripts" ]]; then export OPENOCD_SCRIPTS="$SCR1_USR/share/openocd/scripts"; fi
if [[ -d "$SCR1_USR/share/tcltk/tcl8.6" ]]; then export TCL_LIBRARY="$SCR1_USR/share/tcltk/tcl8.6"; fi
