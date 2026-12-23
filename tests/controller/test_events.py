"""Contract between the SC-DT plugin and the single-step controller."""
from io import StringIO
import unittest

from controller.events import read_step
from controller.model import BASE


class EventTests(unittest.TestCase):
    marker = "I 2 0 0xf0000000\n"
    memory = {"0xf0000100": 0xabcd1234}
    regs = {"pc": BASE + 4, "mtvec": 0xffffff80, "mepc": 0, "mcause": 0}

    def parse(self, raw, access, regs=None):
        return read_step(StringIO(raw), 2, BASE, access, regs or self.regs,
                         self.memory, self.memory)

    def test_write_lanes(self):
        for size in (1, 2, 4):
            for lane in range(0, 4, size):
                with self.subTest(size=size, lane=lane):
                    addr = BASE + 256 + lane
                    data = int.from_bytes(bytes.fromhex("3412cdab")[lane:lane+size], "little")
                    raw = self.marker + f"W 2 0 0xf0000000 {addr:#x} {size} {data:#x}\n"
                    event, = self.parse(raw, dict(address=addr, kind="store", size=size))
                    self.assertEqual(event["word_address"], BASE + 256)
                    self.assertEqual(event["data"], data)
                    self.assertEqual(event["write_mask"], sum(1 << i for i in range(lane, lane+size)))

    def test_fault_vs_missing_callback(self):
        access = dict(address=BASE+257, kind="store", size=4)
        trap = dict(mepc=BASE, mcause=6, pc=0xffffff80, mtvec=0xffffff80)
        self.assertEqual(self.parse(self.marker, access, trap), [])
        for invalid in [self.regs, dict(trap, mepc=BASE+4), dict(trap, mcause=4),
                        dict(trap, pc=BASE+4)]:
            with self.assertRaises(ValueError):
                self.parse(self.marker, access, invalid)

    def test_invalid_or_incomplete_events(self):
        access = dict(address=BASE+256, kind="load", size=1)
        line = "R 2 0 0xf0000000 0xf0000100 1 0x34\n"
        valid = self.marker + line
        self.assertIsNone(self.parse(valid, access)[0]["write_mask"])
        self.assertEqual(self.parse(self.marker, None), [])
        with self.assertRaises(ValueError):
            self.parse(valid, None)
        for raw in ["", line, self.marker, self.marker*2, valid[:-1], valid+line,
                    valid.replace("R 2", "R 1"), valid.replace("R 2 0", "R 2 1"),
                    valid.replace("I 2", "I 3"), valid.replace("0000 ", "0004 "),
                    valid.replace("0100", "0101"), valid.replace("R", "W"),
                    valid.replace("1 0x34", "2 0x34"), valid.replace("0x34", "0x44")]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.parse(raw, access)
