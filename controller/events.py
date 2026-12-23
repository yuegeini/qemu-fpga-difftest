"""Synchronize QEMU's single-hart execution log with RV32IMC GDB stops."""
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def build_plugin(out, log):
    api = ROOT / ".tools/vendor/sc-dt/tools/bin/include"
    if not (api / "qemu-plugin.h").is_file():
        raise FileNotFoundError("QEMU plugin header missing. Run scripts/install-scdt.sh with SC-DT 2025.12.")
    local = ROOT / ".tools/root/usr"
    include = local if (local / "include/glib-2.0/glib.h").exists() else Path("/usr")
    if not (include / "include/glib-2.0/glib.h").exists():
        raise FileNotFoundError("Нужны заголовки libglib2.0-dev, см. README.md "
                                "или запустите с --no-memory-events")
    plugin = out / "qemu-memory.so"
    subprocess.run(["gcc", "-shared", "-fPIC", "-fvisibility=hidden", "-O2", "-Wall",
                    "-I", api, "-I", include / "include/glib-2.0",
                    "-I", include / "lib/x86_64-linux-gnu/glib-2.0/include",
                    ROOT / "controller/qemu_memory.c", "-o", plugin],
                   stdout=log, stderr=log, check=True)
    return plugin


def describe_event(event):
    mask = event["write_mask"]
    return (f"{event['kind']} 0x{event['address']:08x}, размер {event['size']}, "
            f"данные 0x{event['data']:08x}" + (f", маска {mask:04b}" if mask is not None else ""))


def read_step(stream, step, pc, access, regs, before, after):
    """GDB has stopped the vCPU. Its line-buffered callbacks must be complete."""
    raw = stream.read()
    lines = raw.splitlines()
    tag = f"{step} 0 0x{pc:08x}"
    if not raw.endswith("\n") or lines[0] != f"I {tag}":
        raise ValueError(f"Нет корректной отметки инструкции {tag}")
    # Dispatched instructions can trap without a successful memory operation.
    if access is None:
        if len(lines) != 1:
            raise ValueError("Неожиданное обращение к памяти")
        return []
    store = access["kind"] == "store"
    if len(lines) == 1:
        if (regs["mepc"] == pc and regs["pc"] == regs["mtvec"] & ~3
                and regs["mcause"] in ((6, 7) if store else (4, 5))):
            return []
        raise ValueError("Плагин не зарегистрировал обращение к памяти")
    if len(lines) != 2:
        raise ValueError("Несколько обращений за одну инструкцию RV32IMC")
    op, number, cpu, address_pc, addr, width, value = lines[1].split()
    if f"{number} {cpu} {address_pc}" != tag:
        raise ValueError("Событие другого шага, ядра или PC")
    addr, width, data = int(addr, 0), int(width), int(value, 0)
    if (op != ("W" if store else "R") or addr != access["address"]
            or width != access["size"] or addr % width):
        raise ValueError("Операция плагина не соответствует инструкции SCR1")
    word, lane = addr & ~3, addr & 3
    # Compare only the affected lanes, before sign extension of a load.
    mem = after if store else before
    expected = (mem[f"0x{word:08x}"] >> (8 * lane)) & ((1 << (8 * width)) - 1)
    if data != expected:
        raise ValueError(f"Плагин передал {data:#x}, в памяти QEMU {expected:#x}")
    return [dict(step=step, pc=pc, kind=access["kind"], address=addr, size=width,
                 data=data, word_address=word,
                 write_mask=((1 << width) - 1) << lane if store else None)]
