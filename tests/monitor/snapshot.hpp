// Simulation transport only. Sample the published output after the rising
// edge, never internal Verilator names. No traffic on the guest data bus.
#include <cstdlib>

static void publish_snapshot(const Vscr1_top_axi& model) {
    static bool in_reset = true;
    static bool published = false;
    static FILE* log = nullptr;
    if (!log) {
        const char* path = std::getenv("SCR1_SNAPSHOTS");
        if (!path || !(log = std::fopen(path, "w"))) std::exit(5);
    }
    const auto& words = model.mon_snapshot;
    bool valid = words[2] & 1;
    if (!model.mon_rst_n && !in_reset) {
        std::fputs("reset\n", log);
        std::fflush(log);
    }
    in_reset = !model.mon_rst_n;
    if (valid && !published) {
        for (int i = 0; i < 14; ++i)
            std::fprintf(log, "%08x%c", words[i], i == 13 ? '\n' : ' ');
        if (std::fflush(log) || std::ferror(log)) std::exit(6);
    }
    published = valid;
}
