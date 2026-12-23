set confirm off
set remotetimeout 10
load
set $pc = 0xf0000000
python
def check(name, expected):
    value = int(gdb.parse_and_eval('$' + name)) & 0xffffffff
    if value != expected:
        raise gdb.GdbError('%s got %#x expected %#x' % (name, value, expected))
    print('%s=%#x' % (name, value))
check("pc", 0xf0000000)
for offset, reg, result in [(2,'x5',3), (4,'x6',4), (8,'x7',12), (10,'x7',13)]:
    gdb.execute('stepi')
    check('pc',0xf0000000 + offset)
    check(reg,result)
for off, word in [(14,None), (18,13), (22,0x30d), (26,0x30d)]:
    gdb.execute("stepi")
    check("pc", 0xf0000000 + off)
    if word is not None:
        data = bytes(gdb.selected_inferior().read_memory(0xf0000100,4))
        if int.from_bytes(data, "little") != word:
            raise gdb.GdbError("Memory mismatch: " + data.hex())
        print("TCM[0xf0000100]=%#x" % word)
check("x9",0x30d)
print("PASS: eight RV32IMC steps")
end
