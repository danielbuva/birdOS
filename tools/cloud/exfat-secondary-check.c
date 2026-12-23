/* Actual pinned exFAT entry relocation functions with valid authored entries.
 * No mounted image, external data or invalid packet/metadata cases. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define __packed __attribute__((packed))
#include "exfat_raw.h"
typedef uint16_t u16;typedef uint8_t u8;
#define cpu_to_le16(x) (x)
#define le16_to_cpu(x) (x)
#define unlikely(x) (x)
#define WARN_ON(x) ((x)?(assert(!(x)),true):false)
#include "entry-types.inc"
struct exfat_entry_set_cache{int num_entries;bool modified;struct exfat_dentry entries[12];};
struct inode{int unused;};
static unsigned benign_disposals;
static struct exfat_dentry *exfat_get_dentry_cached(struct exfat_entry_set_cache *es,int i){assert(i>=0&&i<12);return &es->entries[i];}
static void exfat_free_benign_secondary_clusters(struct inode *inode,struct exfat_dentry *ep){(void)inode;assert(ep->type==EXFAT_VENDOR_EXT||ep->type==EXFAT_VENDOR_ALLOC);benign_disposals++;}
static void exfat_update_dir_chksum(struct exfat_entry_set_cache *es);
#include "entry-functions.inc"
static void init(struct exfat_entry_set_cache*e,int filename_entries,bool extra){
    memset(e,0,sizeof(*e));e->num_entries=2+filename_entries+(extra?2:0);
    e->entries[0].type=EXFAT_FILE;e->entries[0].dentry.file.num_ext=e->num_entries-1;
    e->entries[1].type=EXFAT_STREAM;
    for(int i=2;i<2+filename_entries;i++)e->entries[i].type=EXFAT_NAME;
    if(extra){
        struct exfat_dentry *v=&e->entries[2+filename_entries],*a=v+1;
        v->type=EXFAT_VENDOR_EXT;a->type=EXFAT_VENDOR_ALLOC;
        for(unsigned i=0;i<16;i++){v->dentry.vendor_ext.vendor_guid[i]=i+1;a->dentry.vendor_alloc.vendor_guid[i]=i+1;}
        for(unsigned i=0;i<14;i++)v->dentry.vendor_ext.vendor_defined[i]=0x40+i;
        a->dentry.vendor_alloc.flags=ALLOC_POSSIBLE;a->dentry.vendor_alloc.start_clu=12;a->dentry.vendor_alloc.size=4096;
    }
}
static void verify_checksum(const struct exfat_entry_set_cache*e){
    unsigned short c=0;
    for(int j=0;j<e->num_entries;j++){
        const unsigned char *bytes=(const unsigned char*)&e->entries[j];
        for(int i=0;i<DENTRY_SIZE;i++){if(j==0&&(i==2||i==3))continue;c=(unsigned short)(((c>>1)|(c<<15))+bytes[i]);}
    }
    assert(e->entries[0].dentry.file.checksum==c&&e->entries[0].dentry.file.num_ext==e->num_entries-1&&e->modified);
}
static struct exfat_uni_name name(unsigned len){
    struct exfat_uni_name n={0};n.name_len=len;n.name_hash=0x1234;
    for(unsigned i=0;i<len;i++)n.name[i]='a'+i%26;
    return n;
}
int main(void){
    assert(sizeof(struct exfat_dentry)==DENTRY_SIZE);
    struct exfat_entry_set_cache e,src,dst;struct inode ino;
    struct exfat_uni_name short_name=name(7),long_name=name(24);
    // Normal same-directory reduction with retained vendor bytes.
    init(&e,2,true);struct exfat_dentry v=e.entries[4],a=e.entries[5];
    exfat_init_ext_entry(&e,3,&short_name,&e,2);
    assert(e.num_entries==5&&!memcmp(&v,&e.entries[3],DENTRY_SIZE)&&!memcmp(&a,&e.entries[4],DENTRY_SIZE));
    assert(IS_EXFAT_DELETED(e.entries[5].type));verify_checksum(&e);
    // Existing shorter-name correction also holds without optional metadata.
    init(&e,2,false);exfat_init_ext_entry(&e,3,&short_name,&e,0);
    assert(e.num_entries==3&&IS_EXFAT_DELETED(e.entries[3].type));verify_checksum(&e);
    // Separate destination, larger ordinary filename, metadata carried exactly.
    init(&src,1,true);init(&dst,2,true);struct exfat_entry_set_cache prior=src;
    exfat_init_ext_entry(&dst,4,&long_name,&src,2);
    assert(dst.num_entries==6&&!memcmp(&src,&prior,sizeof src));
    assert(!memcmp(&src.entries[3],&dst.entries[4],2*DENTRY_SIZE));verify_checksum(&dst);
    exfat_remove_entries(&ino,&src,ES_IDX_FILE,false);assert(!benign_disposals);
    for(int i=0;i<src.num_entries;i++)assert(IS_EXFAT_DELETED(src.entries[i].type));
    exfat_remove_entries(&ino,&dst,ES_IDX_FILE,true);assert(benign_disposals==2);
    puts("EXFAT_SECONDARY_OK normal_in_place=2 separate_move=1 relocation_disposals=0 deletion_callbacks=2");
}
