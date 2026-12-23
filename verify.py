#!/usr/bin/env python3
"""Run the SCR1 differential check from WSL."""
import argparse
from datetime import datetime
from contextlib import nullcontext
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
if __name__ == "__main__" and sys.prefix != str(ROOT / ".venv"):
    venv = ROOT / ".venv/bin/python"
    if not venv.exists():
        sys.exit("Нет окружения .venv, см. README.md")
    os.execv(venv,[str(venv),str(ROOT/"verify.py"),*sys.argv[1:]])

from controller.events import build_plugin, describe_event
from controller.model import check_range, disassembly, image
from controller.run import run
from controller.targets import MODEL, MONITOR_MODEL, launch
from controller.monitor import MmioSnapshots, Snapshots


def number(s):
    return int(s,0)


def parse():
    parser = argparse.ArgumentParser(description="Сравнить QEMU Syntacore и SCR1 через OpenOCD")
    parser.add_argument("--target", choices=("verilator", "fpga", "fpga-sim"), default="verilator",
                        help="fpga для Nexys, fpga-sim для проверки того же профиля через виртуальный JTAG")
    parser.add_argument("--adapter", choices=("digilent-hs2", "digilent-hs1", "jlink", "cmsis-dap"),
                        help="Внешний JTAG-адаптер SCR1 на JC, только с --target fpga")
    parser.add_argument("--tck-khz", type=int, help="Скорость адаптера в кГц, по умолчанию 1000, максимум 2500")
    parser.add_argument("--probe-only", action="store_true",
                        help="Остановить SCR1 и проверить идентификаторы и монитор без загрузки ELF и шагов")
    parser.add_argument("--elf",type=Path,help="ELF32 для TCM. По умолчанию тест из восьми шагов")
    parser.add_argument("--steps",type=int,help="Число шагов или лимит при --until (по умолчанию 8)")
    parser.add_argument("--until",type=number,help="Завершить при переходе к указанному PC")
    parser.add_argument("--watch",type=number,action="append",default=[],help="Дополнительное выровненное слово TCM, до 32 адресов")
    parser.add_argument("--inject",metavar="STEP:xN",help="Инвертировать бит 0 регистра RTL после шага STEP, например 3:x7")
    parser.add_argument("--monitor", action="store_true",
                        help="Сверять аппаратный монитор TCM в Verilator с событиями QEMU")
    parser.add_argument("--monitor-mmio", action="store_true",
                        help="Читать снимки через GDB, виртуальный JTAG и AXI4-Lite")
    parser.add_argument("--no-memory-events", action="store_true",
                        help="Отключить регистрацию обращений плагином QEMU")
    parser.add_argument("--timeout",type=float,default=45,help="Таймаут одного запроса к GDB, с")
    a = parser.parse_args()
    a.board = a.target != "verilator"
    if a.target == "fpga":
        if not a.adapter:
            parser.error("--target fpga требует --adapter для внешнего JTAG на JC")
        if a.tck_khz is None:
            a.tck_khz = 1000
        if not 1 <= a.tck_khz <= 2500:
            parser.error("Допустимая частота TCK для SCR1 от 1 до 2500 кГц")
    elif a.adapter or a.tck_khz is not None:
        parser.error("--adapter и --tck-khz применимы только к --target fpga")
    if a.board and a.inject is not None:
        parser.error("Инъекции запрещены в режиме Nexys")
    if a.probe_only and (not a.board or a.elf or a.watch or a.steps is not None or a.until is not None):
        parser.error("--probe-only требует fpga или fpga-sim и не принимает параметры программы")
    a.monitor_mmio = a.monitor_mmio or a.board
    a.monitor = a.monitor or a.monitor_mmio
    if a.monitor and a.no_memory_events:
        parser.error("--monitor требует включённого плагина QEMU")
    a.steps = 8 if a.steps is None else a.steps
    if a.steps <= 0 or not math.isfinite(a.timeout) or a.timeout <= 0:
        parser.error("Нужны положительные --steps и --timeout")
    if a.inject:
        if not re.fullmatch(r"[1-9][0-9]*:x(?:[1-9]|[12][0-9]|3[01])",a.inject):
            parser.error("--inject ожидает STEP:x1 … STEP:x31")
        n,reg = a.inject.split(":")
        if int(n)>a.steps:
            parser.error("Номер инъекции превышает лимит шагов")
        a.inject = (int(n),reg)
    if len(a.watch)>32 or any(w%4 for w in a.watch):
        parser.error("--watch поддерживает до 32 адресов с выравниванием 4")
    if a.until is not None and a.until % 2:
        parser.error("--until требует чётный адрес")
    return a


def fmt(value):
    return f"0x{value:08x}" if isinstance(value,int) else str(value)


