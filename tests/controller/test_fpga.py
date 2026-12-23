"""Contract checks for Nexys attach, without any USB access."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import verify
from controller.model import BASE
from controller.run import NEXYS, run
from controller.targets import launch


class Board:
    def __init__(self):
        self.ids = NEXYS.copy()
        self.regs = dict(misa=0x40001104, mhartid=0)
        self.calls = []

    def both(self, op, **args):
        self.calls.append(op)
        if op == "connect":
            return {"rtl": self.regs}
        raise AssertionError(f"Unexpected operation {op}")

    def scr1(self, op):
        self.calls.append(op)
        if op == "identity":
            return self.ids
        raise AssertionError(op)


class AttachTests(unittest.TestCase):
    def setUp(self):
        self.pair, self.report = Board(), {}
        self.trace = io.StringIO()

    def synchronize(self):
        return 9

    def execute(self, probe_only=False):
        return run(self.pair, BASE, [(BASE, b"abcd")], 8, self.trace, self.report,
                   monitor=self, board=True, probe_only=probe_only,
                   events=None if probe_only else io.StringIO())

    def test_probe_only(self):
        self.assertEqual(self.execute(probe_only=True), 0)
        self.assertEqual(self.report["status"], "READY")
        self.assertEqual(self.report["matched_steps"], 0)
        self.assertEqual(self.pair.calls, ["connect", "identity"])
        self.assertEqual([json.loads(r)["phase"] for r in self.trace.getvalue().splitlines()],
                         ["connect", "identity", "monitor_probe"])

    def test_hart_and_board_mismatch_before_write(self):
        for bank in (self.pair.ids, self.pair.regs):
            for name in bank:
                self.pair.calls.clear()
                bank[name] ^= 1
                with self.subTest(field=name), self.assertRaises(RuntimeError):
                    self.execute()
                self.assertNotIn("write", self.pair.calls)
                bank[name] ^= 1

    def test_bad_snapshot_before_write(self):
        with patch.object(self, "synchronize", side_effect=ValueError("snapshot")):
            with self.assertRaisesRegex(ValueError, "snapshot"):
                self.execute()
        self.assertEqual(self.pair.calls, ["connect", "identity"])

    def test_cli_guards(self):
        for args in ["--target fpga", "--target fpga --adapter jlink --tck-khz 2501",
                     "--target fpga --adapter digilent-hs2 --tck-khz 0",
                     "--target fpga --adapter jlink --inject 1:x5", "--target fpga-sim --inject 2:x1",
                     "--target fpga-sim --no-memory-events", "--target fpga-sim --adapter jlink",
                     "--target fpga-sim --probe-only --steps 2", "--probe-only",
                     "--target fpga --adapter cmsis-dap --probe-only --elf x.elf"]:
            with self.subTest(args=args), patch("sys.argv", ["verify.py", *args.split()]), \
                    patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit) as ex:
                verify.parse()
            self.assertEqual(ex.exception.code, 2)

    def test_real_target_has_no_simulator_or_tcp_fallback(self):
        with tempfile.TemporaryDirectory() as tmp, patch("controller.targets.Worker") as worker, \
                patch("controller.targets.start_model") as start, \
                patch.dict("os.environ", {"SCR1_SOCKET": "/tmp/stale", "SCR1_SNAPSHOTS": "stale"}):
            for probe_only in (True, False):
                worker.reset_mock()
                with launch(None, Path(tmp), 1, monitor=True, target="fpga",
                            adapter="digilent-hs2", probe_only=probe_only):
                    pass
                self.assertEqual([c.args[1] for c in worker.call_args_list],
                                 ["rtl"] if probe_only else ["qemu", "rtl"])
                env = worker.call_args.args[-1]
                self.assertEqual(env["VERIFY_MODE"], "fpga")
                self.assertEqual(env["SCR1_TCK_KHZ"], "1000")
                self.assertNotIn("SCR1_SOCKET", env)
                self.assertNotIn("SCR1_SNAPSHOTS", env)
                start.assert_not_called()

    def test_board_identity_matches_pinned_sdk(self):
        header = Path("scr1-sdk/fpga/nexys4ddr/scr1/src/scr1_arch_custom.svh").read_text()
        for key, macro in (("soc_id", "SOC_ID"), ("build_id", "BLD_ID"), ("core_hz", "CORE_CLK_FREQ")):
            value = NEXYS[key]
            literal = f"32'd{value}" if key == "core_hz" else f"32'h{value:08x}"
            self.assertRegex(header, rf"SCR1_PTFM_{macro}\s+{literal}")
