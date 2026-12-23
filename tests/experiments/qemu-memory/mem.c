#include <qemu-plugin.h>
#include <inttypes.h>
#include <stdio.h>
QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
static void mem(unsigned cpu, qemu_plugin_meminfo_t info, uint64_t va, void *pc) {
    struct qemu_plugin_hwaddr *h = qemu_plugin_get_hwaddr(info, va);
    qemu_plugin_mem_value val = qemu_plugin_mem_get_value(info);
    uint64_t data;
    switch(val.type) {
    case QEMU_PLUGIN_MEM_VALUE_U8: data = val.data.u8; break;
    case QEMU_PLUGIN_MEM_VALUE_U16: data = val.data.u16; break;
    case QEMU_PLUGIN_MEM_VALUE_U32: data = val.data.u32; break;
    case QEMU_PLUGIN_MEM_VALUE_U64: data = val.data.u64; break;
    default: qemu_plugin_outs("unsupported size\n"); return;
    }
    char b[256];
    snprintf(b,sizeof b,"pc=0x%08" PRIxPTR " %s addr=0x%08" PRIx64 " size=%u data=0x%08" PRIx64 " target=%s\n",
             (uintptr_t)pc, qemu_plugin_mem_is_store(info)?"W":"R",
             h?qemu_plugin_hwaddr_phys_addr(h):va, 1u<<qemu_plugin_mem_size_shift(info),
             data, h?qemu_plugin_hwaddr_device_name(h):"?");
    qemu_plugin_outs(b);
}
static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb) {
    for(size_t i=0;i<qemu_plugin_tb_n_insns(tb);++i) {
        struct qemu_plugin_insn *insn=qemu_plugin_tb_get_insn(tb,i);
        qemu_plugin_register_vcpu_mem_cb(insn,mem,QEMU_PLUGIN_CB_NO_REGS,QEMU_PLUGIN_MEM_RW,
                                         (void*)(uintptr_t)qemu_plugin_insn_vaddr(insn));
    }
}
QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info, int argc, char **argv) {
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    return 0;
}
