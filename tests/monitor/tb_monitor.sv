// Feed the observation pins only. No fault injection into the processor.
module tb_monitor;
    import scr1_monitor_pkg::*;
    logic clk, rst_n, req, ack, cmd;
    logic [1:0] width_code, resp, shift;
    logic [31:0] addr, rdata;
    pipe_t pipe_i;
    port_b_t b;
    logic [447:0] snapshot, held;
    wire [31:0] status = snapshot[95:64];
    wire [31:0] seq = snapshot[63:32];
    record_t first, second;
    assign first = snapshot[287:128];
    assign second = snapshot[447:288];
    scr1_monitor dut (.*);

    task automatic tick;
        #1; clk = 1; #1; clk = 0; #1;
    endtask
    task automatic idle(input logic [1:0] state);
        pipe_i = '0;
        pipe_i.state = state;
        pipe_i.pc = 32'hf0000012;
        b = '0;
        req = 0; ack = 1; cmd = 0; width_code = 0; resp = 0; shift = 0;
        addr = 32'hf0000101; rdata = 0;
    endtask
    task automatic store(input logic [31:0] value);
        idle(1);
        req = 1; cmd = 1;
        b.addrb = addr[15:2];
        b.wenb = 1; b.webb = 2; b.datab = value;
    endtask
    task automatic halt(input logic [1:0] reply);
        idle(2); resp = reply; tick();
    endtask
    task automatic check_case(input logic ok, input string label);
        if (!ok) $fatal(1, "%s: seq=%0d status=%h",label,seq,status);
        $display("PASS %s",label);
    endtask

    initial begin
        clk = 0; rst_n = 0; idle(0); tick(); rst_n = 1;
        check_case(snapshot[31:0] == 32'h54434d01 && !status[0] && seq == 0,"reset");
        store(32'h03030303); tick();
        idle(1); resp = 1; pipe_i.instret = 1; tick();
        pipe_i.pc += 4; pipe_i.no_commit = 1; pipe_i.exc = 1; resp = 0; tick();
        halt(0);
        check_case(status == 'h15 && seq == 1 && snapshot[127:96] == 32'hf0000012 &&
                   first.cycle == 0 && first.raw == 32'h03030303 && first.mask == 2 &&
                   first.resp == 1 && first.addr == 32'hf0000101, "SB at entry and debug EBREAK");
        held = snapshot;
        store(77); pipe_i.state = 3; pipe_i.instret = 1; tick(); halt(1);
        check_case(snapshot == held, "DRUN cannot overwrite a frozen snapshot");

        idle(1); pipe_i.instret = 1; pipe_i.exc = 1; tick(); halt(0);
        check_case(status == 'h51 && seq == 2 && first == '0 && second == '0,
                   "exception without a memory request");
        idle(1); req = 1; b.renb = 1; b.addrb = addr[15:2]; pipe_i.instret = 1; tick();
        idle(2); shift = 1; b.qb = 32'h98765432; rdata = 32'h00987654; resp = 1; tick();
        check_case(status == 'h15 && first.raw == 32'h98765432 && first.rdata == rdata &&
                   first.shift == 1 && first.resp == 1, "response on closing edge");

        store(11); tick(); resp = 1; b.datab = 22; pipe_i.instret = 1; tick(); halt(1);
        check_case(status == 'h19 && first.raw == 11 && second.raw == 22 &&
                   first.cycle == 0 && second.cycle == 1, "two consecutive writes");
        store(1); tick(); resp = 1; b.datab = 2; tick(); b.datab = 3; tick();
        b.datab = 4; pipe_i.instret = 1; tick(); halt(1);
        check_case(status == 'h1f && first.raw == 1 && second.raw == 2,
                   "overflow saturates and preserves first two records");
        store(1); req = 0; pipe_i.instret = 1; tick(); halt(0);
        check_case(status == 'h95 && first.wr && !first.fire, "port write without request");
        store(1); b.wenb = 0; pipe_i.instret = 1; tick(); halt(1);
        check_case(status == 'h95 && !first.wr && first.fire, "request without port write");
        store(1); pipe_i.instret = 1; tick(); halt(0);
        check_case(status == 'h95 && first.resp == 0, "missing response");
        idle(1); pipe_i.instret = 1; resp = 1; tick(); halt(0);
        check_case(status == 'h91, "unexpected response");
        store(1); b.webb = 0; pipe_i.instret = 1; tick(); halt(1);
        check_case(status == 'h95, "zero write mask");
        store(2); b.renb = 1; pipe_i.instret = 1; tick(); halt(1);
        check_case(status == 'h95 && first.raw == 2, "simultaneous read and write");
        idle(1); tick(); halt(0);
        check_case(status == 'h101, "no completed instruction");
        idle(1); pipe_i.instret = 1; tick(); tick(); halt(0);
        check_case(status == 'h121, "multiple completed instructions");
        idle(1); pipe_i.instret = 1; tick(); store(1); pipe_i.state = 2; tick();
        check_case(status[8] && status[0], "ambiguous boundary");
        store(1); tick(); rst_n = 0; #1;
        check_case(seq == 0 && status == 0 && first == '0, "reset during pending write");
        rst_n = 1; idle(1); pipe_i.instret = 1; tick(); halt(0);
        check_case(seq == 1 && status == 'h11, "recovery after reset");
        // Replay the SB of probe.S with the wrong byte enable. Only the
        // monitor pins are driven. The independent reference is from QEMU.
        store(32'h03030303); b.webb = 4'b0011; tick();
        idle(1); resp = 1; pipe_i.instret = 1; tick(); halt(0);
        check_case(status == 'h15 && first.mask == 3 && first.raw == 32'h03030303,
                   "preserve nonzero incorrect mask for comparison");
        $display("MASK_CASE %0112h", snapshot);
        $finish;
    end
endmodule
