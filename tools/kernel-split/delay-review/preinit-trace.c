/* SPDX-License-Identifier: GPL-2.0-or-later
 * Ordinary QEMU TCG profiling: count fully loaded kernel text executed
 * before the first instruction of a known static guest /init interpreter.
 * It observes access metadata, not guest memory contents. No guest writes,
 * delays or mapping changes.
 */
#include <qemu-plugin.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <inttypes.h>
QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
static uint64_t va, pa, begin, end, entry, close_pc, arm_pc;
static int close_seen, armed;
static unsigned char *seen, *read_pages, *write_pages;
static uint64_t read_accesses,write_accesses;
static int finished;
static FILE *file;
static void observe(unsigned cpu, void *arg)
{
    uint64_t pc=(uintptr_t)arg;
    (void)cpu;
    if (finished) return;
    if (arm_pc && !armed) {
        if (pc!=arm_pc) return;
        armed=1;
    }
    if (pc==close_pc) close_seen=1;
    if (pc==entry && (!close_pc || close_seen)) {
        finished=1;
        unsigned pages=0, insns=0;
        for (uint64_t off=begin;off<end;off+=4096) {
            unsigned hit=0;
            for (unsigned i=0;i<1024;i++) if (seen[(off-begin)/4+i]) {
                hit=1; insns++;
                fprintf(file,"I %" PRIx64 "\n",off+4*i);
            }
            pages+=hit;
        }
        unsigned rp=0,wp=0;
        for(uint64_t p=0;p<(end-begin)/4096;p++) { rp+=read_pages[p]!=0; wp+=write_pages[p]!=0; }
        fprintf(file,"END pages=%u instructions=%u read_pages=%u write_pages=%u reads=%" PRIu64 " writes=%" PRIu64 "\n",pages,insns,rp,wp,read_accesses,write_accesses);
        fflush(file);
#ifdef BIRD_STOP_AT_ENTRY
        /* Negative-only mapping probe: never execute userspace or mount. */
        _Exit(0);
#endif
        return;
    }
    uint64_t off=pc>=va?pc-va:pc>=pa?pc-pa:UINT64_MAX;
    if (begin<=off && off<end) seen[(off-begin)/4]=1;
}
static void memory(unsigned cpu,qemu_plugin_meminfo_t info,uint64_t addr,void *arg)
{
    (void)cpu;
    if(finished || (arm_pc && !armed)) return;
    struct qemu_plugin_hwaddr *hw=qemu_plugin_get_hwaddr(info,addr);
    if(!hw || qemu_plugin_hwaddr_is_io(hw)) return;
    uint64_t phys=qemu_plugin_hwaddr_phys_addr(hw);
    if(phys<pa) return;
    uint64_t off=phys-pa, size=1ULL<<qemu_plugin_mem_size_shift(info);
    if(off>=end || (off<begin && size<=begin-off)) return;
    unsigned char *pages;
    int store=qemu_plugin_mem_is_store(info);
    if(store) { write_accesses++; pages=write_pages; }
    else { read_accesses++; pages=read_pages; }
    uint64_t pc=(uintptr_t)arg;
    uint64_t src=pc>=va?pc-va:pc>=pa?pc-pa:UINT64_MAX;
    fprintf(file,"A %c %" PRIx64 " %" PRIx64 "\n",store?'W':'R',src,off);
    uint64_t a=off<begin?begin:off, b=off+size>end?end:off+size;
    for(uint64_t p=(a-begin)/4096;p<=(b-1-begin)/4096;p++) pages[p]=1;
}
static void translate(qemu_plugin_id_t id,struct qemu_plugin_tb *tb)
{
    (void)id;
    if (finished) return;
    for(size_t i=0;i<qemu_plugin_tb_n_insns(tb);i++) {
        struct qemu_plugin_insn *insn=qemu_plugin_tb_get_insn(tb,i);
        uint64_t pc=qemu_plugin_insn_vaddr(insn);
        uint64_t off=pc>=va?pc-va:pc>=pa?pc-pa:UINT64_MAX;
        if (pc==entry || (close_pc && pc==close_pc) || (arm_pc && pc==arm_pc) || (begin<=off && off<end))
            qemu_plugin_register_vcpu_insn_exec_cb(insn,observe,QEMU_PLUGIN_CB_NO_REGS,(void*)(uintptr_t)pc);
        if(begin && off<32*1024*1024) qemu_plugin_register_vcpu_mem_cb(insn,memory,QEMU_PLUGIN_CB_NO_REGS,QEMU_PLUGIN_MEM_RW,(void*)(uintptr_t)pc);
    }
}
QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id,const qemu_info_t *info,int argc,char **argv)
{
    (void)info;
    /* exact trace inputs provided by paired guest, single-threaded TCG. */
    if((argc!=6 && argc!=7) || strncmp(argv[0],"va=",3) || strncmp(argv[1],"pa=",3) || strncmp(argv[2],"begin=",6) || strncmp(argv[3],"end=",4) || strncmp(argv[4],"entry=",6) || strncmp(argv[5],"out=",4)) return -1;
    va=strtoull(argv[0]+3,NULL,0); pa=strtoull(argv[1]+3,NULL,0);
    begin=strtoull(argv[2]+6,NULL,0); end=strtoull(argv[3]+4,NULL,0);
    entry=strtoull(argv[4]+6,NULL,0);
    if(argc==7) {
        if(!strncmp(argv[6],"close=",6)) {
            close_pc=strtoull(argv[6]+6,NULL,0);
            if(!close_pc || entry!=close_pc+4) return -1;
        } else if(!strncmp(argv[6],"arm=",4)) {
            arm_pc=strtoull(argv[6]+4,NULL,0);
            if(!arm_pc) return -1;
        } else return -1;
    }
    if(end<=begin || (begin|end)&4095 || end-begin>32*1024*1024) return -1;
    seen=calloc((end-begin)/4,1);
    read_pages=calloc((end-begin)/4096,1); write_pages=calloc((end-begin)/4096,1);
    file=fopen(argv[5]+4,"w");
    if (!seen||!read_pages||!write_pages||!file) return -1;
    qemu_plugin_register_vcpu_tb_trans_cb(id,translate);
    return 0;
}
