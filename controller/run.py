"""One step is committed only after both stopped targets have replied."""
import json
from time import monotonic

from .monitor import MONITOR_ID, compare_snapshot
from .events import describe_event, read_step
from .model import differences, memory_access


def memory(pair, words):
    if not words:
        return {"qemu": {}, "rtl": {}}
    return pair.both("read", words=sorted(words))


def compare(states):
    return differences({name: s["regs"] for name,s in states.items()})


NEXYS = dict(soc_id=0x21042600, build_id=0x22011202, core_hz=30_000_000, monitor_id=MONITOR_ID)


def run(pair, entry, segments, steps, trace, report, *, fault=None, watch=(), until=None,
        listing=None, events=None, monitor=None, board=False, probe_only=False):
    def record(data):
        print(json.dumps(data, ensure_ascii=False), file=trace, flush=True)

    def fail(phase, diff):
        report.update(status="MISMATCH", phase=phase, differences=diff)
        return 1

    if events is not None:
        report["qemu_memory"] = {"loads": 0, "stores": 0, "faults": 0}
    if probe_only and not board:
        raise ValueError("Проверка подключения требует профиля Nexys")
    if board and (fault or monitor is None or (not probe_only and events is None)):
        raise ValueError("Для Nexys обязательны MMIO и сравнение без инъекций")
    report["phase"] = "connect" if board else "reset"
    reset = pair.both("connect")
    report["connected" if board else "reset"] = reset
    record({"phase":report["phase"], "targets":reset})
    for name, regs in reset.items():
        if regs["misa"] != 0x40001104 or regs["mhartid"] != 0:
            raise RuntimeError(f"{name}: ожидался SCR1 RV32IMC, hart 0")

    if board:
        report["phase"] = "identity"
        identity = pair.scr1("identity")
        report["identity"] = identity
        record(dict(phase="identity", identity=identity))
        for name, value in NEXYS.items():
            if identity[name] != value:
                raise RuntimeError(f"Nexys {name}: прочитано {identity[name]:#010x}, ожидалось {value:#010x}")
        report["phase"] = "monitor_probe"
        report["probe_seq"] = monitor.synchronize()
        record(dict(phase="monitor_probe", seq=report["probe_seq"]))
        if probe_only:
            report.update(status="READY", phase="probe_complete", matched_steps=0)
            return 0

    report["phase"] = "load"
    for start, data in segments:
        for i in range(0, len(data), 512):
            pair.both("write", addr=start+i, hex=data[i:i+512].hex())
    states = pair.both("init", entry=entry)
    initial_mem = memory(pair,set(watch))
    record({"phase":"init", "targets":states, "memory":initial_mem})
    diff = compare(states) + differences(initial_mem)
    if diff:
        return fail("init",diff)
    for k,v in states["qemu"]["regs"].items():
        if v != {"pc":entry,"mtvec":0xffffff80,"mstatus":0x1880}.get(k,0):
            raise RuntimeError(f"Ошибка установки начального регистра {k}")
    print(f"Обе цели остановлены на 0x{entry:08x}. Начальные состояния совпали.",flush=True)
    if monitor is not None:
        report.update(phase="monitor_init", monitor_steps=0, monitor_events=0)
        report["monitor_base_seq"] = monitor.synchronize()
        if board and report["monitor_base_seq"] != report["probe_seq"]:
            raise RuntimeError("За время загрузки ELF изменился SEQ монитора")
    report["matched_steps"] = 0
    for i in range(1,steps+1):
        start = monotonic()
        q = states["qemu"]
        pc, code = q["regs"]["pc"], q["code"]
        report.pop("opcode",None)
        report.pop("qemu_events", None)
        report.pop("monitor", None)
        report.update(phase="fetch", step=i, pc=pc, instruction=q.get("asm"))
        if code != states["rtl"]["code"]:
            diff = differences({k:{"bytes":v["code"]} for k,v in states.items()})
            record({"step":i, "phase":"fetch", "differences":diff})
            return fail("fetch",diff)
        if not code:
            raise ValueError(f"PC вне доступного кода TCM: 0x{pc:08x}")
        opcode = "0x" + bytes.fromhex(code)[::-1].hex()
        report["opcode"] = opcode
        asm = (listing or {}).get((pc,opcode),q["asm"])
        report["instruction"] = asm
        access = memory_access(code,q["regs"])
        words = set(watch)
        if access:
            first = access["address"]
            words.update((first & ~3, (first + access["size"]-1) & ~3))
        report["phase"] = "before"
        before = memory(pair,words)
        item = dict(step=i, pc=pc, opcode=opcode, instruction=asm, access=access,
                    before=before)
        diff = differences(before)
        if diff:
            record(dict(item, phase="before", differences=diff))
            return fail("before",diff)

        inject = fault[1] if fault and i == fault[0] else None
        report["phase"] = "step"
        states = pair.both("step",trap=q["regs"]["mtvec"] & ~3, fault=inject)
        if inject:
            report["injected"] = dict(step=i, register=inject, xor=1)
        report["phase"] = "after"
        after = memory(pair,words)
        if events is not None:
            report["phase"] = "qemu_events"
            try:
                observed = read_step(events, i, pc, access, states["qemu"]["regs"],
                                     before["qemu"], after["qemu"])
            except (OSError, ValueError) as exc:
                record(dict(item, phase="qemu_events", targets=states, after=after, error=str(exc)))
                raise
            item["qemu_events"] = report["qemu_events"] = observed
            if access:
                key = access["kind"] + "s" if observed else "faults"
                report["qemu_memory"][key] += 1
            report["phase"] = "after"
        diff = compare(states) + differences(after)
        if monitor is not None:
            report["phase"] = "monitor"
            try:
                snap = monitor.read()
            except (OSError, ValueError, RuntimeError) as exc:
                record(dict(item, phase="monitor", targets=states, after=after,
                            differences=diff, error=str(exc)))
                raise
            item["monitor"] = report["monitor"] = snap
            report["monitor_steps"] += 1
            report["monitor_events"] += len(snap["events"])
            diff.extend(compare_snapshot(snap, pc, observed, access))
            report["phase"] = "after"
        record(dict(item, phase="after", targets=states, after=after,
                    injection=inject, differences=diff, seconds=round(monotonic()-start,3)))
        next_pc = states["qemu"]["regs"]["pc"]
        print(f"{i:5d}  0x{pc:08x}  {opcode:<10}  {asm:<30} "
              f"{'DIFF' if diff else 'OK'}",flush=True)
        if events is not None and access:
            detail = describe_event(observed[0]) if observed else "исключение, доступа к памяти нет"
            print(f"       QEMU: {detail}", flush=True)
        if diff:
            return fail("after",diff)
        report["matched_steps"] = i
        if until is not None and next_pc == until:
            break
    if until is not None and next_pc != until:
        raise RuntimeError(f"Лимит шагов до достижения 0x{until:08x} исчерпан")
    if fault and "injected" not in report:
        raise RuntimeError("Проверка закончилась до внесения ошибки")
    report.update(status="PASS",phase="complete",next_pc=next_pc)
    return 0
