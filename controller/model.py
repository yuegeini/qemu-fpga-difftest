"""RV32IMC ELF validation, TCM address decoding and architectural comparisons."""
from elftools.elf.elffile import ELFFile

BASE, END = 0xf0000000, 0xf0010000
MASK = 0xffffffff


def check_range(addr, size):
    if not BASE <= addr < addr + size <= END:
        raise ValueError(f"Вне TCM SCR1: 0x{addr:08x}, размер {size}")


def image(path):
    with path.open("rb") as f:
        elf = ELFFile(f)
        if not (elf.elfclass == 32 and elf.little_endian and elf["e_machine"] == "EM_RISCV"
                and elf["e_type"] == "ET_EXEC" and not elf["e_flags"] & 0x0e):
            raise ValueError("Нужен исполняемый RISC-V ELF32 little-endian, ABI ilp32")
        entry = elf["e_entry"]
        executable = False
        segments = []
        for seg in elf.iter_segments(type="PT_LOAD"):
            addr, size, n = seg["p_paddr"], seg["p_memsz"], seg["p_filesz"]
            if not n and not size:
                continue
            check_range(addr, size)
            if addr != seg["p_vaddr"] or n > size or any(
                    a < addr + size and addr < a + len(b) for a,b in segments):
                raise ValueError("Некорректные, перекрывающиеся или перемещаемые PT_LOAD")
            executable |= bool(seg["p_flags"] & 1 and addr <= entry < addr+n)
            data = seg.data()
            if len(data) != n:
                raise ValueError("Усечённый ELF")
            segments.append((addr, data.ljust(size, b"\0")))
        if entry & 1 or not executable:
            raise ValueError("Недопустимая точка входа ELF")
        return entry, segments


def memory_access(code, regs):
    """Integer load/store, including all four compressed RV32C addressing forms."""
    ins = int.from_bytes(bytes.fromhex(code), "little")
    if len(code) == 8:
        op = ins & 127
        if op not in (0x03, 0x23):
            return None
        store = op == 0x23
        funct = (ins >> 12) & 7
        if funct not in ((0,1,2) if store else (0,1,2,4,5)):
            return None  # reserved encoding
        width = 1 << (funct & 3)
        rs = (ins >> 15) & 31
        imm = ((ins >> 25) << 5 | (ins >> 7) & 31) if store else ins >> 20
        imm = (imm ^ 2048) - 2048
    else:
        quadrant, funct = ins & 3, ins >> 13
        if quadrant not in (0,2) or funct not in (2,6):
            return None
        store, width = funct == 6, 4
        if quadrant == 0:  # C.LW / C.SW
            rs = 8 + ((ins >> 7) & 7)
            imm = ((ins >> 7) & 0x38) | ((ins >> 4) & 4) | ((ins << 1) & 64)
        elif store:  # C.SWSP
            rs = 2
            imm = ((ins >> 7) & 60) | ((ins >> 1) & 192)
        else:  # C.LWSP
            if (ins >> 7) & 31 == 0:
                return None
            rs = 2
            imm = ((ins >> 7) & 32) | ((ins >> 2) & 28) | ((ins << 4) & 192)
    addr = (regs[f"x{rs}"] + imm) & MASK
    check_range(addr, width)
    return dict(kind="store" if store else "load", address=addr, size=width)


def differences(values):
    return [{"field": k, "qemu": v, "rtl": values["rtl"][k]}
            for k,v in values["qemu"].items() if v != values["rtl"][k]]


def disassembly(path):
    """Match both PC and bytes. The SDK GDB can render compressed code as .insn."""
    import re
    import subprocess
    listing = subprocess.check_output(
        ["riscv64-unknown-elf-objdump", "-d", "-M", "numeric,no-aliases", path],
        text=True, errors="replace")
    names = {}
    for line in listing.splitlines():
        match = re.match(r"^\s*([0-9a-f]+):\s+([0-9a-f]{4,8})\s+(.+)", line)
        if match:
            addr, opcode, asm = match.groups()
            names[int(addr,16), "0x"+opcode] = " ".join(asm.split("#")[0].split())
    return names
