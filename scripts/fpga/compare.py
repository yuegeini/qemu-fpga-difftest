"""Compare complete linked Nexys designs. Input is a pair of Vivado report directories."""
import csv
from pathlib import Path
import re
import sys


def load(path):
    return path.read_text(encoding="utf-8", errors="replace")


def rows(text):
    for line in text.splitlines():
        if line.startswith("|") and line.endswith("|"):
            yield [v.strip() for v in line.strip("|").split("|")]


def timing(text):
    result = {}
    for clk, pattern in [("design", r"^\s*WNS\(ns\).*\n[^\n]+\n\s*"),
                         ("CPU_CLK", r"^\s*CPU_CLK\s+"),
                         ("JTAG_TCK", r"^\s*JTAG_TCK\s+")]:
        match = re.search(pattern + r"(-?\d+\.\d+\s+-?\d+\.\d+\s+\d+\s+\d+\s+[^\n]+)", text, re.M)
        if not match or len(match[1].split()) != 12:
            raise ValueError(f"No full timing summary for {clk}")
        for key, v in zip("WNS TNS setup_failing setup_total WHS THS hold_failing hold_total WPWS TPWS width_failing width_total".split(), match[1].split()):
            result[clk + "/" + key] = float(v)
    return result


def metrics(root, suffix):
    util = load(root / ("utilization" + suffix + ".rpt"))
    if "xc7a100tcsg324-1" not in util or "2023.1" not in util:
        raise ValueError("Check device or tool version")
    timing_text = load(root / ("timing" + suffix + ".rpt"))
    if not re.search(r"^\s*CPU_CLK\s+\{[^}]+\}\s+33\.333\s+30\.000", timing_text, re.M):
        raise ValueError("Expected 30 MHz")
    data = {}
    for row in rows(util):
        key = row[0].rstrip("*")
        if key in {"Slice LUTs","LUT as Memory","LUT as Logic","Slice Registers","Slice",
                   "Unique Control Sets","Block RAM Tile","DSPs","Bonded IOB","BUFGCTRL","MMCME2_ADV","PLLE2_ADV"}:
            data.setdefault(key, float(row[1]))
    hier = load(root / ("hierarchy" + suffix + ".rpt"))
    names = {"nexys4ddr_scr1", "i_scr1", "i_core_top", "i_soc", "i_monitor", "mon_regs",
             "smartconnect_0", "i_tcm", "ddr2_sdram"}
    for row in rows(hier):
        if row[0] in names:
            for name, val in zip(["LUT","Logic","LUTRAM","SRL","FF","RAMB36","RAMB18","DSP"], row[2:], strict=True):
                data[row[0] + "/" + name] = float(val)
    for name in ("i_monitor", "mon_regs"):
        if name + "/LUT" not in data:
            if root.name != "baseline":
                raise ValueError(f"Missing {name} in {root}")
            for key in ["LUT","Logic","LUTRAM","SRL","FF","RAMB36","RAMB18","DSP"]:
                data[name + "/" + key] = 0
    if data["nexys4ddr_scr1/LUT"] != data["Slice LUTs"] or data["nexys4ddr_scr1/FF"] != data["Slice Registers"]:
        raise ValueError("Inconsistent utilization reports")
    data.update(timing(timing_text))
    return data


def main(root):
    for stage, suffix in [("synth", "-synth"), ("routed", "")]:
        if not (root / ("hierarchy" + suffix + ".rpt")).exists():
            if stage == "routed" and "--synth-only" in sys.argv:
                break
            raise FileNotFoundError("Missing complete " + stage + " reports")
        a = metrics(root / "baseline", suffix or "-routed")
        b = metrics(root, suffix)
        if set(a) != set(b):
            raise ValueError(f"Different columns: {set(a) ^ set(b)}")
        print(stage.upper())
        with (root / ("comparison-" + stage + ".csv")).open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["metric", "baseline", "monitor", "delta", "relative_percent"])
            for key in a:
                x, y = a[key], b[key]
                row = [key, f"{x:g}", f"{y:g}", f"{y-x:+.3f}",
                       f"{100 * (y-x)/x:+.2f}" if x and not key.startswith(("design/", "CPU_CLK/", "JTAG_TCK/")) else ""]
                writer.writerow(row)
                if "/" not in key or key.endswith(("/LUT", "/FF", "/WNS", "/WHS", "/WPWS")):
                    print(" ".join(row))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
