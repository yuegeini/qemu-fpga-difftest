"""Integration suite with both simulators. Run from the project root."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def verify(expected, *args):
    command = [sys.executable, "verify.py", *args]
    p = subprocess.run(command, text=True, stdout=subprocess.PIPE)
    print(p.stdout, flush=True)
    assert p.returncode == expected, p.returncode
    directory = Path(p.stdout.splitlines()[0].split(": ",1)[1])
    report = json.loads((directory / "report.json").read_text())
    rows = [json.loads(row) for row in (directory / "trace.jsonl").read_text().splitlines()]
    return report, rows[2:]


report, rows = verify(0, "--watch", "0xf0000100", "--until", "0xf000001a")
assert report["status"] == "PASS" and report["matched_steps"] == len(rows) == 8
assert [r['pc'] - 0xf0000000 for r in rows] == [0,2,4,8,10,14,18,22]
for side in ("qemu", "rtl"):
    assert rows[-1]["targets"][side]["regs"]["x9"] == 0x30d
    assert rows[5]["after"][side]["0xf0000100"] == 13
    assert rows[6]["after"][side]["0xf0000100"] == 0x30d

assert report["qemu_memory"] == dict(stores=2, loads=1, faults=0)
assert all(row["qemu_events"] == [] for row in rows[:5])
assert [(e["step"], e["address"], e["data"], e["write_mask"])
        for row in rows for e in row["qemu_events"]] == [
            (6, 0xf0000100, 13, 15), (7, 0xf0000101, 3, 2), (8, 0xf0000100, 0x30d, None)]
assert report["qemu_events"] == rows[-1]["qemu_events"]

with tempfile.TemporaryDirectory() as tmp:
    elf = Path(tmp)/"events.elf"
    subprocess.run(["riscv64-unknown-elf-gcc","-nostdlib","-march=rv32imc",
                    "-mabi=ilp32","-T","scr1-sdk/sw/hello/common/tcm.ld",
                    "tests/controller/events.S","-o",elf],check=True)
    report, rows = verify(0, "--elf", str(elf), "--steps", "15")
    assert report["qemu_memory"] == dict(stores=3, loads=2, faults=1)
    events = [e for row in rows for e in row["qemu_events"]]
    assert [e["step"] for e in events] == [5, 8, 12, 13, 14]
    assert all(e["pc"] == rows[e["step"]-1]["pc"] for e in events)
    assert events[0] == dict(events[1], step=5)
    assert rows[7]["before"] == rows[7]["after"]
    assert events[2]["write_mask"] == 12 and events[2]["data"] == 0xffff
    assert events[3]["data"] == 0xff and rows[12]["targets"]["qemu"]["regs"]["x11"] == 0xffffffff
    assert events[4]["data"] == 0xffff000d
    assert rows[-1]["qemu_events"] == [] and rows[-1]["targets"]["qemu"]["regs"]["mcause"] == 6

report, rows = verify(0, "--no-memory-events", "--steps", "6")
assert "qemu_memory" not in report and all("qemu_events" not in row for row in rows)
assert rows[-1]["access"]["kind"] == "store"

report, rows = verify(1, "--inject", "3:x7")
assert report["status"] == "MISMATCH" and report["step"] == len(rows) == 3
assert report["pc"] == 0xf0000004
assert report["differences"] == [dict(field="x7",qemu=12,rtl=13)]

with tempfile.TemporaryDirectory() as tmp:
    elf = Path(tmp)/"mcounten.elf"
    subprocess.run(["riscv64-unknown-elf-gcc","-nostdlib","-march=rv32imc_zicsr",
                    "-mabi=ilp32","-T","scr1-sdk/sw/hello/common/tcm.ld",
                    "tests/controller/mcounten.S","-o",elf],check=True)
    report, rows = verify(1, "--elf", str(elf), "--steps", "2")
    assert report["status"] == "MISMATCH" and report["step"] == len(rows) == 1
    assert dict(field="mcause",qemu=2,rtl=0) in report["differences"]
    assert dict(field="x6",qemu=0,rtl=5) in report["differences"]

report, _ = verify(2, "--timeout", "0.15")
assert report["status"] == "ERROR" and "TimeoutError" in report["error"]
print("PASS: matching trace, repeated stores, trap, plugin disabled, injected fault, MCOUNTEN mismatch, timeout")
