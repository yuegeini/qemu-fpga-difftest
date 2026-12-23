cd [get_property DIRECTORY [current_project]]
source -notrace ../mem_update.tcl
report_timing_summary -file ../timing.rpt
report_utilization -file ../utilization.rpt
report_drc -file ../drc.rpt
report_route_status -file ../routing.rpt
report_clocks -file ../clocks.rpt
report_io -file ../pins.rpt
report_cdc -details -file ../cdc.rpt
if {[file exists ../monitor/scr1_monitor_axi_lite.v]} {source -notrace ../monitor-reports.tcl}
puts "SCR1: generated $out_file"
