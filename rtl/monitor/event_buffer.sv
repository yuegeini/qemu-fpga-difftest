// Passive two-slot snapshot. Keep the first two records, saturate at 3+.
// clear starts a new window and can coincide with the first push.
module event_buffer #(
    parameter int WIDTH = 160
) (
    input logic clk, rst_n, clear, push,
    input logic [WIDTH-1:0] data_i,
    output logic [WIDTH-1:0] first, second,
    output logic [1:0] count,
    output logic overflow
);
    assign overflow = (count == 3);
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            count <= 0;
            first <= '0;
            second <= '0;
        end else if (clear) begin
            count <= {1'b0, push};
            first <= push ? data_i : '0;
            second <= '0;
        end else if (push && !overflow) begin
            if (count == 0) first <= data_i;
            if (count == 1) second <= data_i;
            count <= count + 1'b1;
        end
    end
endmodule
