/* Ordinary emulated ARM7 instruction flag oracle, actual pinned AArch64
 * emitter functions and vendored VIXL. The emitted code stays in this
 * isolated diagnostic process; no device or game content. */
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <sys/mman.h>
#include <unistd.h>
using u8=uint8_t; using u16=uint16_t; using u32=uint32_t; using u64=uint64_t;
using s8=int8_t; using s16=int16_t; using s32=int32_t; using s64=int64_t;
#define verify(x) assert(x)
#define die(x) abort()
#include "rec-ARM/arm_coding.h"
#include "aarch64/macro-assembler-aarch64.h"
using namespace vixl::aarch64;
#include "arm7-regs.inc"
reg_pair arm_Reg[RN_ARM_REG_COUNT];
MacroAssembler *assembler;
#include "arm7-flags.inc"
#include "arm7-emit.inc"
static constexpr u32 N=1u<<31,Z=1u<<30,C=1u<<29,V=1u<<28;
static constexpr u32 sentinel=0x1234abcd;
static unsigned observations=0, bad=0;
struct Result {u32 dest,flags,vs,ge;};
static Result execute(u32 opcode,u32 a,u32 b,u32 flags) {
    size_t bytes=4096;
    void* buf=mmap(nullptr,bytes,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    assert(buf!=MAP_FAILED); memset(arm_Reg,0,sizeof arm_Reg); arm_Reg[RN_PSR_FLAGS].I=flags;
    {
        MacroAssembler a64(static_cast<vixl::byte*>(buf),bytes);
        assembler=&a64;
        a64.Stp(x28,lr,MemOperand(sp,-16,PreIndex)); a64.Mov(x28,x0);
        LoadFlags(); a64.Mov(w1,a); a64.Mov(w2,b); a64.Mov(w3,sentinel);
        armEmit32(opcode);
        a64.Str(w3,arm_reg_operand(0)); a64.Cset(w4,vs); a64.Str(w4,arm_reg_operand(1));
        a64.Cset(w5,ge); a64.Str(w5,arm_reg_operand(2)); StoreFlags();
        a64.Ldp(x28,lr,MemOperand(sp,16,PostIndex)); a64.Ret(); a64.FinalizeCode();
    }
    __builtin___clear_cache(static_cast<char*>(buf),static_cast<char*>(buf)+bytes);
    assert(!mprotect(buf,bytes,PROT_READ|PROT_EXEC));
    reinterpret_cast<void(*)(reg_pair*)>(buf)(arm_Reg);
    Result r={arm_Reg[0].I,arm_Reg[RN_PSR_FLAGS].I,arm_Reg[1].I,arm_Reg[2].I};
    assert(!munmap(buf,bytes)); return r;
}
static u32 op_result(unsigned op,u32 a,u32 b) {
    switch(op) {case 0:case 8:return a&b;case 1:case 9:return a^b;case 12:return a|b;case 13:return b;case 14:return a&~b;case 15:return ~b;default:abort();}
}
static void check(unsigned op,bool s,u32 a,u32 b,u32 incoming,u32 operand,u32 carry,unsigned shift=0,unsigned cond=14,bool take=true,bool arithmetic=false,u32 ref_result=0,u32 ref_flags=0) {
    u32 opcode=(cond<<28)|(op<<21)|(unsigned(s)<<20)|(1<<16)|(3<<12)|shift|2;
    bool flag_logic=take&&!arithmetic&&(s||op==8||op==9);
    bool writes=op!=8&&op!=9;
    u32 r=take?(arithmetic?ref_result:op_result(op,a,operand)):sentinel;
    u32 f=incoming;
    if(flag_logic) f=(r&N)|(r==0?Z:0)|carry|(incoming&V);
    if(arithmetic&&take&&s) f=ref_flags;
    u32 dest=(take&&writes)?r:sentinel;
    Result got=execute(opcode,a,b,incoming);
    ++observations;
    if(got.flags!=f) ++bad;
#ifdef BIRD_CONTROL
    // Old behavior loses only V for these flag-setting logical ops. All
    // other result, condition, N/Z/C and arithmetic controls remain exact.
    if(flag_logic) f&=~V;
#endif
    assert(got.dest==dest && got.flags==f);
    assert(got.vs==unsigned(bool(f&V)));
    assert(got.ge==unsigned(bool(f&N)==bool(f&V)));
}
int main() {
    unsigned logic[]={0,1,8,9,12,13,14,15};
    for(auto op:logic) for(u32 incoming:{0u,C,V,C|V,N|Z|C|V}) {
        for(auto value:{0u,1u,0x80000000u,0xffffffffu})
            check(op,true,0xa5a5a5a5u,value,incoming,value,incoming&C);
        if(op!=8&&op!=9) check(op,false,0x13579bdf,0x2468ace0,incoming,0x2468ace0,incoming&C);
        check(op,true,0x12345678,0xabcdef01,incoming,0xabcdef01,incoming&C,0,0, bool(incoming&Z));
    }
    for(u32 incoming:{0u,V,C,C|V}) {
        check(0,true,~0u,0x80000000u,incoming,0,C,1u<<7); // LSL 1
        check(0,true,~0u,1,incoming,0,C,(1u<<7)|(1u<<5)); // LSR 1
        check(0,true,~0u,0x80000001u,incoming,0xc0000000u,C,(1u<<7)|(2u<<5)); // ASR 1
        check(0,true,~0u,1,incoming,0x80000000u,C,(1u<<7)|(3u<<5)); // ROR 1
        check(0,true,~0u,1,incoming,(incoming&C)?0x80000000u:0,C,3u<<5); // RRX
        check(4,true,0x7fffffffu,1,incoming,1,0,0,14,true,true,0x80000000u,N|V);
        check(2,true,0x80000000u,1,incoming,1,0,0,14,true,true,0x7fffffffu,C|V);
    }
#ifdef BIRD_CONTROL
    assert(bad>0);
#else
    assert(bad==0);
#endif
    printf("ARM7_LOGIC_FLAGS_OK cases=%u reference_flag_mismatches=%u\n",observations,bad);
}
