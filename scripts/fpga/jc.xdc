# The SDK declares all eight JC signals but only assigns the four JTAG pins.
# Digilent Nexys4 DDR C.1, part0_pins.xml: JC7, JC8, JC9, JC10.
set_property -dict { PACKAGE_PIN E7 IOSTANDARD LVCMOS33 } [get_ports {JC[4]}]
set_property -dict { PACKAGE_PIN J3 IOSTANDARD LVCMOS33 } [get_ports {JC[5]}]
set_property -dict { PACKAGE_PIN J4 IOSTANDARD LVCMOS33 } [get_ports {JC[6]}]
set_property -dict { PACKAGE_PIN E6 IOSTANDARD LVCMOS33 } [get_ports {JC[7]}]
