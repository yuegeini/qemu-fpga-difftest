# Read the existing project without launching or resetting any run.
set prj [file normalize [lindex $argv 0]]
set out [pwd]
set_param board.repoPaths [list [file normalize [file join [file dirname $prj] ../../../../boards]]]
open_project -read_only $prj
foreach {run stage} {synth_1 synth impl_1 routed} {
    puts "SCR1: $run [get_property STATUS [get_runs $run]]"
    open_run $run
    report_utilization -hierarchical -hierarchical_depth 8 -file $out/hierarchy-$stage.rpt
    report_utilization -file $out/utilization-$stage.rpt
    report_timing_summary -file $out/timing-$stage.rpt
    close_design
}
close_project
puts "SCR1: reference reports complete"
