// Functional CDC exercise of the SDK SCR1 core. Clocks use ideal edges.
// A unit is 1/16 of a CPU period. All TCK transitions lie between CPU edges.
#include "Vscr1_top_axi.h"
#include <cstdint>
#include <cstdio>
#include <stdexcept>
#include <string>

class Probe {
    Vscr1_top_axi dut;
    unsigned now = 0, cpu_edge = 8;
    const unsigned half;

    void advance(unsigned dt) {
        now += dt;
        while (cpu_edge <= now) {
            // One outstanding AXI read. External instruction memory repeats
            // ADDI x5, x5, 1, so executing zero or two instructions is observable.
            if (dut.clk) {
                dut.clk = 0;
                dut.eval();
            } else {
                dut.io_axi_imem_arready = !dut.io_axi_imem_rvalid;
                dut.eval();
                bool accept = dut.io_axi_imem_arvalid && dut.io_axi_imem_arready;
                bool done = dut.io_axi_imem_rvalid && dut.io_axi_imem_rready;
                auto id = dut.io_axi_imem_arid;
                dut.clk = 1;
                dut.eval();
                if (done) dut.io_axi_imem_rvalid = 0;
                if (accept) {
                    dut.io_axi_imem_rvalid = dut.io_axi_imem_rlast = 1;
                    dut.io_axi_imem_rid = id;
                    dut.io_axi_imem_rdata = 0x00128293;
                }
            }
            cpu_edge += 8;
        }
    }

    bool bit(bool tms, bool tdi = false, bool reading = false) {
        dut.tms = tms;
        dut.tdi = tdi;
        dut.eval();
        advance(half);
        if (reading && !dut.tdo_en) throw std::runtime_error("TDO disabled");
        bool out = dut.tdo;
        dut.tck = 1;
        dut.eval();
        advance(half);
        dut.tck = 0;
        dut.eval();
        return out;
    }

    // Enter and leave scans in Run-Test/Idle. Shift LSB first.
    uint64_t scan(bool ir, int length, uint64_t data) {
        bit(1);
        if (ir) bit(1);
        bit(0);
        bit(0);
        uint64_t result = 0;
        for (int i = 0; i < length; ++i)
            result |= uint64_t(bit(i == length-1, (data >> i) & 1, true)) << i;
        bit(1);
        bit(0);
        return result;
    }

    void select(unsigned op) { scan(true, 5, op); }

    uint64_t dmi(unsigned addr, unsigned op = 0, uint32_t data = 0) {
        return scan(false, 41, (uint64_t(addr) << 34) | (uint64_t(data) << 2) | op);
    }

    static void expect(const char *what, uint64_t got, uint64_t want) {
        if (got != want)
            throw std::runtime_error(std::string(what) + " got " + std::to_string(got)
                                     + " expected " + std::to_string(want));
    }

    uint32_t read_dm(unsigned addr) {
        dmi(addr, 1);
        auto response = dmi(0);
        expect("DMI status", response & 3, 0);
        return response >> 2;
    }

    void access(unsigned reg, bool write = false) {
        // Access Register, aarsize=32 bits, transfer=1.
        dmi(0x17, 2, 0x220000 | (write ? 0x10000 : 0) | reg);
        expect("abstractcs busy/cmderr", read_dm(0x16) & 0x1700, 0);
    }

    uint32_t read_reg(unsigned reg) {
        access(reg);
        return read_dm(4);
    }

    void write_reg(unsigned reg, uint32_t value) {
        dmi(4, 2, value);
        access(reg, true);
    }

    void step_test() {
        dmi(0x10, 2, 0x80000001); // haltreq
        expect("halt", read_dm(0x11) & 0x300, 0x300);
        dmi(0x10, 2, 1);
        write_reg(0x1005, 0);
        write_reg(0x7b1, 0x1000);
        write_reg(0x7b0, read_reg(0x7b0) | 4); // dcsr.step
        for (unsigned i = 1; i <= 3; ++i) {
            dmi(0x10, 2, 0x40000001); // resumereq
            dmi(0x10, 2, 1);
            expect("post-step halt", read_dm(0x11) & 0x300, 0x300);
            expect("step cause", (read_reg(0x7b0) >> 6) & 7, 4);
            expect("DPC", read_reg(0x7b1), 0x1000 + i * 4);
            expect("x5", read_reg(0x1005), i);
        }
    }

public:
    Probe(unsigned half_period, unsigned phase) : half(half_period) {
        dut.test_rst_n = dut.trst_n = dut.tms = 1;
        dut.fuse_idcode = 0xdeb11001;
        // No physical board, AXI data traffic or vendor IP.
        dut.clk = dut.tck = dut.pwrup_rst_n = dut.rst_n = dut.cpu_rst_n = 0;
        dut.eval();
        advance(16 * 24);
        dut.pwrup_rst_n = dut.rst_n = dut.cpu_rst_n = 1;
        dut.eval();
        advance(16 * 80 + phase);
    }

    void run() {
        for (int i = 0; i < 6; ++i) bit(1);
        bit(0);
        expect("IDCODE", scan(false, 32, 0), 0xdeb11001);
        select(0x10);
        expect("DTMCS", scan(false, 32, 0), 0x71);
        select(0x09);
        scan(false, 8, 9); // SCU STATUS read
        expect("SCU read command echo", scan(false, 8, 9) & 15, 9);
        select(0x11);
        dmi(0x10, 2, 1); // dmactive
        dmi(0x10, 1);
        expect("dmactive", dmi(0), 4);
        for (uint32_t pattern : {0x55555555u, 0xaaaaaaaau, 0xffffffffu, 0u,
                                 0x80000001u, 0x7ffffffeu, 0x01234567u, 0x89abcdefu}) {
            dmi(4, 2, pattern);
            dmi(4, 1);
            expect("DATA0", dmi(0), uint64_t(pattern) << 2);
        }
        step_test();
        dut.final();
    }
};

int main(int argc, char **argv) {
    const bool control = argc == 2 && std::string(argv[1]) == "--control";
    if (argc != 1 && !control) return 2;
    // At 30 MHz: 1, 1.6, 2 and 2.5 MHz. 1.6 MHz drifts across CPU phases.
    // Negative control only in simulation: 100 ns from the SDK XDC (10 MHz).
    for (unsigned half : {240u, 150u, 120u, 96u, 24u}) {
        if ((half == 24) != control) continue;
        int ok = 0;
        for (unsigned phase = 1; phase < 16; phase += 2) {
            try {
                Probe(half, phase).run();
                ++ok;
            } catch (const std::exception &e) {
                std::fprintf(stderr, "half=%u phase=%u/16: %s\n", half, phase, e.what());
            }
        }
        std::printf("TCK %.3f MHz, CPU/TCK %.2f: %d/8 passed\n",
                    240.0/half, half/8.0, ok);
        if (ok != 8) return 1;
    }
    if (control) return 0;
    std::puts("PASS: IDCODE, DTMCS, SCU echo, dmactive, DATA0 readback, halt and 3 steps per case");
}
