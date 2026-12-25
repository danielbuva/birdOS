/* SPDX-License-Identifier: GPL-2.0-or-later
 * Measure accessed bytes in one bounded non-PIE ARM64 film fixture BSS
 * range. Records membership bits, never the guest's memory contents.
 */
#include <qemu-plugin.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
QEMU_PLUGIN_EXPORT int qemu_plugin_version=QEMU_PLUGIN_VERSION;
static uint64_t lo,hi,begin,end;
static size_t words;
static uint64_t *read_bits,*write_bits;
static bool active,started,finished,bad;
static const char *path;
static int64_t pending=-1;
static uint64_t pending_address,pending_len;
static bool pending_store;
static unsigned other_calls[512], other_range_args[512];
static void record(uint64_t addr,uint64_t size,bool store) {
    if(!active || !size || addr>=hi || size>UINT64_MAX-addr || addr+size<=lo)return;
    uint64_t first=addr<lo?0:addr-lo;
    uint64_t last=addr+size>hi?hi-lo:addr+size-lo;
    uint64_t *bits=store?write_bits:read_bits;
    while(first<last){
        unsigned off=first&63U;
        unsigned n=last-first<64U-off?(unsigned)(last-first):64U-off;
        uint64_t m=n==64U?~UINT64_C(0):((UINT64_C(1)<<n)-1U);
        bits[first>>6]|=m<<off;first+=n;
    }
}
static void marker(unsigned cpu,void *data){
    if(cpu){bad=true;return;}
    if(data){if(!started||!active||finished)bad=true;active=false;finished=true;}
    else{if(started||active||finished)bad=true;started=active=true;}
}
static void access_cb(unsigned cpu,qemu_plugin_meminfo_t info,uint64_t addr,void *data) {
    (void)data;
    if(!active)return;
    if(cpu){bad=true;return;}
    unsigned shift=qemu_plugin_mem_size_shift(info);
    if(shift>=16){bad=true;return;}
    record(addr,UINT64_C(1)<<shift,qemu_plugin_mem_is_store(info));
}
static void translate(qemu_plugin_id_t id,struct qemu_plugin_tb *tb) {
    (void)id;
    for(size_t i=0;i<qemu_plugin_tb_n_insns(tb);i++){
        struct qemu_plugin_insn *insn=qemu_plugin_tb_get_insn(tb,i);
        uint64_t pc=qemu_plugin_insn_vaddr(insn);
        if(pc==begin||pc==end)qemu_plugin_register_vcpu_insn_exec_cb(insn,marker,QEMU_PLUGIN_CB_NO_REGS,pc==end?(void*)1:NULL);
        qemu_plugin_register_vcpu_mem_cb(insn,access_cb,QEMU_PLUGIN_CB_NO_REGS,QEMU_PLUGIN_MEM_RW,NULL);
    }
}
/* Linux AArch64 byte-counted I/O: successful returned length only. Other
 * syscalls are reported, not inferred to have touched a buffer. */
static void syscall_enter(qemu_plugin_id_t id,unsigned cpu,int64_t nr,uint64_t a1,uint64_t a2,uint64_t a3,uint64_t a4,uint64_t a5,uint64_t a6,uint64_t a7,uint64_t a8){
    (void)id;(void)a5;(void)a6;(void)a7;(void)a8;
    if(!active)return;
    if(cpu){bad=true;return;}
    pending=-1;
    if(nr==63||nr==64||nr==67||nr==68||nr==61){pending=nr;pending_address=a2;pending_len=a3;pending_store=nr!=64&&nr!=68;}
    else if(nr==78){pending=nr;pending_address=a3;pending_len=a4;pending_store=true;}
    else if(nr==278){pending=nr;pending_address=a1;pending_len=a2;pending_store=true;}
    else if(nr>=0&&nr<512){
        other_calls[nr]++;
        const uint64_t args[]={a1,a2,a3,a4,a5,a6};
        for(unsigned i=0;i<sizeof(args)/sizeof(args[0]);i++)
            if(args[i]>=lo&&args[i]<hi){other_range_args[nr]++;break;}
    }
    else bad=true;
}
static void syscall_exit(qemu_plugin_id_t id,unsigned cpu,int64_t nr,int64_t ret){
    (void)id;
    if(!active)return;
    if(cpu){bad=true;return;}
    if(pending==nr&&ret>0){
        if((uint64_t)ret>pending_len)bad=true;
        else record(pending_address,(uint64_t)ret,pending_store);
    }
    pending=-1;
}
static void finish(qemu_plugin_id_t id,void *data){
    (void)id;(void)data;
    if(bad||!started||!finished||active){fputs("bird-bss: invalid\n",stderr);return;}
    FILE *f=fopen(path,"wb");
    if(!f){fputs("bird-bss: output error\n",stderr);return;}
    bool ok=fwrite(read_bits,sizeof(*read_bits),words,f)==words&&fwrite(write_bits,sizeof(*write_bits),words,f)==words;
    if(fclose(f)||!ok){fputs("bird-bss: output error\n",stderr);return;}
    fputs("bird-bss: complete\n",stderr);
    for(unsigned i=0;i<512;i++)if(other_calls[i])fprintf(stderr,"bird-bss-other: %u %u %u\n",i,other_calls[i],other_range_args[i]);
    free(read_bits);free(write_bits);
}
static bool arg(const char *s,const char *prefix,uint64_t *v){
    size_t len=strlen(prefix);char *tail;
    if(strncmp(s,prefix,len)||!s[len])return false;
    *v=strtoull(s+len,&tail,0);
    return !*tail&&*v;
}
QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id,const qemu_info_t *info,int argc,char **argv){
    if(info->system_emulation||argc!=5||!arg(argv[0],"lo=",&lo)||!arg(argv[1],"hi=",&hi)||
       !arg(argv[2],"begin=",&begin)||!arg(argv[3],"end=",&end)||strncmp(argv[4],"out=",4)||
       !argv[4][4]||hi<=lo||hi-lo>128*1024*1024||begin==end)return -1;
    path=strdup(argv[4]+4);
    words=(hi-lo+63)/64;
    read_bits=calloc(words,sizeof(*read_bits));write_bits=calloc(words,sizeof(*write_bits));
    if(!path||!read_bits||!write_bits)return -1;
    qemu_plugin_register_vcpu_tb_trans_cb(id,translate);
    qemu_plugin_register_vcpu_syscall_cb(id,syscall_enter);
    qemu_plugin_register_vcpu_syscall_ret_cb(id,syscall_exit);
    qemu_plugin_register_atexit_cb(id,finish,NULL);
    return 0;
}
