# SCR1 differential verification

**English** · [Русский](README.ru.md)

Run one RV32IMC program on Syntacore QEMU and an SCR1 implementation, stop after each instruction and report the first difference. The implementation can be SCR1 RTL in Verilator or a Nexys FPGA prototype. A passive SystemVerilog monitor records data accesses at the tightly coupled memory (TCM). It can reveal a repeated store or an unexpected byte mask even when the final memory word matches.

**Status.** The virtual JTAG path passed 40 steps with 21 memory events across three programs. Vivado 2023.1 built and routed the monitor design for Artix-7 xc7a100tcsg324-1 at 30 MHz. Physical board and USB JTAG operation still need validation.

## Architecture

```mermaid
flowchart TB
    C["Python controller · verify.py"] --> G1["GDB"]
    C --> G2["GDB"]
    G1 --> Q["Syntacore QEMU · scr1"]
    Q --> P["Memory plugin"]
    G2 --> O["OpenOCD"]
    O -->|Virtual JTAG| V["Verilator"]
    O -->|External JTAG on JC| F["Nexys FPGA"]
    V --> R["SCR1 + TCM"]
    F --> R
    R -.->|Observation only| M["Step and TCM monitor"]
    M --> A["AXI4-Lite snapshot"]
    A -->|GDB read| D["Compare state and events"]
    M -.->|Direct simulation tap| D
    P --> D
    G1 --> D
    G2 --> D
    D --> L["Report and instruction trace"]
```

Choose one SCR1 target per run. Both GDB sessions use local pipes. The virtual adapter uses a Unix socket. The controller loads the same ELF, verifies the readback and initial state, and compares instruction bytes, PC, x0-x31, selected machine CSRs and affected TCM words. The monitor adds event count, access kind, address, width, data and byte-lane checks. It holds up to two events per step. Missing or ambiguous observations stop the run.

## Set up on Linux or WSL2

The tested host is Ubuntu 24.04 x86-64 under WSL2. Use a short Linux path without spaces. Run commands from the root of this checkout. Git does not manage the external SDK or tool installations.

### 1. Host packages

