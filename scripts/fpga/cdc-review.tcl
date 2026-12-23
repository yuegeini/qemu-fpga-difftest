# Batch input: routed DCP and an existing report_cdc -details for that DCP.
# Run in a separate output directory. No edits to the design or constraints.
lassign $argv dcp cdc
open_checkpoint $dcp
set f [open $cdc r]
set n 0
while {[gets $f line] >= 0} {
    if {![regexp {^\s*\d+\s+(CDC-\d+)\s+Critical\s+.*\s+(\S+)\s+(\S+)\s*$} $line -> rule src dst]} continue
    set from_pin [get_pins [list $src]]
    set to_pin [get_pins [list $dst]]
    if {[llength $from_pin] != 1 || [llength $to_pin] != 1} {error "Check that DCP matches CDC report"}
    incr n
    puts "SCR1: $n $rule $src -> $dst"
    report_timing -user_ignored -delay_type max -from $from_pin -to $to_pin -max_paths 1 -file critical-$n.rpt
}
close $f
if {!$n} {error "No critical endpoints parsed"}
foreach {src dst} {JTAG_TCK CPU_CLK CPU_CLK JTAG_TCK} {
    report_timing -user_ignored -delay_type max -from [get_clocks $src] -to [get_clocks $dst] -max_paths 100 -file $src-to-$dst.rpt
}
puts "SCR1: reviewed $n endpoints"
close_design
