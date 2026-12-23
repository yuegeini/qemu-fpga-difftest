set confirm off
set remotetimeout 10
python
def val(name):
    return int(gdb.parse_and_eval('$' + name)) & 0xffffffff
def snapshot(label, names):
    print("OBS", label, *("%s=%08x" % (name, val(name)) for name in names.split()))
def put(name, value):
    gdb.execute('set $%s=0x%x' % (name,value))
snapshot('initial','pc misa mstatus mtvec marchid mimpid mhartid')
gdb.execute("load")
base=0xf0000000
gdb.selected_inferior().write_memory(base+0x100, bytes.fromhex("11 22 33 44 55 66 77 88"))
for i,label in enumerate(['mtvec_write','mcounten','ipic_cisv','lw_misaligned','sw_misaligned','invalid','ecall','sll','xnor']):
    for name,value in [('mtvec',base+0x80),('mstatus',0x1880),('mepc',0),('mcause',0),('mtval',0),('x5',base+0xbc),('x6',3),('x7',0),('x8',base+0x100),('pc',base+4*i)]:
        put(name,value)
    gdb.execute('stepi')
    snapshot(label,'pc x6 x7 mtvec mcause mepc mtval mstatus')
end
