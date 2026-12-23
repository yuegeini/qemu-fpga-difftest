// One SCR1 hart, stopped by GDB after each instruction. Never use GDB's stdout.
#include <qemu-plugin.h>
#include <stdio.h>
#include <stdlib.h>

QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
static FILE *events;
static uint64_t step;

static void instruction(unsigned cpu, void *pc)
{
    // An execution marker also covers instructions without memory callbacks.
    fprintf(events, "I %" PRIu64 " %u 0x%08" PRIxPTR "\n",
            ++step, cpu, (uintptr_t)pc);
}

static void memory(unsigned cpu, qemu_plugin_meminfo_t info, uint64_t addr, void *pc)
{
    qemu_plugin_mem_value value = qemu_plugin_mem_get_value(info);
    uint64_t data;
    switch (value.type) {
    case QEMU_PLUGIN_MEM_VALUE_U8:  data = value.data.u8; break;
    case QEMU_PLUGIN_MEM_VALUE_U16: data = value.data.u16; break;
    case QEMU_PLUGIN_MEM_VALUE_U32: data = value.data.u32; break;
    default:
        fputs("unsupported memory width\n", events);
        return;
    }
    fprintf(events, "%c %" PRIu64 " %u 0x%08" PRIxPTR " 0x%08" PRIx64 " %u 0x%08" PRIx64 "\n",
            qemu_plugin_mem_is_store(info) ? 'W' : 'R', step, cpu, (uintptr_t)pc,
            addr, 1u << qemu_plugin_mem_size_shift(info), data);
}

static void translate(qemu_plugin_id_t id, struct qemu_plugin_tb *tb)
{
    for (size_t i = 0; i < qemu_plugin_tb_n_insns(tb); i++) {
        struct qemu_plugin_insn *insn = qemu_plugin_tb_get_insn(tb, i);
        void *pc = (void *)(uintptr_t)qemu_plugin_insn_vaddr(insn);
        qemu_plugin_register_vcpu_insn_exec_cb(insn, instruction, QEMU_PLUGIN_CB_NO_REGS, pc);
        qemu_plugin_register_vcpu_mem_cb(insn, memory, QEMU_PLUGIN_CB_NO_REGS,
                                         QEMU_PLUGIN_MEM_RW, pc);
    }
}

QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,
                                          int argc, char **argv)
{
    const char *path = getenv("SCR1_EVENT_LOG");
    if (!path || !(events = fopen(path, "w")) || setvbuf(events, NULL, _IOLBF, 0)) {
        perror("SCR1_EVENT_LOG");
        return -1;
    }
    qemu_plugin_register_vcpu_tb_trans_cb(id, translate);
    return 0;
}
