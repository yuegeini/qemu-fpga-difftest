"""Verilator transport and SCR1-specific decoding for monitor snapshot v1."""
import re
import struct

from .model import BASE, MASK

MONITOR_ID = 0x54434D01


def decode_record(words):
    addr, meta, raw, rdata, cycle = words
    if meta >> 28:
        raise ValueError("Повреждены старшие биты записи TCM")
    fire, cmd = meta & 1, (meta >> 1) & 1
    code = (meta >> 2) & 3
    rd, wr = (meta >> 4) & 1, (meta >> 5) & 1
    mask, index = (meta >> 6) & 15, (meta >> 10) & 0x3fff
    resp, shift = (meta >> 24) & 3, (meta >> 26) & 3
    size = 1 << code if code < 3 else 0
    lane = addr & 3
    bits = (1 << (size * 8)) - 1
    selected = (raw >> (8 * lane)) & bits
    # Compare data as seen by the LSU. Check the physical word independently.
    return dict(address=addr, kind="store" if cmd else "load", size=size,
                word_address=BASE + (index << 2), write_mask=mask if wr else None,
                data=selected if wr else rdata & bits, cycle=cycle,
                fire=fire, renb=rd, wenb=wr, resp=resp, shift=shift,
                raw=raw, selected=selected, rdata=rdata)


def unpack(line):
    if not re.fullmatch(r"[0-9a-f]{8}( [0-9a-f]{8}){13}\n", line):
        raise ValueError("Неполный снимок или сброс монитора")
    words = [int(x, 16) for x in line.split()]
    return decode_words(words)


def decode_words(words):
    version, seq, status, pc = words[:4]
    if version != MONITOR_ID or not status & 1 or status >> 9:
        raise ValueError("Неизвестный формат или невалидный снимок")
    count = (status >> 2) & 3
    return dict(seq=seq, pc=pc, status=status, exception=bool(status & 64),
                events=[decode_record(words[i:i+5]) for i in (4, 9)[:count]])


class SnapshotReader:
    def read(self):
        snap = self._fetch()
        if snap["seq"] != (self.seq + 1) & MASK:
            raise ValueError(f"Нарушена последовательность SEQ: {self.seq} -> {snap['seq']}")
        self.seq = snap["seq"]
        status = snap["status"]
        if status & 2 or (status >> 2) & 3 == 3:
            raise ValueError("Переполнение буфера TCM")
        if status & 256 or (status >> 4) & 3 != 1:
            raise ValueError("Неоднозначная граница шага SCR1")
        return snap


class Snapshots(SnapshotReader):
    """One flushed line per published RUN window. Bootstrap occurs before init."""

    def __init__(self, stream):
        self.stream = stream
        self.seq = None

    def synchronize(self):
        self.seq = 0
        for line in self.stream:
            self.seq = 0 if line == "reset\n" else unpack(line)["seq"]
        return self.seq

    def _fetch(self):
        lines = self.stream.readlines()
        if len(lines) != 1:
            raise ValueError(f"За шаг получено снимков: {len(lines)}, ожидался один")
        return unpack(lines[0])


class MmioSnapshots(SnapshotReader):
    """Fetch only from the halted SCR1. Never fall back to the Verilator log."""

    def __init__(self, read_bank):
        self.read_bank = read_bank
        self.seq = None

    def _fetch(self):
        return decode_words(struct.unpack("<14I", self.read_bank()))

    def synchronize(self):
        self.seq = self._fetch()["seq"]
        return self.seq


def compare_snapshot(snap, pc, expected, access):
    """Only compare complete snapshots. Never derive observed values from QEMU."""
    diff = []

    def check(field, ref, actual):
        if ref != actual:
            diff.append(dict(field="monitor." + field, qemu=ref, rtl=actual))

    check("pc", pc, snap["pc"])
    check("protocol_error", False, bool(snap["status"] & 128))
    if access:
        check("exception", not expected, snap["exception"])
    check("count", len(expected), len(snap["events"]))
    for i, (ref, obs) in enumerate(zip(expected, snap["events"])):
        prefix = f"events[{i}]."
        for key in ("kind", "address", "size", "data", "word_address", "write_mask"):
            check(prefix + key, ref[key], obs[key])
        if ref["kind"] == "load":
            check(prefix + "shift", ref["address"] & 3, obs["shift"])
            check(prefix + "selected", ref["data"], obs["selected"])
    return diff
