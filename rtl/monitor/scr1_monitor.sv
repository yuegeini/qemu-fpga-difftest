// Output-only snapshot port for simulation. No backpressure or DUT controls.
module scr1_monitor (
    input logic clk, rst_n,
    input scr1_monitor_pkg::pipe_t pipe_i,
    input scr1_monitor_pkg::port_b_t b,
    input logic req, ack, cmd,
    input logic [1:0] width_code, resp, shift,
    input logic [31:0] addr, rdata,
    output logic [447:0] snapshot
);
    import scr1_monitor_pkg::*;
    logic running, start_step, close_step, valid, exception, ambiguous;
    logic push, overflow, protocol_error, boundary_error;
    logic [31:0] seq, pc, cycle, status;
    logic [1:0] retired, count;
    record_t data_o, first, second;

    scr1_step_monitor step_unit (
        .clk, .rst_n, .pipe_i, .running, .start_step, .close_step,
        .seq, .pc, .cycle, .retired, .valid, .exception, .ambiguous
    );
    scr1_tcm_monitor tcm_unit (
        .clk, .rst_n, .running, .start_step, .close_step, .cycle,
        .req, .ack, .cmd, .width_code, .resp, .shift, .addr, .rdata,
        .b, .push, .protocol_error, .boundary_error, .data_o
    );
    event_buffer #(.WIDTH($bits(record_t))) storage (
        .clk, .rst_n, .clear(start_step), .push, .data_i(data_o),
        .first, .second, .count, .overflow
    );
    assign status = {23'b0, ambiguous | boundary_error, protocol_error,
                     exception, retired, count, overflow, valid};
    assign snapshot = {second, first, pc, status, seq, 32'h54434d01};
endmodule
