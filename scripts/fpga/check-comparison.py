"""Audit routed timing, CDC endpoint sets and DRC counts against the reference."""
from collections import Counter
from pathlib import Path
import re
import sys
from compare import load, rows, timing


def cdc(text):
    paths = Counter()
    for line in text.splitlines():
        if re.match(r"^\s*\d+\s+CDC-\d+\s+(Critical|Warning|Info)\s", line):
            fields = line.split()
            paths[fields[1], fields[2], fields[-2], fields[-1]] += 1
    if not paths:
        raise ValueError("Missing CDC report details")
    return paths


def drc(text):
    return {r[0]: (r[1], int(r[-1])) for r in rows(text) if len(r) == 4 and r[-1].isdigit()}


def audit(directory):
    print(directory.name)
    text = load(directory / "timing.rpt")
    print("Clock checks", re.findall(r"checking (\w+) \(([1-9]\d*)\)", text))
    print("Timing met", "All user specified timing constraints are met" in text)
    print("Routing errors", re.search(r"nets with routing errors\.+\s*:\s*(\d+)", load(directory / "routing.rpt"))[1])
    print("Bus skew violations", load(directory / "bus-skew.rpt").count("VIOLATED"))
    for name in ("CPU_CLK", "JTAG_TCK"):
        clk = re.search(r"^\s*" + name + r"\s+([0-9.]+)\s+\{", load(directory / "clocks.rpt"), re.M)
        print(name, "period", clk[1])
    t = timing(text)
    for k in ("design/WNS", "design/WHS","CPU_CLK/WNS","CPU_CLK/WHS"):
        matches = [p for p in re.split(r"(?=Slack \((?:MET|VIOLATED)\))", text)
                   if re.search(r"Slack \(\w+\)\s*:\s*" + re.escape(f"{t[k]:.3f}") + r"ns", p)]
        if k.startswith("CPU"):
            matches = [p for p in matches if re.search("Path Group: +CPU_CLK", p)]
        if matches:
            print(k, t[k], re.findall(r"(?:Source|Destination|Path Group):\s+(\S+)", matches[0])[:3])
    paths = cdc(load(directory / "cdc.rpt"))
    rules = drc(load(directory / "drc.rpt"))
    print("CDC", Counter(p[1] for p in paths.elements()))
    print("DRC", rules)
    return paths, rules


def main(baseline, monitor):
    a, d = audit(baseline)
    b, e = audit(monitor)
    print("CDC endpoints added", b - a)
    print("CDC endpoints removed", a - b)
    print("DRC changes", [(k, d.get(k), e.get(k)) for k in sorted(set(d) | set(e)) if d.get(k) != e.get(k)])
    u, v = (drc(load(d / "methodology.rpt")) for d in (baseline, monitor))
    print("Methodology changes", [(k, u.get(k), v.get(k)) for k in sorted(set(u) | set(v)) if u.get(k) != v.get(k)])
    for p in sorted(monitor.glob("*-m??.rpt")):
        m = re.search(r"Slack \(\w+\)\s*:\s*(-?[0-9.]+)ns", load(p))
        if m:
            print(p.name, m[1], re.findall(r"(?:Source|Destination):\s+(\S+)",load(p))[:2])


if __name__ == "__main__":
    main(*map(Path,sys.argv[1:]))
