"""Decode the V1 snapshot and distinguish failed observations from mismatches."""
import io
import struct
import unittest

from controller.monitor import MONITOR_ID, MmioSnapshots, Snapshots, compare_snapshot


class MonitorTests(unittest.TestCase):
    ref = dict(step=1, pc=0xf0000012, kind="store", address=0xf0000101,
               size=1, data=3, word_address=0xf0000100, write_mask=2)
    # A byte store to lane 1, all bytes replicated on the RTL port.
    e0 = [0xf0000101, 0x010100a3, 0x03030303, 0, 3]

    @classmethod
    def line(cls, seq=1, status=0x15, record=None):
        words = [MONITOR_ID, seq, status, cls.ref["pc"], *(record or cls.e0), *([0]*5)]
        return " ".join(f"{word:08x}" for word in words) + "\n"

    def consume(self, raw):
        m = Snapshots(io.StringIO(raw))
        m.seq = 0
        return m.read()

    def compare(self, *args, **kwargs):
        return compare_snapshot(self.consume(self.line(*args, **kwargs)),
                                self.ref["pc"], [self.ref], self.ref)

    def test_mmio_reader(self):
        def bank(seq, status=0x15):
            return struct.pack("<14I", *(int(w,16) for w in self.line(seq, status).split()))
        data = iter([bank(0xffffffff,0x121), bank(0), bank(0)])
        reader = MmioSnapshots(lambda: next(data))
        self.assertEqual(reader.synchronize(), 0xffffffff)
        self.assertEqual(reader.read()["events"], [self.consume(self.line())["events"][0]])
        with self.assertRaisesRegex(ValueError, "SEQ"):
            reader.read()
        for raw in [bytes(56), bank(1,0x14), bank(1,0x1f), bank(1,0x115)]:
            reader = MmioSnapshots(lambda: raw)
            reader.seq = 0
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                reader.read()

    def test_mask_mismatch_when_data_match(self):
        self.assertEqual(self.compare(), [])
        bad = self.e0.copy()
        bad[1] |= 1 << 6
        self.assertEqual(self.compare(record=bad),
                         [dict(field="monitor.events[0].write_mask", qemu=2, rtl=3)])

    def test_protocol_and_count(self):
        self.assertEqual(self.compare(status=0x95)[0]["field"], "monitor.protocol_error")
        for status, count in [(0x11, 0), (0x19, 2)]:
            self.assertEqual(self.compare(status=status),
                             [dict(field="monitor.count", qemu=1, rtl=count)])

    def test_reject_incomplete_observations(self):
        for raw in ["", "reset\n", self.line()[:-1], self.line()*2, self.line(seq=2),
                    self.line(status=0x1f), self.line(status=0x115),
                    self.line(status=0x14), self.line(status=0x25),
                    self.line().replace("54434d01", "54434d02")]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.consume(raw)

    def test_boot_and_wrap(self):
        log = io.StringIO(self.line(seq=0xffffffff, status=0x121))
        m = Snapshots(log)
        self.assertEqual(m.synchronize(), 0xffffffff)
        at = log.tell()
        log.write(self.line(seq=0))
        log.seek(at)
        self.assertEqual(m.read()["seq"], 0)

    def test_load_data_and_raw_word_are_independent(self):
        ref = dict(self.ref, kind="load", write_mask=None)
        for word, data, field in [(0x300, 3, None), (0x400, 3, "selected"), (0x300, 4, "data")]:
            snap = self.consume(self.line(record=[0xf0000101, 0x05010011, word, data, 3]))
            diff = compare_snapshot(snap, ref["pc"], [ref], ref)
            self.assertEqual([d["field"] for d in diff],
                             ["monitor.events[0]." + field] if field else [])
