# Open routed design, working directory is the Vivado project directory.
report_utilization -hierarchical -hierarchical_depth 8 -file ../hierarchy.rpt
foreach {name pattern} {capture *i_scr1/i_monitor/* registers *i_soc/mon_regs/*} {
    set sinks [get_cells -quiet -hier -filter "IS_SEQUENTIAL == 1 && NAME =~ $pattern"]
    puts "SCR1: $name sequential cells [llength $sinks]"
    if {[llength $sinks]} {
        foreach delay {max min} {
            report_timing -delay_type $delay -to $sinks -max_paths 5 -file ../$name-$delay.rpt
        }
    }
}
