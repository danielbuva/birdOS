/* Isolated actual Mesa BO-cache code, mocked kmod + real anonymous mappings.
 * It models return values; it does NOT emulate GEM cache coherency or a GPU. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <pthread.h>
#include <errno.h>
#include <sys/mman.h>
#include "util/list.h"
#define ARRAY_SIZE(a) (sizeof(a)/sizeof(*(a)))
#define MAX2(a,b) ((a)>(b)?(a):(b))
#define CLAMP(x,a,b) ((x)<(a)?(a):((x)>(b)?(b):(x)))
#define ASSERTED __attribute__((unused))
#define MIN_BO_CACHE_BUCKET 12
#define MAX_BO_CACHE_BUCKET 22
#define PAN_BO_SHARED (1<<4)
#define PAN_BO_DELAY_MMAP (1<<3)
#define PAN_BO_INVISIBLE (1<<2)
#define PAN_BO_ACCESS_WRITE (1<<2)
#define PAN_DBG_TRACE 0x2
#define PAN_DBG_SYNC 0x10
#define PAN_DBG_NO_CACHE 0x2000
#define PAN_KMOD_VM_OP_TYPE_UNMAP 0
#define PAN_KMOD_VM_OP_MODE_DEFER_TO_NEXT_IDLE_POINT 0
#define p_atomic_read(p) __atomic_load_n((p), __ATOMIC_SEQ_CST)
#define p_atomic_inc_return(p) __atomic_add_fetch((p),1,__ATOMIC_SEQ_CST)
#define p_atomic_dec_return(p) __atomic_sub_fetch((p),1,__ATOMIC_SEQ_CST)
static unsigned util_logbase2(unsigned x){assert(x);return 31-__builtin_clz(x);}
struct pan_kmod_bo {size_t size; bool busy,evictable,purged,freed;};
struct pan_kmod_vm {int unused;};
struct pan_kmod_vm_op {int type;struct{uint64_t start,size;}va;};
struct panfrost_device {
    struct {struct pan_kmod_vm* vm;} kmod;
    struct {pthread_mutex_t lock;struct list_head buckets[11],lru;} bo_cache;
    pthread_mutex_t bo_map_lock;
    unsigned debug; void* decode_ctx;
};
struct panfrost_bo {
    struct list_head bucket_link,lru_link;time_t last_used;int32_t refcnt;
    struct pan_kmod_bo* kmod_bo;struct panfrost_device* dev;
    struct {void *cpu;uint64_t gpu;} ptr;uint32_t flags,gpu_access;const char* label;
};
static size_t panfrost_bo_size(struct panfrost_bo* b){return b->kmod_bo->size;}
static unsigned maps,unmaps,frees,waits,makes,reclaims,binds,debug_free;
static time_t now=1;
static int test_clock(clockid_t clk,struct timespec* t){assert(clk==CLOCK_MONOTONIC);t->tv_sec=now;t->tv_nsec=0;return 0;}
#define clock_gettime test_clock
static bool pan_kmod_bo_wait(struct pan_kmod_bo*b,int64_t timeout,bool writers){(void)timeout;(void)writers;waits++;return !b->busy;}
static void pan_kmod_bo_make_evictable(struct pan_kmod_bo*b){assert(!b->freed);b->evictable=true;makes++;}
static bool pan_kmod_bo_make_unevictable(struct pan_kmod_bo*b){assert(b->evictable&&!b->freed);reclaims++;if(b->purged)return false;b->evictable=false;return true;}
static void* pan_kmod_bo_mmap(struct pan_kmod_bo*b,size_t off,size_t size,int prot,int flags,void* addr){
    (void)flags; assert(!b->freed&&!b->purged&&!b->evictable&&off==0&&size==b->size);maps++;
    return mmap(addr,size,prot,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
}
static int os_munmap(void*p,size_t size){unmaps++;return munmap(p,size);}
static int pan_kmod_vm_bind(struct pan_kmod_vm*vm,int mode,struct pan_kmod_vm_op*op,int n){
    (void)vm;(void)mode;assert(n==1&&op->va.size);binds++;return 0;
}
static void pan_kmod_bo_put(struct pan_kmod_bo*b){assert(!b->freed);b->freed=true;frees++;}
static void pandecode_inject_free(void*ctx,uint64_t gpu,size_t size){(void)ctx;(void)gpu;(void)size;debug_free++;}
#include "bo-functions.inc"
static struct panfrost_device dev;
static struct panfrost_bo init(struct pan_kmod_bo*k,unsigned flags){
    *k=(struct pan_kmod_bo){.size=4096};
    return (struct panfrost_bo){.dev=&dev,.kmod_bo=k,.refcnt=1,.flags=flags,.ptr.gpu=4096,.label="fresh"};
}
static void flush(struct panfrost_bo*b,struct pan_kmod_bo*k){panfrost_bo_cache_evict_all(&dev);assert(k->freed&&!b->dev&&!b->ptr.cpu);}
int main(void){
    pthread_mutex_init(&dev.bo_cache.lock,NULL);pthread_mutex_init(&dev.bo_map_lock,NULL);
    for(unsigned i=0;i<ARRAY_SIZE(dev.bo_cache.buckets);i++)list_inithead(&dev.bo_cache.buckets[i]);
    list_inithead(&dev.bo_cache.lru);
    struct pan_kmod_bo k;struct panfrost_bo b=init(&k,0);
    panfrost_bo_mmap(&b); memset(b.ptr.cpu,0x5a,4096);
    panfrost_bo_reference(&b);panfrost_bo_unreference(&b);assert(b.refcnt==1&&maps==1&&unmaps==0);
    panfrost_bo_unreference(&b);assert(k.evictable&&!k.freed);
#ifdef BIRD_CANDIDATE
    assert(b.ptr.cpu&&unmaps==0);
#else
    assert(!b.ptr.cpu&&unmaps==1);
#endif
    assert(!panfrost_bo_cache_fetch(&dev,4096,PAN_BO_DELAY_MMAP,"wrong flags",true));
    assert(!panfrost_bo_cache_fetch(&dev,8192,0,"too large",true));
    b.gpu_access=PAN_BO_ACCESS_WRITE;k.busy=true;
    assert(!panfrost_bo_cache_fetch(&dev,4096,0,"busy",true)&&waits==1);
    k.busy=false;assert(panfrost_bo_cache_fetch(&dev,4096,0,"reuse",false)==&b&&waits==2);
    b.refcnt=1;panfrost_bo_mmap(&b);
    memset(b.ptr.cpu,0x33,4096);assert(((unsigned char*)b.ptr.cpu)[4095]==0x33);
    panfrost_bo_unreference(&b);assert(k.evictable);
    // Model a kernel-declared purged BO. Do not access old mapping.
    k.purged=true;assert(!panfrost_bo_cache_fetch(&dev,4096,0,"purged",true));assert(k.freed&&!b.ptr.cpu);
#ifdef BIRD_CANDIDATE
    assert(maps==1&&unmaps==1);
#else
    assert(maps==2&&unmaps==2);
#endif
    // Final free on imported/exported or no-cache conditions.
    struct pan_kmod_bo ks,kn;struct panfrost_bo shared=init(&ks,PAN_BO_SHARED),nc=init(&kn,0);
    panfrost_bo_mmap(&shared);panfrost_bo_unreference(&shared);assert(ks.freed&&!shared.ptr.cpu&&!ks.evictable);
    dev.debug=PAN_DBG_NO_CACHE|PAN_DBG_TRACE;panfrost_bo_mmap(&nc);panfrost_bo_unreference(&nc);
    assert(kn.freed&&!nc.ptr.cpu&&!kn.evictable&&debug_free==1);dev.debug=0;
    // Delayed/invisible unmapped buffers and full cache cleanup.
    struct pan_kmod_bo kd,ki;struct panfrost_bo delayed=init(&kd,PAN_BO_DELAY_MMAP),inv=init(&ki,PAN_BO_INVISIBLE);
    panfrost_bo_unreference(&delayed);panfrost_bo_unreference(&inv);
    assert(!delayed.ptr.cpu&&!inv.ptr.cpu);flush(&delayed,&kd);assert(ki.freed&&!inv.ptr.cpu);
    // Stale eviction on next cache insertion. Exact max age comes from code.
    struct pan_kmod_bo ka,kz;struct panfrost_bo old=init(&ka,0),fresh=init(&kz,0);
    panfrost_bo_mmap(&old);panfrost_bo_unreference(&old);
    now+=3;panfrost_bo_mmap(&fresh);panfrost_bo_unreference(&fresh);
    assert(ka.freed&&!old.ptr.cpu&&!kz.freed);flush(&fresh,&kz);
    assert(maps==unmaps&&frees==7&&binds==frees&&makes==6&&reclaims==2);
    printf("BO_CACHE_OK maps=%u unmaps=%u frees=%u waits=%u evictable=%u reclaim=%u\n",maps,unmaps,frees,waits,makes,reclaims);
    unsigned initial_maps=maps, initial_unmaps=unmaps;
    struct pan_kmod_bo kr;struct panfrost_bo repeated=init(&kr,0);
    for(unsigned i=0;i<100;i++){
        if(i){
            assert(panfrost_bo_cache_fetch(&dev,4096,0,"repeat",true)==&repeated);
            repeated.refcnt=1;
        }
        panfrost_bo_mmap(&repeated);memset(repeated.ptr.cpu,i,4096);
        assert(((unsigned char*)repeated.ptr.cpu)[4095]==i);
        panfrost_bo_unreference(&repeated);
    }
    flush(&repeated,&kr);
#ifdef BIRD_CANDIDATE
    assert(maps-initial_maps==1&&unmaps-initial_unmaps==1);
#else
    assert(maps-initial_maps==100&&unmaps-initial_unmaps==100);
#endif
    printf("REPEAT_100 maps=%u unmaps=%u\n",maps-initial_maps,unmaps-initial_unmaps);

}
