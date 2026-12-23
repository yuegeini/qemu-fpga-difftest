if {[version -short] ne "2023.1"} {error "Expected Vivado 2023.1"}
set_param board.repoPaths [list [file normalize ../../../boards]]
set board digilentinc.com:nexys4_ddr:part0:1.1
if {[get_board_parts -quiet $board] eq ""} {error "Missing $board"}
puts "SCR1: board $board"
source -notrace ./project.tcl
if {[file isdirectory ../../../ip-cache]} {config_ip_cache -use_cache_location [file normalize ../../../ip-cache]}
if {[get_property PART [current_project]] ne "xc7a100tcsg324-1"} {error "Unexpected device"}
if {[get_property BOARD_PART [current_project]] ne $board} {error "Unexpected board"}
puts "SCR1: top [get_property TOP [get_filesets sources_1]] defines [get_property VERILOG_DEFINE [get_filesets sources_1]]"
update_compile_order -fileset sources_1
if {[file exists ./validate_only]} {
    puts "SCR1: validated [get_property TOP [get_filesets sources_1]]"
    close_project
    exit
}
launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1
foreach r {synth_1 impl_1} {
    puts "SCR1: $r [get_property STATUS [get_runs $r]]"
    if {[get_property PROGRESS [get_runs $r]] ne "100%"} {error "$r failed"}
}
source -notrace ./finish.tcl
