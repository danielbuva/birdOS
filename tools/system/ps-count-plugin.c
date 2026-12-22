/* qemu-user plugin for ps-count.py: instructions per translated block and thread
 * between two marks. System call 7777 with 1 clears the counts, with 2 writes
 * them to $ICOUNT_OUT. Builds against qemu 9.2 include/qemu and glib. */
#include <glib.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <qemu-plugin.h>
QEMU_PLUGIN_EXPORT int qemu_plugin_version = QEMU_PLUGIN_VERSION;
typedef struct { uint64_t pc, n, vec, mem; struct qemu_plugin_scoreboard *s; } tb_t;
static GHashTable *tbs; static GMutex lock;
static guint h(gconstpointer p){const tb_t*t=p;return (guint)(t->pc*31+t->n);}
static gboolean eq(gconstpointer a,gconstpointer b){const tb_t*x=a,*y=b;return x->pc==y->pc&&x->n==y->n;}
static void trans(qemu_plugin_id_t id, struct qemu_plugin_tb *tb){
  tb_t k={qemu_plugin_tb_vaddr(tb),qemu_plugin_tb_n_insns(tb)},*t;
  g_mutex_lock(&lock);
  t=g_hash_table_lookup(tbs,&k);
  if(!t){t=g_new0(tb_t,1);*t=k;t->s=qemu_plugin_scoreboard_new(8);g_hash_table_add(tbs,t);
    for(size_t i=0;i<k.n;i++){uint32_t w=0;qemu_plugin_insn_data(qemu_plugin_tb_get_insn(tb,i),&w,4);
      unsigned op=(w>>25)&15; if((op&7)==7)t->vec++; if((op&5)==4)t->mem++;}}
  g_mutex_unlock(&lock);
  qemu_plugin_register_vcpu_tb_exec_inline_per_vcpu(tb,QEMU_PLUGIN_INLINE_ADD_U64,qemu_plugin_scoreboard_u64(t->s),1);
}
static void sys(qemu_plugin_id_t id,unsigned c,int64_t num,uint64_t a1,uint64_t a2,uint64_t a3,uint64_t a4,uint64_t a5,uint64_t a6,uint64_t a7,uint64_t a8){
  if(num!=7777)return;
  GHashTableIter it; gpointer p; g_mutex_lock(&lock); g_hash_table_iter_init(&it,tbs);
  FILE*f=NULL; if(a1==2)f=fopen(getenv("ICOUNT_OUT")?:"/tmp/icount.txt","w");
  while(g_hash_table_iter_next(&it,&p,NULL)){tb_t*t=p; qemu_plugin_u64 u=qemu_plugin_scoreboard_u64(t->s);
    if(a1==1){for(int i=0;i<qemu_plugin_num_vcpus();i++)qemu_plugin_u64_set(u,i,0);}
    else {for(int i=0;i<qemu_plugin_num_vcpus();i++){uint64_t s=qemu_plugin_u64_get(u,i); if(s)fprintf(f,"%d %lx %lu %lu %lu %lu\n",i,t->pc,t->n,t->vec,t->mem,s);}}}
  if(f)fclose(f); g_mutex_unlock(&lock);
}
QEMU_PLUGIN_EXPORT int qemu_plugin_install(qemu_plugin_id_t id,const qemu_info_t*info,int argc,char**argv){
  tbs=g_hash_table_new(h,eq); qemu_plugin_register_vcpu_tb_trans_cb(id,trans); qemu_plugin_register_vcpu_syscall_cb(id,sys); return 0;}
