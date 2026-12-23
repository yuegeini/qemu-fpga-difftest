"""Add read-only monitor wiring exclusively to the staged Nexys project."""
from pathlib import Path
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[2]
work = Path(sys.argv[1]).resolve()
board = work / "f/n/s"
src = work / "scr1/src"
if src.is_relative_to(root / "scr1-sdk") or not (board / "project.tcl").is_file():
    sys.exit("Expected a staged Nexys project")


def patch(path, changes):
    text = path.read_text()
    for before, after in changes:
        if text.count(before) != 1:
            raise RuntimeError(f"Unexpected Nexys sources: {before!r} in {path}")
        text = text.replace(before, after)
    path.write_text(text)


subprocess.run([sys.executable, root / "scripts/monitor-overlay.py", src], check=True)
shutil.copytree(root / "rtl/monitor", board / "monitor")
# Only the Nexys module reference has a fixed clock frequency.
patch(board / "monitor/scr1_monitor_axi_lite.v", [
    ("ASSOCIATED_BUSIF S_AXI,", "FREQ_HZ 30000000, ASSOCIATED_BUSIF S_AXI,")])
patch(board / "src/nexys4ddr_scr1.sv", [
    ("scr1_top_axi\ni_scr1 (", """wire [447:0] mon_snapshot;
scr1_top_axi
i_scr1 (
    .mon_snapshot(mon_snapshot),
    .mon_rst_n(),"""),
    ("i_soc (", "i_soc (\n    .mon_snapshot(mon_snapshot),")])
patch(board / "project.tcl", [
    ("add_files -norecurse -fileset $obj $files", """add_files -norecurse -fileset $obj [list monitor/scr1_monitor_pkg.sv monitor/event_buffer.sv monitor/scr1_step_monitor.sv monitor/scr1_tcm_monitor.sv monitor/scr1_monitor.sv monitor/scr1_monitor_axi_lite.v]
add_files -norecurse -fileset $obj $files"""),
    ('"source_mgmt_mode" -value "DisplayOnly"', '"source_mgmt_mode" -value "All"'),
    ("CONFIG.NUM_MI {6}", "CONFIG.NUM_MI {7}"),
    ("  validate_bd_design", "  source -notrace ./monitor.tcl\n  validate_bd_design")])
