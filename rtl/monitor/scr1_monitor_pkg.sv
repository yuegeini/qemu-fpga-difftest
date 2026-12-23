// Fixed profile: Nexys SCR1 RV32IMC, 64 KiB TCM, 32-bit little-endian port.
package scr1_monitor_pkg;
    typedef struct packed {
        logic [1:0] state;
        logic       instret, no_commit, exc;
        logic [31:0] pc;
    } pipe_t;

    typedef struct packed {
        logic renb, wenb;
        logic [3:0] webb;
        logic [15:2] addrb;
        logic [31:0] datab, qb;
    } port_b_t;

    // Five little-endian 32-bit words. The first field is the highest word.
    typedef struct packed {
        logic [31:0] cycle;
        logic [31:0] rdata;
        logic [31:0] raw;
        logic [3:0] reserved;
        logic [1:0] shift, resp;
        logic [15:2] index_b;
        logic [3:0] mask;
        logic wr, rd;
        logic [1:0] width_code;
        logic cmd, fire;
        logic [31:0] addr;
    } record_t;
endpackage
