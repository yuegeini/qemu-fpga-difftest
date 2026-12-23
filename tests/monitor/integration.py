"""Fresh baseline/monitor pairs, or replay the six result directories in order."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from controller.monitor import unpack, compare_snapshot


def execute(*args, expected=0):
    p = subprocess.run([sys.executable, "verify.py", *args], cwd=ROOT, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(p.stdout, flush=True)
    assert p.returncode == expected
    return Path(p.stdout.splitlines()[0].split(": ", 1)[1])


def fresh():
    with tempfile.TemporaryDirectory() as work:
        def build(name):
            elf = Path(work) / "test.elf"
            subprocess.run(["riscv64-unknown-elf-gcc", "-nostdlib", "-march=rv32imc",
                            "-mabi=ilp32", "-T", "scr1-sdk/sw/hello/common/tcm.ld",
                            name, "-o", elf], check=True, cwd=ROOT)
            return elf
        args = ["--watch", "0xf0000100", "--until", "0xf000001a"]
        probe = execute(*args)
        monitored = execute("--monitor", *args)
        args = ["--elf", build("tests/controller/events.S"), "--steps", "15"]
        loop = execute(*args)
        repeated = execute("--monitor", *args)
        lanes = execute("--monitor", "--elf", build("tests/monitor/lanes.S"), "--steps", "17")
        injected = execute("--monitor", "--inject", "7:x5", expected=1)
        return probe, monitored, loop, repeated, lanes, injected


def rows(folder, steps, events=None, status="PASS"):
    result = json.loads((folder/"report.json").read_text())
    lines = [json.loads(v) for v in (folder/"trace.jsonl").read_text().splitlines()][2:]
    assert result["status"] == status and len(lines) == steps
    if events is None:
        assert all("monitor" not in row for row in lines)
    else:
        assert result["monitor_steps"] == steps and result["monitor_events"] == events
        for i, row in enumerate(lines, 1):
            snap = row["monitor"]
            assert snap["seq"] == (result["monitor_base_seq"] + i) % (1 << 32)
            assert snap["status"] & 0x183 == 1 and snap["pc"] == row["pc"]
            assert not compare_snapshot(snap, row["pc"], row["qemu_events"], row["access"])
    return lines


def paired(a, b):
    for base, mon in zip(a, b, strict=True):
        for key in ("step", "pc", "opcode", "before", "after", "targets", "qemu_events"):
            assert base[key] == mon[key], (base["step"], key)
    print(f"PASS {len(a)} baseline/monitor steps identical (registers, code, observed memory, QEMU)")


def check(probe, monitored, loop, repeated, lanes, injected):
    a = rows(monitored, 8, 3)
    b = rows(repeated, 15, 5)
    paired(rows(probe, 8), a)
    paired(rows(loop, 15), b)
    assert b[4]["pc"] == b[7]["pc"] and b[7]["before"] == b[7]["after"]
    assert b[4]["monitor"]["events"] == b[7]["monitor"]["events"]
    assert b[14]["monitor"]["exception"] and not b[14]["monitor"]["events"]
    c = rows(lanes, 17, 13)
    ops = [e for line in c for e in line["monitor"]["events"]]
    assert [e["write_mask"] for e in ops if e["wenb"]] == [15, 1, 2, 4, 8, 3, 12]
    assert min(e["address"] for e in ops) == 0xf0000000
    assert max(e["address"] for e in ops) == 0xf000ffff
    regs = c[-1]["targets"]["rtl"]["regs"]
    assert [regs[f"x{i}"] for i in range(11, 16)] == [0xfffffffe, 254, 0xfffffffe, 65534, 0xfffe6655]
    print("PASS 40 steps, 21 operations, all byte lanes, sign extension and misaligned SW")
    d = rows(injected, 7, 2, "MISMATCH")
    assert d[-1]["differences"] == [dict(field="x5", qemu=3, rtl=2)]
    print("PASS stop on injected x5 change at step 7")
    # Independent negative case. Run the SV bench and compare its deliberately
    # faulty SB observation with the reference of step 7 in the real probe.
    bench = ROOT/".tools/work/monitor/unit/Vtb_monitor"
    output = subprocess.check_output([bench], text=True)
    packed, = [v.split()[1] for v in output.splitlines() if v.startswith("MASK_CASE ")]
    words = [packed[k:k+8] for k in range(0, len(packed), 8)]
    snap = unpack(" ".join(reversed(words)) + "\n")
    ref = a[6]
    diff = compare_snapshot(snap, ref["pc"], ref["qemu_events"], ref["access"])
    assert diff == [dict(field="monitor.events[0].write_mask", qemu=2, rtl=3)], diff
    print("PASS isolated SV bench vs QEMU SB: data unchanged, only mask differs", diff)


if __name__ == "__main__":
    if len(sys.argv) not in (1, 7):
        sys.exit("Expected zero arguments or six log directories. See README.md.")
    check(*(map(Path, sys.argv[1:]) if len(sys.argv) > 1 else fresh()))
