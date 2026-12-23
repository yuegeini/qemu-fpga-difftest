"""Compare the GDB snapshots to the independent simulation tap after a run."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from controller.monitor import unpack


def check(directory):
    report = json.loads((directory / "report.json").read_text())
    if report["status"] != "PASS" or report["monitor_transport"] != "axi4-lite":
        raise ValueError(f"{directory}: expected a successful MMIO run")
    trace = [json.loads(line) for line in (directory / "trace.jsonl").read_text().splitlines()]
    observed = [row["monitor"] for row in trace if "monitor" in row]
    direct = [unpack(line) for line in (directory / "monitor.log").read_text().splitlines(True)
              if line != "reset\n"]
    n = report["matched_steps"]
    if not n or len(observed) != n or len(direct) <= n:
        raise ValueError(f"{directory}: incomplete trace")
    if direct[-n-1]["seq"] != report["monitor_base_seq"] or direct[-n:] != observed:
        raise ValueError(f"{directory}: monitor tap differs from MMIO")
    print(f'{directory.name}: PASS {n} steps, {report["monitor_events"]} events, '
          f'{report["seconds"]:.3f} s, decoded snapshots match')
    return n, report["monitor_events"]


if __name__ == "__main__":
    if not sys.argv[1:]:
        sys.exit("usage: python3 tests/monitor/check_mmio.py logs/...-verify [...]")
    totals = [check(Path(d)) for d in sys.argv[1:]]
    print("Total steps/events:", *map(sum, zip(*totals)))
