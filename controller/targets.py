"""Start isolated GDB sessions with either local USB JTAG or a Verilator socket."""
from contextlib import contextmanager, ExitStack, suppress
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / ".tools/root/usr"
MODEL = ROOT / ".tools/work/obj/Vscr1_top_axi"
MONITOR_MODEL = ROOT / ".tools/work/monitor/obj/Vscr1_top_axi"


def terminate(proc):
    # GDB's remote pipe also starts a shell and a simulator / OpenOCD.
    if proc.stdin:
        with suppress(BrokenPipeError):
            proc.stdin.close()
        with suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=1)
    if proc.poll() is None:
        with suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGTERM)
    with suppress(subprocess.TimeoutExpired):
        proc.wait(timeout=1)
    if proc.poll() is None:
        with suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
    proc.wait()
    for stream in (proc.stdin, proc.stdout):
        if stream:
            stream.close()


class Worker:
    def __init__(self, stack, name, elf, out, env):
        self.name = name
        self.log = stack.enter_context((out / (name + ".log")).open("wb", buffering=0))
        self.proc = subprocess.Popen(
            ["gdb-multiarch", "-nx", "-q", "-batch",
             "-iex", "set auto-load off", "-iex", "set debuginfod enabled off",
             "-x", "controller/gdb_worker.py", *([elf] if elf else [])],
            cwd=ROOT, env=dict(env, VERIFY_TARGET=name), start_new_session=True,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log, bufsize=0)
        stack.callback(terminate, self.proc)
        self.buf = b""

    def send(self, op, **args):
        data = (json.dumps(dict(op=op, **args))+"\n").encode()
        # Requests are bounded by the 512-byte transfer chunk.
        if self.proc.stdin.write(data) != len(data):
            raise RuntimeError(f"{self.name}: short command write")

    def receive(self, deadline, op):
        while True:
            while b"\n" in self.buf:
                line, self.buf = self.buf.split(b"\n", 1)
                if line.startswith(b"@VERIFY "):
                    reply = json.loads(line[8:])
                    if "error" in reply:
                        raise RuntimeError(f"{self.name} / {op}: {reply['error']}")
                    return reply["result"]
                if line:
                    self.log.write(line + b"\n")
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([self.proc.stdout], [], [], left)[0]:
                raise TimeoutError(f"{self.name} / {op}: превышено время ожидания GDB")
            data = os.read(self.proc.stdout.fileno(), 8192)
            if not data:
                raise RuntimeError(f"{self.name} / {op}: GDB отключился, см. {self.log.name}")
            self.buf += data


class Pair:
    def __init__(self, workers, timeout):
        self.workers = workers
        self.timeout = timeout

    def scr1(self, op):
        rtl = next(w for w in self.workers if w.name == "rtl")
        deadline = time.monotonic() + self.timeout
        rtl.send(op)
        return rtl.receive(deadline, op)

    def monitor(self):
        return bytes.fromhex(self.scr1("monitor"))

    def both(self, op, *, fault=None, **args):
        deadline = time.monotonic() + self.timeout
        for worker in self.workers:
            worker.send(op, **args, **({"fault":fault} if fault and worker.name == "rtl" else {}))
        return {w.name: w.receive(deadline, op) for w in self.workers}


def start_model(stack, env, out, timeout, monitor):
    tmp = stack.enter_context(tempfile.TemporaryDirectory(prefix="scr1-"))
    sock = Path(tmp) / "jtag"
    env["SCR1_SOCKET"] = str(sock)
    log = stack.enter_context((out/"verilator.log").open("wb"))
    if monitor:
        env["SCR1_SNAPSHOTS"] = str(out / "monitor.log")
    sim = subprocess.Popen([MONITOR_MODEL if monitor else MODEL, sock], stdout=log, stderr=log,
                           start_new_session=True, env=env, cwd=ROOT)
    stack.callback(terminate, sim)
    deadline = time.monotonic() + timeout
    while not sock.is_socket():
        if sim.poll() is not None or time.monotonic() >= deadline:
            raise RuntimeError("Verilator не создал Unix-сокет JTAG, см. verilator.log")
        time.sleep(.02)


@contextmanager
def launch(elf, out, timeout, plugin=None, *, monitor=False, target="verilator",
           adapter=None, tck_khz=1000, probe_only=False):
    with ExitStack() as stack:
        env = dict(os.environ, VERIFY_MODE=target,
                   PATH=f"{TOOLS}/bin:" + os.environ["PATH"])
        for key, path in (("OPENOCD_SCRIPTS", TOOLS / "share/openocd/scripts"),
                          ("TCL_LIBRARY", TOOLS / "share/tcltk/tcl8.6")):
            if path.is_dir():
                env[key] = str(path)
        for key in ("SCR1_MEMORY_PLUGIN", "SCR1_EVENT_LOG", "SCR1_SOCKET",
                    "SCR1_SNAPSHOTS", "SCR1_ADAPTER", "SCR1_TCK_KHZ"):
            env.pop(key, None)
        if plugin:
            env.update(SCR1_MEMORY_PLUGIN=str(plugin), SCR1_EVENT_LOG=str(out / "qemu-memory.log"))
        if target in ("fpga", "fpga-sim"):
            env["SCR1_OPENOCD_LOG"] = str(out / "openocd.log")
        if target == "fpga":
            if not adapter or not 1 <= tck_khz <= 2500:
                raise ValueError("Нужны адаптер и допустимая частота JTAG")
            env.update(SCR1_ADAPTER=adapter, SCR1_TCK_KHZ=str(tck_khz))
        elif target in ("verilator", "fpga-sim"):
            start_model(stack, env, out, timeout, monitor)
        else:
            raise ValueError(target)
        names = ("rtl",) if probe_only else ("qemu", "rtl")
        yield Pair([Worker(stack, name, elf, out, env) for name in names], timeout)
