// Local OpenOCD remote_bitbang probe. No Xilinx IP or external DRAM.
// Return jal x0,0 for instruction fetches outside TCM until GDB loads a test.
#include "Vscr1_top_axi.h"
#if defined(TCM_DETAIL) || defined(TCM_OBSERVE)
#include "Vscr1_top_axi___024root.h"
#endif
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include <cstdio>
#include <cstring>
#ifdef SCR1_OBSERVE
#include "../monitor/snapshot.hpp"
#endif

static Vscr1_top_axi dut;
static bool fetched = false;

static void tick() {
    dut.io_axi_imem_arready = !dut.io_axi_imem_rvalid;
    // GDB also reads code via the data bus when it inspects the current PC.
    dut.io_axi_dmem_arready = !dut.io_axi_dmem_rvalid;
    dut.clk = 0;
    dut.eval();
#ifdef SCR1_OBSERVE
    // Single-beat data reads only. Keep the existing boot stub outside this page.
    auto read_addr = dut.io_axi_dmem_araddr;
    bool mmio = (read_addr >> 12) == 0xff003;
    dut.mon_arvalid = mmio && dut.io_axi_dmem_arvalid && !dut.io_axi_dmem_rvalid;
    if (mmio) dut.io_axi_dmem_arready &= dut.mon_arready;
    dut.eval();
    if (dut.mon_arvalid && dut.io_axi_dmem_arlen != 0) std::abort();
#endif
    bool request = dut.io_axi_imem_arvalid && dut.io_axi_imem_arready;
    bool accepted = dut.io_axi_imem_rvalid && dut.io_axi_imem_rready;
    bool data_request = dut.io_axi_dmem_arvalid && dut.io_axi_dmem_arready;
    bool data_done = dut.io_axi_dmem_rvalid && dut.io_axi_dmem_rready;
    auto data_id = dut.io_axi_dmem_arid;
    auto id = dut.io_axi_imem_arid;
    if (request && !fetched) {
        printf("First AXI fetch 0x%08x\n", dut.io_axi_imem_araddr);
        fflush(stdout);
        if (dut.io_axi_imem_araddr != 0xffffff00u) std::exit(2);
        fetched = true;
    }
#if defined(TCM_DETAIL)
#include "../experiments/tcm-timing/detail.inc"
#elif defined(TCM_OBSERVE)
#include "../experiments/tcm-timing/observe.inc"
#endif
    dut.clk = 1;
    dut.eval();
#ifdef SCR1_OBSERVE
    publish_snapshot(dut);
#endif
    if (data_done) dut.io_axi_dmem_rvalid = 0;
    if (data_request) {
        dut.io_axi_dmem_rvalid = 1;
        dut.io_axi_dmem_rid = data_id;
        dut.io_axi_dmem_rlast = 1;
        dut.io_axi_dmem_rdata = 0x0000006f;
#ifdef SCR1_OBSERVE
        // Simulation stand-ins for the three input-only Nexys AXI GPIOs.
        // SOC_ID, BLD_ID and CORE_CLK_FREQ come from scr1_arch_custom.svh.
        switch (read_addr) {
            case 0xff000000: dut.io_axi_dmem_rdata = 0x21042600; break;
            case 0xff001000: dut.io_axi_dmem_rdata = 0x22011202; break;
            case 0xff002000: dut.io_axi_dmem_rdata = 30000000; break;
        }
        dut.io_axi_dmem_rresp = 0;
        if (mmio) {
            if (!dut.mon_rvalid) std::abort();
            dut.io_axi_dmem_rdata = dut.mon_rdata;
            dut.io_axi_dmem_rresp = dut.mon_rresp;
        }
#endif
    }
    if (accepted) dut.io_axi_imem_rvalid = 0;
    if (request) {
        dut.io_axi_imem_rvalid = 1;
        dut.io_axi_imem_rid = id;
        dut.io_axi_imem_rlast = 1;
        dut.io_axi_imem_rdata = 0x0000006f;
    }
}

int main(int argc, char **argv) {
    if (argc != 2) return 1;
    dut.test_rst_n = 1;
    dut.trst_n = 1;
    dut.fuse_idcode = 0xdeb11001;
    dut.tms = 1;
    for (int i=0; i<20; ++i) tick();
    dut.pwrup_rst_n = dut.rst_n = dut.cpu_rst_n = 1;
    for (int i=0; i<100; ++i) tick();
    if (!fetched) return 2;
    sockaddr_un addr{};
    addr.sun_family = AF_UNIX;
    if (strlen(argv[1]) >= sizeof addr.sun_path) return 3;
    strcpy(addr.sun_path, argv[1]);
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    if (bind(fd, (sockaddr*)&addr, sizeof addr) || listen(fd, 1)) {
        perror("listen"); return 4;
    }
    int peer = accept(fd, nullptr, nullptr);
    if (peer < 0) return 5;
    char buffer[2048];
    ssize_t n;
    while ((n = read(peer, buffer, sizeof buffer)) > 0) {
        for (int i=0; i<n; ++i) {
            char c = buffer[i];
            if (c >= '0' && c <= '7') {
                dut.tdi = c & 1;
                dut.tms = (c >> 1) & 1;
                dut.tck = (c >> 2) & 1;
                for (int j=0; j<8; ++j) tick();
            } else if (c == 'R') {
                char bit = dut.tdo ? '1' : '0';
                if (write(peer, &bit, 1) != 1) return 6;
            } else if (c == 'Q') return 0;
            // LED and reset signals are not wired on JC.
        }
    }
    return n < 0;
}
