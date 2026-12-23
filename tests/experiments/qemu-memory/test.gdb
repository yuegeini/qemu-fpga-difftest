set confirm off
set remotetimeout 10
load
set $mstatus=0x1880
set $mtvec=0xf0000080
set $pc=0xf0000000
set $x8=0xf0000100
set $x9=0x00100100
set $x13=0xf0008100
set $x5=13
set $x6=3
set $x11=0x41
set $x12=0xff010000
hbreak *0xf0000080
python
def check(reg, expected):
    value = int(gdb.parse_and_eval('$' + reg)) & 0xffffffff
    print('%s=%#x' % (reg, value))
    if value != expected:
        raise gdb.GdbError('expected %#x' % expected)
for i in range(10):
    gdb.execute('stepi')
    check('pc',0xf0000000 + (4*(i+1) if i<9 else 0x80))
    if i < 4:
        gdb.execute('x/wx 0xf0000100')
check('x7',0x30d)
check('x10',13)
check('x14',0x30d)
check('mcause',6)
check('mtval',0xf0000101)
check('mepc',0xf0000024)
end
