# The board BD is open. Keep the same domain and reset as core_clk_freq.
update_compile_order -fileset sources_1
create_bd_cell -type module -reference scr1_monitor_axi_lite mon_regs
create_bd_port -dir I -from 447 -to 0 mon_snapshot
connect_bd_net [get_bd_ports mon_snapshot] [get_bd_pins mon_regs/snapshot]
connect_bd_net [get_bd_pins clk_wiz_0/clk_out1] [get_bd_pins mon_regs/s_axi_aclk]
connect_bd_net [get_bd_pins riscv_rstn/peripheral_aresetn] [get_bd_pins mon_regs/s_axi_aresetn]
connect_bd_intf_net [get_bd_intf_pins smartconnect_0/M06_AXI] [get_bd_intf_pins mon_regs/S_AXI]
set registers [get_bd_addr_segs -of_objects [get_bd_intf_pins mon_regs/S_AXI]]
if {[llength $registers] != 1} {error "Expected a single AXI4-Lite segment for mon_regs"}
foreach space {axi_dmem axi_imem} {
    create_bd_addr_seg -range 0x00001000 -offset 0xFF003000 [get_bd_addr_spaces $space] $registers SEG_monitor_Reg
}
exclude_bd_addr_seg [get_bd_addr_segs axi_imem/SEG_monitor_Reg]
puts "SCR1: monitor [get_property CONFIG.PROTOCOL [get_bd_intf_pins mon_regs/S_AXI]] [get_property OFFSET [get_bd_addr_segs axi_dmem/SEG_monitor_Reg]]"
if {[get_property CONFIG.PROTOCOL [get_bd_intf_pins mon_regs/S_AXI]] ne "AXI4LITE" ||
    [get_property OFFSET [get_bd_addr_segs axi_dmem/SEG_monitor_Reg]] != 0xFF003000} {
    error "Unexpected monitor interface or address"
}
