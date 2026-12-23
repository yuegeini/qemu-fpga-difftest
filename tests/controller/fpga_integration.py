"""End-to-end Nexys diagnostics, always on the local virtual JTAG bridge."""
from contextlib import redirect_stdout
from pathlib import Path
import io
import json
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import verify
from controller import targets
from controller.monitor import unpack


def execute(*args, expected=0):
    output = io.StringIO()
    with patch("sys.argv", ["verify.py", "--target", "fpga-sim", *args]), redirect_stdout(output):
        rc = verify.main()
    print(output.getvalue(), flush=True)
    assert rc == expected, rc
    path = Path(output.getvalue().splitlines()[0].split(": ", 1)[1])
    result = json.loads((path / "report.json").read_text())
    rows = [json.loads(line) for line in (path / "trace.jsonl").read_text().splitlines()]
    assert result["target"] == "fpga-sim" and result["monitor_transport"] == "axi4-lite"
    assert "tap/device found: 0xdeb11001" in (path / "openocd.log").read_text().lower()
    return path, result, rows


def match(steps, events, *args):
    path, result, rows = execute(*args)
    assert result["status"] == "PASS" and result["matched_steps"] == steps
    assert result["monitor_steps"] == steps and result["monitor_events"] == events
    assert result["probe_seq"] == result["monitor_base_seq"]
    assert [r["phase"] for r in rows[:4]] == ["connect", "identity", "monitor_probe", "init"]
    direct = [unpack(line) for line in (path / "monitor.log").read_text().splitlines(True)
              if line != "reset\n"]
    assert direct[-steps-1]["seq"] == result["probe_seq"]
    assert direct[-steps:] == [r["monitor"] for r in rows[4:]]
    return rows[4:]


def build(src, directory):
    path = Path(directory) / (src.stem + ".elf")
    subprocess.run(["riscv64-unknown-elf-gcc", "-nostdlib", "-march=rv32imc_zicsr", "-mabi=ilp32",
                    "-T", "scr1-sdk/sw/hello/common/tcm.ld", src, "-o", path], check=True)
    return str(path)


def main():
    path, result, rows = execute("--probe-only")
    assert result["status"] == "READY" and result["matched_steps"] == 0
    assert [r["phase"] for r in rows] == ["connect", "identity", "monitor_probe"]
    for file in ("test.elf", "qemu.log", "qemu-memory.so", "qemu-memory.log"):
        assert not (path / file).exists()
    if not targets.MODEL.exists():
        subprocess.run(["scripts/build-probe.sh"], check=True)
    # The original stand-alone SCR1 has the same TAP and hart, but no board peripherals.
    with patch.object(targets, "MONITOR_MODEL", targets.MODEL):
        _, result, rows = execute(expected=2)
        assert result["phase"] == "identity" and result["status"] == "ERROR"
        assert [r["phase"] for r in rows] == ["connect", "identity"]
    print("PASS probe-only and rejection of the legacy stand-alone model", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        mismatch = build(Path("tests/controller/mcounten.S"), tmp)
        _, result, rows = execute("--elf", mismatch, "--steps", "2", expected=1)
        assert result["status"] == "MISMATCH" and result["matched_steps"] == 0
        assert rows[-1]["step"] == result["step"] == 1
        assert dict(field="mcause", qemu=2, rtl=0) in result["differences"]
        rows = match(8, 3, "--watch", "0xf0000100", "--until", "0xf000001a")
        assert rows[-1]["targets"]["rtl"]["regs"]["x9"] == 0x30d
        loop = build(Path("tests/controller/events.S"), tmp)
        rows = match(15, 5, "--elf", loop, "--steps", "15")
        assert rows[-1]["monitor"]["exception"] and not rows[-1]["monitor"]["events"]
        assert rows[-1]["targets"]["rtl"]["regs"]["mcause"] == 6
        lanes = build(Path("tests/monitor/lanes.S"), tmp)
        rows = match(17, 13, "--elf", lanes, "--steps", "17")
        assert rows[-1]["targets"]["rtl"]["regs"]["x15"] == 0xfffe6655
    print("PASS Nexys simulation: 40 steps and 21 memory events, first mismatch, MMIO vs direct")


if __name__ == "__main__":
    main()
