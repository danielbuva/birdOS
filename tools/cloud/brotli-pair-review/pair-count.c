/* Disposable QEMU guest-only instruction accounting; no guest mutations. */
#include <qemu-plugin.h>
#include <stdint.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
static uint64_t start_pc, entry_pc, count[64];
static unsigned active, finished;
static void step(unsigned int cpu, void *opaque)
{
    uint64_t pc=(uintptr_t)opaque;
    if(finished || cpu>=64)return;
    if(!active && cpu==0 && pc==start_pc)active=1;
    if(!active)return;
    if(pc==entry_pc){
        uint64_t total=0;for(unsigned i=0;i<64;i++)total+=count[i];
        fprintf(stderr,"BIRD_PAIR_COUNT start=%" PRIx64 " entry=%" PRIx64 " entry_cpu=%u core0=%" PRIu64 " core1=%" PRIu64 " core2=%" PRIu64 " core3=%" PRIu64 " all_cores=%" PRIu64 "\n",start_pc,entry_pc,cpu,count[0],count[1],count[2],count[3],total);
        fflush(stderr);finished=1;return;
    }
    ++count[cpu];
}
static void tb(qemu_plugin_id_t id,struct qemu_plugin_tb *t)
{
    (void)id;
    for(size_t i=0;i<qemu_plugin_tb_n_insns(t);++i){
        struct qemu_plugin_insn *insn=qemu_plugin_tb_get_insn(t,i);
        qemu_plugin_register_vcpu_insn_exec_cb(insn,step,QEMU_PLUGIN_CB_NO_REGS,(void*)(uintptr_t)qemu_plugin_insn_vaddr(insn));
    }
}
QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id, const qemu_info_t *info,int argc,char **argv)
{
    if(!info->system_emulation)return -1;
    for(int i=0;i<argc;++i){if(!strncmp(argv[i],"start=",6))start_pc=strtoull(argv[i]+6,NULL,16);else if(!strncmp(argv[i],"entry=",6))entry_pc=strtoull(argv[i]+6,NULL,16);else return -1;}
    if(!start_pc||!entry_pc)return -1;
    qemu_plugin_register_vcpu_tb_trans_cb(id,tb);return 0;
}
