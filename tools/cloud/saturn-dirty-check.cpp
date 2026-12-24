/* Exercise the actual pinned CompileBlocks list invalidation, with fixture
 * insertion and the same lookup clearing (not execution of generated code). */
#include <cassert>
#include <cstdio>
#include <cstring>
#include "core.h"
#include "sh2core.h"
#include "sh2_dynarec_devmiyax/DynarecSh2.h"
CompileBlocks *CompileBlocks::instance_ = nullptr;
void CompileBlocks::BuildInstructionList() {}
void CompileBlocks::Init() {
    dCode = nullptr;
    memset(LookupTable, 0, sizeof LookupTable);
    memset(LookupTableRom, 0, sizeof LookupTableRom);
    memset(LookupTableLow, 0, sizeof LookupTableLow);
    memset(LookupTableC, 0, sizeof LookupTableC);
    blockCount = LastMakeBlock = 0;
    g_CompleBlock = nullptr;
}
static void note(CompileBlocks *c,u32 address,u32 parent) {
    u32 i=adress_mask(address); c->LookupParentTable[i].push_back(adress_mask(parent));
    c->LookupParentTable[i].unique();
#ifdef BIRD_CANDIDATE
    c->noteParent(i);
#endif
}
static void seed(CompileBlocks *c,Block &b,u32 start,u32 end,u32 id) {
    b.b_addr=start; b.e_addr=end; b.id=id; c->LookupTable[adress_mask(start)]=&b;
    for(u32 i=start;i<=end;i+=2) note(c,i,start);
}
static void invariant(CompileBlocks *c) {
#ifdef BIRD_CANDIDATE
    for(u32 i=0;i<(0x100000u>>1);++i)
        if(!c->LookupParentTable[i].empty()) assert(c->parent_bits_[i>>3]&(1u<<(i&7)));
#else
    (void)c;
#endif
}
static void no_parent(CompileBlocks *c,u32 address) {
    auto i=adress_mask(address); assert(c->LookupParentTable[i].empty());
    assert(c->LookupTable[i]==nullptr);
}
int main() {
    CompileBlocks *c=CompileBlocks::getInstance(); Block a{},b{},edge{};
    invariant(c); c->setDirty(0x06000000); c->setDirty(0x260fffff); assert(c->remove_count_==0);
    seed(c,a,0x06000000,0x06000004,11); seed(c,b,0x06000004,0x06000008,22); invariant(c);
    c->setDirty(0x26000005); for(u32 i=0;i<=8;i+=2) no_parent(c,0x06000000+i);
    assert(c->remove_count_==2&&c->self_modify_block.at(0x06000000)==11&&c->self_modify_block.at(0x06000004)==22);
    c->setDirty(0x06000000); c->setDirty(0x06000008); invariant(c); assert(c->remove_count_==2);
    // Stale entry from a failed compilation (no live LookupTable block).
    note(c,0x06000012,0x06000010); invariant(c); c->setDirty(0x06000012); no_parent(c,0x06000012);
    assert(c->remove_count_==2); seed(c,edge,0x060ffffe,0x060ffffe,33); invariant(c);
    c->setDirty(0x260fffff); no_parent(c,0x060ffffe); assert(c->remove_count_==3);
    // Real reset clears pointers but retains parent lists: the bitmap must
    // retain their presence too. Reinsert after reset, then invalidate.
    seed(c,a,0x06000020,0x06000022,44); c->Init(); invariant(c);
    assert(!c->LookupParentTable[adress_mask(0x06000022)].empty());
    c->setDirty(0x06000022); assert(c->remove_count_==3); no_parent(c,0x06000022);
    seed(c,a,0x06000020,0x06000022,55); invariant(c); c->setDirty(0x26000022); invariant(c);
    assert(c->remove_count_==4&&c->self_modify_block.at(0x06000020)==55);
    no_parent(c,0x06000020); no_parent(c,0x06000022);
    std::printf("SATURN_DIRTY_OK removals=%u changes=%zu ids=%d,%d,%d,%d\n",c->remove_count_,c->self_modify_block.size(),c->self_modify_block.at(0x06000000),c->self_modify_block.at(0x06000004),c->self_modify_block.at(0x060ffffe),c->self_modify_block.at(0x06000020));
}