```bash
sudo apt update
sudo apt install git build-essential python3 python3-venv python3-pip \
    gcc-riscv64-unknown-elf binutils-riscv64-unknown-elf verilator \
    gdb-multiarch openocd libglib2.0-dev libusb-1.0-0 util-linux \
    coreutils tar gzip curl
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

| Component | Tested version or role |
|---|---|
| Python 3.12, pyelftools 0.30 | ELF validation, controller and tests |
| RISC-V GCC 13.2 and binutils | Assemble, link and disassemble bare-metal tests |
| Verilator 5.020, C++, GNU Make | Build the RTL target and monitor tests |
| GDB Multiarch 15.1 with Python, OpenOCD 0.12.0 | RISC-V debug and JTAG |
| Host GCC, GLib development headers, libusb, setpriv | Plugin build, QEMU runtime and process management |
| Syntacore SC-DT 2025.12 | QEMU 9.2.3 SCR-Ubuntu-g168c1ce7 and plugin API v9 |

### 2. External SDK

Clone the SDK **inside this directory**. Its own Git submodules are initialized inside `scr1-sdk/`. No submodule belongs to this repository.

```bash
git clone https://github.com/syntacore/scr1-sdk.git scr1-sdk
git -C scr1-sdk checkout --detach aa2059f292f2e483fd1091ac626dc28e6da07f86
git -C scr1-sdk submodule update --init --jobs 3 -- scr1 fpga sw/sc-bl
git -C scr1-sdk submodule status
```

| External source | Expected location | Purpose |
|---|---|---|
| [SCR1 SDK](https://github.com/syntacore/scr1-sdk) | `scr1-sdk/` | Linker script `sw/hello/common/tcm.ld`, examples and build inputs |
| [SCR1](https://github.com/syntacore/scr1) | `scr1-sdk/scr1/` | RTL, revision `ebb5e355` |
| [FPGA projects](https://github.com/syntacore/fpga-sdk-prj) | `scr1-sdk/fpga/` | Nexys4 DDR configuration for simulation and FPGA, `66c9e52b` |
| [SCBL](https://github.com/syntacore/sc-bl) | `scr1-sdk/sw/sc-bl/` | Bootloader sources, `53d52c52`. The FPGA build uses the supplied `scbl.mem` |
| [Digilent board files](https://github.com/Digilent/vivado-boards/tree/d8d43ed9f3f7e367ee3de82782ed601d88305677) | `.tools/boards/` | FPGA only. The build downloads and checks the pinned Nexys4 DDR C.1 files |

Zephyr is optional and is left uninitialized. The monitor scripts insert observation ports in build copies. The original SDK checkout stays unchanged.

### 3. Syntacore QEMU

Obtain the Linux x86-64 SC-DT 2025.12 archive from [Syntacore](https://syntacore.com/tools/development-tools) under its terms. Substitute the actual local archive path. The installer checks the SHA-256 of the tested archive and extracts three files.

```bash
./scripts/install-scdt.sh /path/to/sc-dt-2025.12.tar.gz
./scripts/qemu-scdt -machine help | grep scr1
```

The expected files under `.tools/vendor/sc-dt/tools/bin/` are `qemu-system-riscv32`, `include/qemu-plugin.h` and `contrib/plugins/libexeclog.so`. The last file is for the optional trace probe. Keep the emulator and header from the same package. The main controller depends on the Syntacore `scr1` machine and `syntacore-scr1` CPU. Upstream QEMU is optional.

## Run without a board

```bash
python3 verify.py --target fpga-sim --probe-only
python3 verify.py --target fpga-sim --watch 0xf0000100
```

Expect READY, then PASS after eight steps of [probe.S](tests/preflight/probe.S). The final PC is `0xf000001a`. Register x9 and the watched word contain `0x0000030d`. The first run builds the required simulator. After changing RTL or the C++ harness, rebuild with `./scripts/build-probe.sh` for the basic model or `./scripts/build-monitor.sh` for the monitor model.

| Command | What it checks |
|---|---|
| `python3 verify.py` | QEMU and Verilator, architectural state and memory |
| `python3 verify.py --monitor` | Also compare direct monitor output with QEMU events |
| `python3 verify.py --monitor-mmio` | Read the snapshot via GDB and virtual JTAG |
| `python3 verify.py --target fpga-sim` | Exercise the Nexys profile, identity checks and MMIO in simulation |
| `python3 verify.py --inject 3:x7` | Expected MISMATCH at step 3 in the basic simulator |
| `python3 verify.py --help` | All modes, timeouts and options |

The simulator supplies constants for three board ID and clock registers. The monitor and its AXI4-Lite register bank run as RTL. The simulation omits physical USB, the bootloader, SmartConnect and DDR2.

### Run a custom test

```bash
mkdir -p .tools/work
riscv64-unknown-elf-gcc -nostdlib -march=rv32imc -mabi=ilp32 \
    -T scr1-sdk/sw/hello/common/tcm.ld tests/controller/events.S \
    -o .tools/work/events.elf