def describe(r):
    lines = [r["status"],f"Совпавших шагов: {r.get('matched_steps',0)}"]
    label = {"fpga": "FPGA", "fpga-sim": "Verilator (профиль Nexys)", "verilator": "Verilator"}[r["target"]]
    lines.append("SCR1: " + label)
    if "identity" in r:
        ids = r["identity"]
        lines.append(f"Nexys SOC_ID {fmt(ids['soc_id'])}, BLD_ID {fmt(ids['build_id'])}, "
                     f"CLK {ids['core_hz']} Гц, монитор {fmt(ids['monitor_id'])}")
    if "probe_seq" in r:
        lines.append(f"SEQ при подключении: {r['probe_seq']}")
    if r.get("probe_only"):
        lines[1] = "Проверка подключения без загрузки ELF и выполнения шагов"
    if "step" in r:
        lines.append(f"Шаг {r['step']}, PC {fmt(r['pc'])}, {r.get('opcode','')} {r['instruction'] or ''}")
    if "qemu_memory" in r:
        m = r["qemu_memory"]
        lines.append(f"Память QEMU: записей {m['stores']}, чтений {m['loads']}, исключений {m['faults']}")
        for event in r.get("qemu_events", []):
            lines.append("  " + describe_event(event))
    if "monitor_steps" in r:
        lines.append(f"Монитор TCM: снимков {r['monitor_steps']}, событий {r['monitor_events']}")
        if "monitor" in r:
            for event in r["monitor"]["events"]:
                lines.append(f"  {label} " + describe_event(event))
    if r.get("injected"):
        lines.append(f"Контрольная ошибка в RTL: {r['injected']['register']} XOR 1")
    if "differences" in r:
        lines.append(f"Первое расхождение ({r['phase']}):")
        for d in r["differences"]:
            lines.append(f"  {d['field']}: QEMU {fmt(d['qemu'])}, {label} {fmt(d['rtl'])}")
    if "error" in r:
        lines.append(f"Этап {r['phase']}: {r['error']}")
    if "next_pc" in r:
        lines.append(f"Итоговый PC {fmt(r['next_pc'])}")
    return "\n".join(lines)


def main():
    a = parse()
    out = ROOT/"logs"/datetime.now().strftime("%Y-%m-%d-%H%M%S-%f-verify")
    out.mkdir(parents=True)
    print("Результаты:",out,flush=True)
    report = dict(status="ERROR", phase="prepare", target=a.target, probe_only=a.probe_only,
                  adapter=a.adapter, tck_khz=a.tck_khz, steps_requested=0 if a.probe_only else a.steps,until=a.until,
                  watch=a.watch,injection_request=a.inject,timeout=a.timeout)
    clock = time.monotonic()
    try:
        for addr in a.watch:
            check_range(addr,4)
        elf = None if a.probe_only else out/"test.elf"
        with (out/"build.log").open("w") as log:
            entry, segments, listing = None, [], {}
            if not a.probe_only:
                if a.elf:
                    elf.write_bytes(a.elf.read_bytes())
                else:
                    subprocess.run(["riscv64-unknown-elf-gcc","-nostdlib","-march=rv32imc",
                                    "-mabi=ilp32","-T","scr1-sdk/sw/hello/common/tcm.ld",
                                    "tests/preflight/probe.S","-o",elf],cwd=ROOT,
                                   stdout=log,stderr=log,check=True)
                report.update(elf=str(a.elf or "tests/preflight/probe.S"),
                              sha256=hashlib.sha256(elf.read_bytes()).hexdigest())
                entry,segments = image(elf)
                listing = disassembly(elf)
            if a.target != "fpga" and not (MONITOR_MODEL if a.monitor else MODEL).exists():
                script = "scripts/build-monitor.sh" if a.monitor else "scripts/build-probe.sh"
                subprocess.run([script], cwd=ROOT, stdout=log, stderr=log, check=True)
            plugin = None
            if not a.probe_only and not a.no_memory_events:
                report["phase"] = "build_plugin"
                plugin = build_plugin(out, log)
        report["phase"] = "launch"
        event_log = (out / "qemu-memory.log").open("x+") if plugin else nullcontext()
        with (event_log as events, (out/"trace.jsonl").open("w") as trace,
              launch(elf, out, a.timeout, plugin, monitor=a.monitor, target=a.target,
                     adapter=a.adapter, tck_khz=a.tck_khz, probe_only=a.probe_only) as pair,
              ((out/"monitor.log").open() if a.monitor and not a.monitor_mmio else nullcontext()) as snapshots):
            monitor = None
            if a.monitor:
                report["monitor_transport"] = "axi4-lite" if a.monitor_mmio else "verilator"
                monitor = MmioSnapshots(pair.monitor) if a.monitor_mmio else Snapshots(snapshots)
            status = run(pair,entry,segments,a.steps,trace,report,
                         fault=a.inject,watch=a.watch,until=a.until,listing=listing,events=events,
                         monitor=monitor, board=a.board, probe_only=a.probe_only)
    except (Exception,KeyboardInterrupt) as exc:
        status = 2
        report.update(status="ERROR",error=f"{type(exc).__name__}: {exc}")
        if a.board and report["phase"] in ("connect", "identity", "monitor_probe"):
            diagnostic = out/"openocd.log"
            if diagnostic.exists():
                errors = [line.strip() for line in diagnostic.read_text(errors="replace").splitlines()
                          if line.startswith("Error:") or "Unexpected SCR1 JTAG chain" in line]
                if errors:
                    report["error"] += " " + errors[0]
            report["error"] += " См. openocd.log и rtl.log. Проверьте адаптер, JC и образ с монитором."
    report["seconds"] = round(time.monotonic()-clock,3)
    (out/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
    summary = describe(report)
    (out/"report.txt").write_text(summary+"\n")
    print(summary)
    return status


if __name__=="__main__":
    sys.exit(main())
