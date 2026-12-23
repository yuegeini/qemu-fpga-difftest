lassign $argv original monitored
foreach {name dcp} [list baseline $original monitor $monitored] {
    open_checkpoint $dcp
    report_control_sets -verbose -file $name-controls.rpt
    if {$name eq "monitor"} {
        set capture [get_cells -quiet -hier -filter {IS_SEQUENTIAL == 1 && NAME =~ *i_scr1/i_monitor/*}]
        set bank [get_cells -quiet -hier -filter {IS_SEQUENTIAL == 1 && NAME =~ *i_soc/mon_regs/*}]
        foreach delay {min max} {
            report_timing -delay_type $delay -from $capture -to $bank -max_paths 5 -file snapshot-$delay.rpt
        }
    }
    close_design
}
puts "SCR1: controls complete"
