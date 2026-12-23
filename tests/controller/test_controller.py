"""Small tests of decoding and the stop-on-first-mismatch rule, without sockets."""
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from controller.model import BASE, END, image, memory_access
from controller.run import run


class ControllerTests(unittest.TestCase):
    def test_decoding_against_assembler(self):
        cases = [
            ("c.lw x8,124(x9)", "load", 124, 4),
            ("c.sw x8,68(x9)", "store", 68, 4),
            ("c.lwsp x8,252(x2)", "load", 252, 4),
            ("c.swsp x8,196(x2)", "store", 196, 4),
            ("sb x8,-1(x9)", "store", -1, 1),
            ("sh x8,-14(x9)", "store", -14, 2),
            ("lhu x8,-2(x9)", "load", -2, 2),
            ("lbu x8,7(x9)", "load", 7, 1),
            ("lw x8,1(x9)", "load", 1, 4),
            ("sw x8,129(x9)", "store", 129, 4),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"test.elf"
            text = '.section .text.crt,"ax"\n.globl _start\n_start:\n' + "\n".join(c[0] for c in cases) + "\n"
            subprocess.run(["riscv64-unknown-elf-gcc","-nostdlib","-march=rv32imc",
                            "-mabi=ilp32","-T","scr1-sdk/sw/hello/common/tcm.ld",
                            "-x","assembler","-","-o",out],input=text,text=True,check=True)
            entry, segments = image(out)
            self.assertEqual(entry, BASE)
            data = segments[0][1]
            for ins,kind,offset,width in cases:
                length = 2 if ins.startswith("c.") else 4
                code, data = data[:length], data[length:]
                actual = memory_access(code.hex(), {"x9":BASE+32,"x2":BASE+32})
                self.assertEqual(actual,dict(address=BASE+32+offset,kind=kind,size=width),ins)

    def test_out_of_tcm(self):
        with self.assertRaises(ValueError):
            memory_access("83240410",{"x8":END-256})

    def test_memory_divergence_stops_before_second_step(self):
        class Pair:
            calls = 0

            def both(self, op, **args):
                def state(pc):
                    return {"regs":{"pc":pc,"x8":0,"mtvec":0xffffff80},
                            "code":"13000000", "asm":"nop"}
                if op == "connect":
                    return dict.fromkeys(("rtl","qemu"), {"misa":0x40001104,"mhartid":0})
                if op == "init":
                    return dict.fromkeys(("rtl","qemu"), state(BASE))
                if op == "step":
                    self.calls += 1
                    return dict.fromkeys(("rtl","qemu"), state(BASE+4))
                if op == "read":
                    return {"qemu":{"0xf0000100":0},"rtl":{"0xf0000100":self.calls}}
                raise AssertionError(op)

        pair, trace, report = Pair(), io.StringIO(), {}
        self.assertEqual(run(pair,BASE,[],8,trace,report,watch=[BASE+256]),1)
        self.assertEqual(pair.calls,1)
        self.assertEqual(report["differences"],[dict(field="0xf0000100",qemu=0,rtl=1)])
        self.assertEqual(json.loads(trace.getvalue().splitlines()[-1])["step"],1)


if __name__ == "__main__":
    unittest.main()
