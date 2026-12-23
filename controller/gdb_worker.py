"""One isolated GDB session. Only this file runs under GDB's Python."""
import json
import os
import traceback
import shlex

import gdb

GPR = [f"x{i}" for i in range(32)]
CSR = "mstatus mtvec mie mscratch mepc mcause mtval".split()
REGS = ["pc", *GPR, *CSR]
BASE, END = 0xf0000000, 0xf0010000


def cmd(s):
    output = gdb.execute(s, to_string=True)
    if output:
        os.write(2, output.encode())
    return output


def read_reg(name):
    return int(gdb.parse_and_eval("$" + name)) & 0xffffffff


def put(name, value):
    if name not in REGS:
        raise ValueError(name)
    cmd(f"set ${name}=0x{value:x}")


def mem(addr, size):
    return bytes(gdb.selected_inferior().read_memory(addr, size))


def connect():
    # GDB creates a separate process group for a remote pipe. Bind its
    # lifetime to GDB even if the worker has to be stopped on a timeout.
    cmd("set confirm off")
    cmd("set pagination off")
    cmd("set remotetimeout 15")
    cmd("set trust-readonly-sections off")
    if os.environ["VERIFY_TARGET"] == "rtl":
        if os.environ["VERIFY_MODE"] == "verilator":
            options = "-f tests/preflight/virtual.cfg"
        else:
            options = ("-l " + shlex.quote(os.environ["SCR1_OPENOCD_LOG"])
                       + " -f controller/nexys.cfg -f controller/nexys-init.cfg")
        cmd("target extended-remote | exec setpriv --pdeathsig KILL openocd " + options)
        cmd("monitor halt")
    else:
        plugin = os.environ.get("SCR1_MEMORY_PLUGIN")
        cmd("target remote | exec setpriv --pdeathsig KILL scripts/qemu-scdt "
            "-M scr1,nexys=on,core-freq=30,ipic=on,clk-blob=off "
            "-cpu syntacore-scr1 -m 128M -nic none -bios default -S "
            "-gdb stdio -display none -serial none -monitor none"
            + (" -plugin " + shlex.quote(plugin) if plugin else ""))
    return {r: read_reg(r) for r in REGS + ["misa","mhartid","marchid","mimpid"]}


def snapshot():
    # Invalidate GDB caches even when an instruction leaves the PC unchanged.
    cmd("maintenance flush register-cache")
    regs = {r: read_reg(r) for r in REGS}
    pc = regs["pc"]
    insn = None
    if BASE <= pc <= END-2 and not pc & 1:
        low = mem(pc, 2)
        if low[0] & 3 != 3:
            insn = low
        elif pc <= END-4:
            insn = low + mem(pc+2, 2)
    result = {"regs":regs, "code":insn.hex() if insn else None}
    if insn:
        result["asm"] = gdb.selected_frame().architecture().disassemble(pc, count=1)[0]["asm"]
    return result


def write_chunk(addr, data):
    if not BASE <= addr < addr + len(data) <= END:
        raise ValueError("outside TCM")
    gdb.selected_inferior().write_memory(addr, data)
    if mem(addr, len(data)) != data:
        raise RuntimeError(f"ELF readback failed at 0x{addr:08x}")


class Session:
    trap = None

    def request(self, op, **args):
        if op == "connect":
            return connect()
        if op == "write":
            write_chunk(args["addr"], bytes.fromhex(args["hex"]))
            return True
        if op == "init":
            for name in GPR[1:] + CSR:
                put(name, {"mstatus":0x1880, "mtvec":0xffffff80}.get(name, 0))
            put("pc",args["entry"])
            return snapshot()
        if op == "identity":
            if os.environ["VERIFY_TARGET"] != "rtl" or os.environ["VERIFY_MODE"] == "verilator":
                raise ValueError("Identity requires Nexys")
            return {key: int.from_bytes(mem(addr, 4), "little")
                    for key, addr in (("soc_id", 0xff000000), ("build_id", 0xff001000),
                                      ("core_hz", 0xff002000), ("monitor_id", 0xff003000))}
        if op == "monitor":
            if os.environ["VERIFY_TARGET"] != "rtl":
                raise ValueError("Monitor is available on SCR1 only")
            # Read the complete register bank, then check SEQ and STATUS again.
            base = 0xff003000
            data = mem(base, 56)
            if len(data) != 56 or mem(base + 4, 8) != data[4:12]:
                raise ValueError("Monitor snapshot changed during read")
            return data.hex()
        if op == "read":
            return {f"0x{addr:08x}": int.from_bytes(mem(addr,4),"little")
                    for addr in args["words"]}
        if op == "step":
            # Stop at exception entry even if the trap handler is an infinite loop.
            addr = args["trap"]
            if self.trap != addr:
                if self.trap is not None:
                    cmd("delete breakpoints")
                cmd(f"hbreak *0x{addr:x}")
                self.trap = addr
            cmd("stepi")
            if args.get("fault"):
                if os.environ["VERIFY_TARGET"] != "rtl" or os.environ["VERIFY_MODE"] != "verilator":
                    raise RuntimeError("fault injection is restricted to virtual RTL")
                reg = args["fault"]
                put(reg, read_reg(reg) ^ 1)
            return snapshot()
        raise ValueError(op)


session = Session()
for line in os.fdopen(0, "r", closefd=False):
    try:
        reply = {"result": session.request(**json.loads(line))}
    except Exception as exc:
        traceback.print_exc()
        reply = {"error": str(exc)}
    os.write(1, ("\n@VERIFY " + json.dumps(reply) + "\n").encode())

# On normal EOF end the target before GDB can detach and resume it.
try:
    if os.environ["VERIFY_TARGET"] == "qemu":
        cmd("kill")
    elif gdb.selected_inferior().connection is not None:
        if os.environ["VERIFY_MODE"] != "verilator":
            cmd("monitor halt")
            if session.trap is not None:
                cmd("delete breakpoints")
        cmd("disconnect")
except gdb.error as exc:
    os.write(2, str(exc).encode() + b"\n")
