// Collect setup values on N, then complete a record with the synchronous
// response on N+1. A response and the next request can share an edge.
module scr1_tcm_monitor (
    input logic clk, rst_n, running, start_step, close_step,
    input logic [31:0] cycle,
    input logic req, ack, cmd,
    input logic [1:0] width_code, resp, shift,
    input logic [31:0] addr, rdata,
    input scr1_monitor_pkg::port_b_t b,
    output logic push, protocol_error, boundary_error,
    output scr1_monitor_pkg::record_t data_o
);
    import scr1_monitor_pkg::*;
    logic pending;
    record_t saved, setup;
    wire fire = req && ack;
    wire activity = fire || b.renb || b.wenb;
    wire request_error = (req && !ack) ||
                         (b.renb != (fire && !cmd)) ||
                         (b.wenb != (fire && cmd)) ||
                         (b.wenb && b.webb == 0) ||
                         (fire && (width_code == 3 ||
                            (width_code == 1 && addr[0]) ||
                            (width_code == 2 && |addr[1:0])));
    wire response_error = resp != ((pending && saved.fire) ? 2'b01 : 2'b00);

    always_comb begin
        setup = '0;
        setup.addr = addr;
        setup.fire = fire;
        setup.cmd = cmd;
        setup.width_code = width_code;
        setup.rd = b.renb;
        setup.wr = b.wenb;
        setup.mask = b.webb;
        setup.index_b = b.addrb;
        setup.raw = b.wenb ? b.datab : '0;
        setup.cycle = cycle;
        data_o = saved;
        data_o.resp = resp;
        if (saved.rd && !saved.wr) begin
            data_o.raw = b.qb;
            data_o.shift = shift;
            data_o.rdata = rdata;
        end
    end

    // A final response on entry to DHALTED belongs to the previous RUN.
    assign push = pending && (running || close_step);
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            pending <= 0;
            saved <= '0;
            protocol_error <= 0;
            boundary_error <= 0;
        end else begin
            pending <= running && activity;
            if (running && activity) saved <= setup;
            if (running || close_step) begin
                protocol_error <= (!start_step && protocol_error) ||
                                  request_error || response_error;
                boundary_error <= close_step && (req || b.renb || b.wenb);
            end
        end
    end
endmodule
