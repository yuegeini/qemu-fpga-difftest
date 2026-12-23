"""Summarize measured values against SCR1 RTL, retaining per-field differences."""
import re
import sys
from pathlib import Path

cases = "initial mtvec_write mcounten ipic_cisv lw_misaligned sw_misaligned invalid ecall sll xnor".split()

def read(path):
    observations = {}
    for line in Path(path).read_text().splitlines():
        if line.startswith("OBS "):
            _, case, *pairs = line.split()
            if case in observations:
                raise ValueError(f"{path}: duplicate {case}")
            fields = dict(p.split("=") for p in pairs)
            if len(fields) != (7 if case == "initial" else 8) or not all(
                re.fullmatch("[0-9a-f]{8}", v) for v in fields.values()
            ):
                raise ValueError(f"{path}: malformed {case}")
            observations[case] = fields
    if list(observations) != cases:
        raise ValueError(f"{path}: incomplete or unordered measurements")
    return observations

if len(sys.argv) < 3:
    raise SystemExit("usage: compare-observations.py rtl.log candidate.log [...]")
reference = read(sys.argv[1])
for path in sys.argv[2:]:
    actual = read(path)
    print(f"\n{path} (RTL -> QEMU)")
    for case in cases:
        a, b = reference[case], actual[case]
        if a.keys() != b.keys():
            raise ValueError(f"{path}: {case} fields differ")
        diff = [f"{k} {v} -> {b[k]}" for k,v in a.items() if v != b[k]]
        print(f"{case:15} {', '.join(diff) or 'match'}")
