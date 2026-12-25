/* SPDX-License-Identifier: GPL-2.0-or-later
 * ARM64 user-mode film stack low-water samples. Only depth, no addresses.
 * Sample at TB entries and immediately after an instruction whose encoding
 * has a register-31 destination/base field. This is an observed lower bound, not a static whole-program
 * maximum or measurement of an installed executable.
 */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <qemu-plugin.h>
QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
enum { SAMPLE, BEGIN, END, PAUSE, RESUME };
static const unsigned kinds[] = {SAMPLE, BEGIN, END, PAUSE, RESUME};
static uint64_t begin,end,pause_at,resume_at,base,minimum,samples;
static bool active,begun,ended,invalid,paused;
static struct qemu_plugin_register *sp;
static GByteArray *bytes;
static void init(qemu_plugin_id_t id,unsigned cpu){
    (void)id;
    if(cpu!=0){invalid=true;return;}
    GArray *regs=qemu_plugin_get_registers();
    for(unsigned i=0;i<regs->len;i++){
        qemu_plugin_reg_descriptor d=g_array_index(regs,qemu_plugin_reg_descriptor,i);
        if(!strcmp(d.name,"sp")){sp=d.handle;break;}
    }
    g_array_free(regs,TRUE);bytes=g_byte_array_new();
    if(!sp)invalid=true;
}
static void dispatch(unsigned cpu,void *data){
    unsigned kind=*(const unsigned *)data;
    if(cpu || invalid){invalid=true;return;}
    if((kind==SAMPLE||kind==PAUSE||kind==RESUME) && !active)return;
    if(kind==SAMPLE && paused)return;
    if(kind==PAUSE && paused){invalid=true;return;}
    if(kind==RESUME && !paused){invalid=true;return;}
    if(bytes)g_byte_array_set_size(bytes,0);
    if(!sp || qemu_plugin_read_register(sp,bytes)!=8 || bytes->len!=8){invalid=true;return;}
    uint64_t value=0;
    for(unsigned i=0;i<8;i++)value|=(uint64_t)bytes->data[i]<<(i*8);
    if(kind==BEGIN){
        if(begun||active||ended){invalid=true;return;}
        begun=active=true;base=minimum=value;
    }else{
        if(!active){invalid=true;return;}
        if(value<minimum)minimum=value;
        if(kind==PAUSE)paused=true;
        if(kind==RESUME)paused=false;
        if(kind==END){if(paused)invalid=true;active=false;ended=true;}
    }
    if(++samples>200000000ULL)invalid=true;
}
static void translate(qemu_plugin_id_t id,struct qemu_plugin_tb *tb){
    (void)id;
    bool sample=true;
    for(size_t i=0;i<qemu_plugin_tb_n_insns(tb);i++){
        struct qemu_plugin_insn *insn=qemu_plugin_tb_get_insn(tb,i);
        uint64_t pc=qemu_plugin_insn_vaddr(insn);
        unsigned kind=pc==begin?BEGIN:pc==end?END:pause_at&&pc==pause_at?PAUSE:resume_at&&pc==resume_at?RESUME:SAMPLE;
        if(sample||kind!=SAMPLE)
            qemu_plugin_register_vcpu_insn_exec_cb(insn,dispatch,QEMU_PLUGIN_CB_R_REGS,(void*)&kinds[kind]);
        uint8_t raw[4];
        if(qemu_plugin_insn_data(insn,raw,sizeof(raw))!=4){invalid=true;return;}
        uint32_t op=(uint32_t)raw[0]|(uint32_t)raw[1]<<8|(uint32_t)raw[2]<<16|(uint32_t)raw[3]<<24;
        /* A64 SP writeback uses Rd or Rn encoded as register 31. This
         * conservative superset also samples innocent XZR operands. */
        sample=(op&31U)==31U||((op>>5)&31U)==31U;
    }
}
static void finish(qemu_plugin_id_t id,void *data){
    (void)id;(void)data;
    if(invalid||!begun||!ended||active||minimum>base||!samples)fputs("bird-stack: invalid\n",stderr);
    else fprintf(stderr,"bird-stack: %" PRIu64 " %" PRIu64 "\n",base-minimum,samples);
    if(bytes)g_byte_array_unref(bytes);
}
static bool address(const char *s,uint64_t *out){
    char *tail; if(strncmp(s,"0x",2)||!s[2])return false;
    errno=0;*out=strtoull(s,&tail,16);return !errno&&!*tail&&*out;
}
QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id,const qemu_info_t *info,int argc,char **argv){
    if(info->system_emulation || strcmp(info->target_name,"aarch64") || (argc!=2&&argc!=4) ||
       strncmp(argv[0],"begin=",6)||strncmp(argv[1],"end=",4)||!address(argv[0]+6,&begin)||
       !address(argv[1]+4,&end)||begin==end)return -1;
    if(argc==4 && (strncmp(argv[2],"pause=",6)||strncmp(argv[3],"resume=",7)||
        !address(argv[2]+6,&pause_at)||!address(argv[3]+7,&resume_at)||
        pause_at==resume_at||pause_at==begin||pause_at==end||resume_at==begin||resume_at==end))return -1;
    qemu_plugin_register_vcpu_init_cb(id,init);
    qemu_plugin_register_vcpu_tb_trans_cb(id,translate);
    qemu_plugin_register_atexit_cb(id,finish,NULL);
    return 0;
}
