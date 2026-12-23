# The QEMU 9.2 gdbstub may close its stdio pipe before GDB finishes 'kill'.
# Only accept that race after the final observation, never during a probe.
set confirm off
python
try:
    gdb.execute("kill")
except gdb.error as exc:
    if "Broken pipe" not in str(exc):
        raise
    print("GDB: QEMU closed stdio on kill")
end
