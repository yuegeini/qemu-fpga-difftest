# Resume a successful synth-only run in its own project directory.
if {[version -short] ne "2023.1"} {error "Expected Vivado 2023.1"}
set_param board.repoPaths [list [file normalize ../../../boards]]
open_project ./nexys4ddr_scr1/nexys4ddr_scr1.xpr
if {[get_property PROGRESS [get_runs synth_1]] ne "100%"} {error "Synthesis incomplete"}
if {[get_property NEEDS_REFRESH [get_runs synth_1]]} {error "Stale synthesis"}
launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1
puts "SCR1: impl_1 [get_property STATUS [get_runs impl_1]]"
if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} {error "Implementation failed"}
source -notrace ./finish.tcl
