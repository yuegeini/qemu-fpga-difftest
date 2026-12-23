if {[version -short] ne "2023.1"} {error "Expected Vivado 2023.1"}
set_param board.repoPaths [list [file normalize ../../../boards]]
source -notrace ./project.tcl
if {[get_property PART [current_project]] ne "xc7a100tcsg324-1"} {error "Wrong part"}
update_compile_order -fileset sources_1
launch_runs synth_1 -jobs 4
wait_on_run synth_1
puts "SCR1: synth_1 [get_property STATUS [get_runs synth_1]]"
if {[get_property PROGRESS [get_runs synth_1]] ne "100%"} {error "Synthesis failed"}
open_run synth_1
report_utilization -file utilization-synth.rpt
report_utilization -hierarchical -hierarchical_depth 8 -file hierarchy-synth.rpt
report_timing_summary -file timing-synth.rpt
puts "SCR1: synthesis reports ready"
close_project
