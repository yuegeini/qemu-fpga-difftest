"""Log internal SCR1 signals in the original Verilator 5.020 probe."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import verify
from controller import targets


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("observe", "detail"):
        sys.exit("Usage: run.py observe|detail [--steps N] [--elf ELF]")
    mode = sys.argv.pop(1)
    args = verify.parse()
    if args.target != "verilator" or args.monitor:
        sys.exit("Internal signals require the basic Verilator model")
    obj = targets.MODEL.parent
    if not targets.MODEL.exists():
        subprocess.run(["scripts/build-probe.sh"], check=True, cwd=ROOT)
    include = Path("/usr/share/verilator/include")
    (ROOT / "logs").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=obj) as tmp:
        exe = Path(tmp) / mode
        subprocess.run(["g++", "-O2", "-Wall", "-pthread", "-I", obj, "-I", include,
                        "-I", include / "vltstd", "-DTCM_" + mode.upper(),
                        ROOT / "tests/preflight/jtag.cpp", obj / "verilated.o",
                        obj / "verilated_threads.o", obj / "Vscr1_top_axi__ALL.a",
                        "-o", exe], check=True)
        targets.MODEL = verify.MODEL = exe
        with tempfile.NamedTemporaryFile(dir=ROOT/"logs", prefix=mode+"-", suffix=".csv",
                                         delete=False) as trace:
            os.environ["TCM_TIMING_TRACE"] = trace.name
            print("Timing CSV", trace.name)
        return verify.main()


if __name__ == "__main__":
    sys.exit(main())
