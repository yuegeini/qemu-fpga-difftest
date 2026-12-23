// Observe the HDU window, including the first cycle of RUN. The debugger can
// execute a temporary EBREAK with instret=1 and no_commit=1 in that window.
module scr1_step_monitor (
    input logic clk, rst_n,
    input scr1_monitor_pkg::pipe_t pipe_i,
    output logic running, start_step, close_step,
    output logic [31:0] seq, pc, cycle,
    output logic [1:0] retired,
    output logic valid, exception, ambiguous
);
    localparam logic [1:0] RUN = 2'b01, DHALTED = 2'b10;
    logic prev_run;
    wire commit_step = pipe_i.instret && !pipe_i.no_commit;
    assign running = (pipe_i.state == RUN);
    assign start_step = running && !prev_run;
    assign close_step = !running && prev_run;
    logic [31:0] next_cycle;
    assign cycle = start_step ? 32'd0 : next_cycle;

    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            prev_run <= 0;
            seq <= 0;
            valid <= 0;
            retired <= 0;
            pc <= 0;
            exception <= 0;
            next_cycle <= 0;
            ambiguous <= 0;
        end else begin
            prev_run <= running;
            if (running) begin
                next_cycle <= cycle + 1;
                valid <= 0;
                if (start_step) begin
                    retired <= {1'b0, commit_step};
                    pc <= commit_step ? pipe_i.pc : '0;
                    exception <= commit_step && pipe_i.exc;
                    ambiguous <= 0;
                end else if (commit_step) begin
                    if (retired == 0) begin
                        pc <= pipe_i.pc;
                        exception <= pipe_i.exc;
                        retired <= 1;
                    end else begin
                        retired <= 2;  // 2 or more
                    end
                end
            end else if (close_step) begin
                valid <= 1;
                seq <= seq + 1;
                ambiguous <= (pipe_i.state != DHALTED) || (retired != 1);
            end
        end
    end
endmodule