python3 verify.py --target fpga-sim --elf .tools/work/events.elf --steps 15
```

Use a single hart in machine mode with interrupts disabled. Place ELF32 little-endian load segments, code, stack and test data in `0xf0000000` through `0xf000ffff`. Initialize data in the ELF. Memory outside loaded segments can retain earlier board contents. Avoid self-modifying code, reading breakpoint-patched instructions and autonomous peripherals. The model differs from SCR1 for some CSRs, including MCOUNTEN. A mismatch requires investigation.

## FPGA and JTAG

The build scripts use Windows Vivado 2023.1 from WSL2 at `/mnt/c/Xilinx/Vivado/2023.1/bin/vivado.bat`. Install Artix-7 support and enable WSL interoperability. The optional `SCR1_BUILD_ROOT` must point to a short writable Windows directory under `/mnt/<drive>/` without spaces. Review Vivado WebTalk settings before building. Device-specific data collection can be mandatory.

```bash
./scripts/build-fpga.sh --check-monitor
./scripts/build-fpga.sh --monitor
```

The first command validates the block design. The second synthesizes, places, routes and generates the image. Running the script without arguments builds the original design. Check timing, DRC and CDC reports in `logs/`. The tested design retains eight critical CDC findings from the baseline. Verify the board revision and pin assignments before programming.

Load `artifacts/fpga/<run>/nexys4ddr_scr1_new.bit` with Vivado Hardware Manager. Use an external JTAG adapter on Pmod JC for SCR1. See the [SDK board guide](https://github.com/syntacore/scr1-sdk/blob/aa2059f292f2e483fd1091ac626dc28e6da07f86/docs/nexys4ddr_scr1_guide_en.pdf) for wiring. Make the adapter accessible to the Linux user. Select the actual adapter profile from `digilent-hs2`, `digilent-hs1`, `jlink` and `cmsis-dap`. These examples assume HS2.

```bash
python3 verify.py --target fpga --adapter digilent-hs2 --probe-only
python3 verify.py --target fpga --adapter digilent-hs2 --watch 0xf0000100
```

**The probe halts SCR1.** It checks TAP, hart, board IDs and monitor ID `0x54434d01` at `0xff003000` without loading an ELF. The second command overwrites test registers and ELF segments in TCM. Normal shutdown leaves SCR1 halted. The default TCK request is 1 MHz. Use `--tck-khz 500` for a slower link. The limit is 2.5 MHz for the 30 MHz core. The controller never programs Flash.

## Results and tests

Each run creates `logs/<timestamp>-verify/` with `report.txt`, `report.json`, `trace.jsonl` and tool logs. The key `rtl` identifies the SCR1 side. The report field `target` distinguishes hardware from simulation. Exit codes are 0 for READY or PASS, 1 for the first MISMATCH and 2 for ERROR. PASS covers only the executed steps.

```bash
.venv/bin/python -m unittest discover -s tests/controller -v
./tests/monitor/run.sh
python3 tests/controller/integration.py
.venv/bin/python tests/controller/fpga_integration.py
.venv/bin/python tests/monitor/integration.py
```

| Directory | Contents |
|---|---|
| [controller](controller/) | Python orchestration, GDB worker, OpenOCD profiles and QEMU plugin |
| [rtl/monitor](rtl/monitor/) | Step detection, TCM observation, event buffer and AXI4-Lite registers |
| [scripts](scripts/) | Software builds, simulator wiring and reference probes |
| [scripts/fpga](scripts/fpga/) | Vivado build, image checks and comparison of implementation reports |
| [tests](tests/) | Assembly programs, unit tests, virtual JTAG, CDC and integration tests |

Optional diagnostics include `./scripts/check-cdc.sh`, `./scripts/probe-scdt.sh`, `./tests/experiments/qemu-memory/run.sh` and `.venv/bin/python tests/experiments/tcm-timing/run.py detail --steps 8`. The internal timing probe depends on names generated by Verilator 5.020.

For the optional upstream `virt` smoke test, install `qemu-system-misc cmake ninja-build pkg-config tcl` and run `./scripts/preflight.sh`. The legacy `scripts/install-local.sh` uses an existing upstream QEMU build with `src/` and `build/`, cached Ubuntu packages, `patchelf` and Picolibc. It is separate from the setup above. For the SDK C example, use `bash scripts/install-libc.sh` followed by `./scripts/build-hello.sh`.

## External materials

External repositories, toolkits and board files retain their own licenses. Obtain them separately. This repository excludes vendor binaries, SDK checkouts, publications, build logs and bitstreams.
