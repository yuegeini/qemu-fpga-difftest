module tb_axi_lite;
    bit clk, rst_n, arvalid, rready, awvalid, wvalid, bready;
    logic [447:0] snapshot;
    logic [11:0] addr;
    wire arready, rvalid, awready, wready, bvalid;
    wire [31:0] data;
    wire [1:0] rresp, bresp;

    scr1_monitor_axi_lite dut (
        .s_axi_aclk(clk), .s_axi_aresetn(rst_n), .snapshot,
        .s_axi_araddr(addr), .s_axi_arprot('0), .s_axi_arvalid(arvalid),
        .s_axi_arready(arready), .s_axi_rvalid(rvalid), .s_axi_rready(rready),
        .s_axi_rdata(data), .s_axi_rresp(rresp),
        .s_axi_awaddr('0), .s_axi_awprot('0), .s_axi_awvalid(awvalid),
        .s_axi_awready(awready), .s_axi_wvalid(wvalid), .s_axi_wready(wready),
        .s_axi_wstrb('1), .s_axi_wdata('1), .s_axi_bvalid(bvalid),
        .s_axi_bready(bready), .s_axi_bresp(bresp)
    );

    task automatic tick;
        #2 clk = 1;
        #2 clk = 0;
        #1;
    endtask

    task automatic read_word(input logic [11:0] offset, input logic [31:0] value,
                             input logic [1:0] response);
        addr = offset;
        arvalid = 1;
        #1;
        if (!arready) $fatal(1, "AR stall");
        tick();
        snapshot = ~snapshot;
        addr = 0;
        repeat (3) begin
            if (arready || !rvalid || data !== value || rresp !== response)
                $fatal(1, "response at offset %h", offset);
            tick();
        end
        snapshot = ~snapshot;
        arvalid = 0;
        rready = 1;
        tick();
        rready = 0;
        if (rvalid || !arready) $fatal(1, "R completion");
    endtask

    task automatic write_error(input bit first_aw, first_w);
        awvalid = first_aw;
        wvalid = first_w;
        tick();
        if (awready == first_aw || wready == first_w ||
            bvalid != (first_aw && first_w)) $fatal(1, "AW/W timing");
        awvalid = !first_aw;
        wvalid = !first_w;
        tick();
        awvalid = 0;
        wvalid = 0;
        if (!bvalid || awready || wready || bresp != 2) $fatal(1, "BRESP");
        read_word(12'h034, 32'habcd000d, 0);
        if (!bvalid || bresp != 2) $fatal(1, "B stall");
        bready = 1;
        tick();
        bready = 0;
        if (bvalid || !awready || !wready) $fatal(1, "B completion");
    endtask

    initial begin
        tick();
        rst_n = 1;
        for (int i=0; i<14; ++i) snapshot[32*i +: 32] = 32'habcd0000 + i;
        for (int i=0; i<14; ++i) read_word(12'(4*i), 32'habcd0000 + i, 0);
        read_word(12'h038, 0, 2);
        read_word(12'h002, 0, 2);
        read_word(12'h040, 0, 2);
        read_word(12'hffc, 0, 2);
        write_error(1,0);
        write_error(0,1);
        write_error(1,1);
        arvalid = 1;
        awvalid = 1;
        tick();
        if (!rvalid || awready) $fatal(1, "reset precondition");
        rst_n = 0;
        #1;
        if (rvalid || bvalid || arready || wready || awready) $fatal(1, "reset");
        rst_n = 1;
        arvalid = 0;
        awvalid = 0;
        wvalid = 1;
        tick();
        if (bvalid || !awready || wready) $fatal(1, "stale AW");
        $display("PASS AXI4-Lite: 14 words, SLVERR, R/B stalls, AW/W order, reset");
        $finish;
    end
endmodule
