"""Generate an insertion-only overlay for the pinned Nexys SCR1 sources."""
from pathlib import Path
import difflib
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "scr1-sdk/scr1/src"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".tools/work/monitor"
if OUT.resolve().is_relative_to(ROOT / "scr1-sdk"):
    sys.exit("Refusing to overwrite SDK sources")
OUT.mkdir(parents=True, exist_ok=True)
patch = []


def overlay(rel, insertions):
    original = (SRC / rel).read_text()
    text = original
    for anchor, extra in insertions:
        if text.count(anchor) != 1:
            raise RuntimeError(f"Check SDK revision: expected one {anchor!r} in {rel}")
        text = text.replace(anchor, anchor + "\n" + extra)
    dest = OUT / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text)
    patch.extend(difflib.unified_diff(original.splitlines(True), text.splitlines(True),
                                      fromfile=rel, tofile=str(dest.relative_to(OUT))))
    return dest


pipe = "    output scr1_monitor_pkg::pipe_t mon_pipe,"
port = "    output scr1_monitor_pkg::port_b_t mon_b,"
shift = "    output logic [1:0] mon_shift,"
sources = {
    "core/pipeline/scr1_pipe_top.sv": [
        ("module scr1_pipe_top (", pipe),
        ("assign pipe2dm_pc_sample_o = curr_pc;", """
assign mon_pipe.state = pipe2dm_hart_status_o.dbg_state;
assign mon_pipe.pc = curr_pc;
assign mon_pipe.instret = instret;
assign mon_pipe.exc = exu_exc_req;
assign mon_pipe.no_commit = exu_no_commit;""")],
    "core/scr1_core_top.sv": [
        ("module scr1_core_top (", pipe),
        ("scr1_pipe_top i_pipe_top (", "    .mon_pipe(mon_pipe),")],
    "top/scr1_dp_memory.sv": [
        ("\n)\n(\n", port + "\n"),
        ("\n);\n", """
assign mon_b.renb = renb;
assign mon_b.wenb = wenb;
assign mon_b.webb = webb;
assign mon_b.addrb = addrb;
assign mon_b.datab = datab;
assign mon_b.qb = qb;
""")],
    "top/scr1_tcm.sv": [
        ("\n)\n(\n", port + "\n" + shift + "\n"),
        (") i_dp_memory (", "    .mon_b(mon_b),"),
        ("logic [1:0]                         dmem_rdata_shift_reg;",
         "assign mon_shift = dmem_rdata_shift_reg;")],
    "top/scr1_top_axi.sv": [
        ("module scr1_top_axi (", "    output logic [447:0] mon_snapshot,\n    output logic mon_rst_n,"),
        ("logic                                               core_rst_n_local;", """
scr1_monitor_pkg::pipe_t mon_pipe;
scr1_monitor_pkg::port_b_t mon_b;
logic [1:0] mon_shift;
assign mon_rst_n = core_rst_n_local;"""),
        ("scr1_core_top i_core_top (", "    .mon_pipe(mon_pipe),"),
        (") i_tcm (", "    .mon_b(mon_b),\n    .mon_shift(mon_shift),"),
        ("    else if (axi_imem_idle & axi_dmem_idle)     axi_reinit <= 1'b0;\nend", """
scr1_monitor i_monitor (
    .clk(clk), .rst_n(core_rst_n_local), .pipe_i(mon_pipe), .b(mon_b),
    .req(tcm_dmem_req), .ack(tcm_dmem_req_ack), .cmd(tcm_dmem_cmd),
    .width_code(tcm_dmem_width), .resp(tcm_dmem_resp), .shift(mon_shift),
    .addr(tcm_dmem_addr), .rdata(tcm_dmem_rdata), .snapshot(mon_snapshot)
);""")]
}

if len(sys.argv) == 1:
    # Simulation only. The physical board connects this same slave to SmartConnect.
    sources["top/scr1_top_axi.sv"] += [
        ("    output logic mon_rst_n,", """
    input logic mon_arvalid,
    output logic mon_arready, mon_rvalid,
    output logic [31:0] mon_rdata,
    output logic [1:0] mon_rresp,"""),
        ("    .addr(tcm_dmem_addr), .rdata(tcm_dmem_rdata), .snapshot(mon_snapshot)\n);", """
scr1_monitor_axi_lite i_mon_regs (
    .s_axi_aclk(clk), .s_axi_aresetn(mon_rst_n), .snapshot(mon_snapshot),
    .s_axi_araddr(io_axi_dmem_araddr[11:0]), .s_axi_arprot(io_axi_dmem_arprot),
    .s_axi_arvalid(mon_arvalid), .s_axi_arready(mon_arready),
    .s_axi_rready(io_axi_dmem_rready), .s_axi_rvalid(mon_rvalid),
    .s_axi_rresp(mon_rresp), .s_axi_rdata(mon_rdata),
    .s_axi_awaddr('0), .s_axi_awprot('0), .s_axi_awvalid(1'b0), .s_axi_awready(),
    .s_axi_wdata('0), .s_axi_wstrb('0), .s_axi_wvalid(1'b0), .s_axi_wready(),
    .s_axi_bready(1'b1), .s_axi_bvalid(), .s_axi_bresp()
);""")]

files = []
for manifest in ("core.files", "axi_top.files"):
    for rel in (SRC / manifest).read_text().splitlines():
        if rel:
            files.append(str(overlay(rel, sources.pop(rel)) if rel in sources else SRC / rel))
if sources:
    raise RuntimeError(f"Missing sources: {list(sources)}")
(OUT / "sources.f").write_text("\n".join(files) + "\n")
(OUT / "wiring.diff").write_text("".join(patch))
