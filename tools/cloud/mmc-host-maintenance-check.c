/* Actual valid-segment descriptor builder and stop-result branch.
 * Authored ordinary mapped spans, not physical I/O or DMA execution. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
typedef uint32_t u32;typedef uint64_t dma_addr_t;
#define BIT(x) (1u<<(x))
#include "mmc-idma-flags.inc"
#define cpu_to_le32(x) ((u32)(x))
#define min(a,b) ((a)<(b)?(a):(b))
struct sunxi_idma_des{u32 config,buf_size,buf_addr_ptr1,buf_addr_ptr2;};
struct scatterlist {dma_addr_t address;unsigned length,dma_len;};
#define sg_dma_address(s) ((s)->address)
#define sg_dma_len(s) ((s)->dma_len)
#define for_each_sg(list,sg,n,i) for((i)=0,(sg)=(list);(i)<(unsigned)(n);(i)++,(sg)++)
struct mmc_data {struct scatterlist *sg;unsigned sg_len;};
struct cfg {unsigned idma_des_size_bits,idma_des_shift;};
struct sunxi_mmc_host {void* sg_cpu;dma_addr_t sg_dma;struct cfg*cfg;int mmc;};
static unsigned barriers;
#define wmb() do{barriers++;}while(0)
#include "mmc-idma-functions.inc"
struct mmc_command{int error;u32 resp[4];};
struct mmc_request{struct mmc_command*stop;};
#define SDXC_COMMAND_DONE BIT(2)
#define SDXC_INTERRUPT_ERROR_BIT BIT(3)
#define REG_RESP0 0
#define REG_RINTR 1
#define mmc_dev(x) (x)
#define dev_err(d,...) ((void)(d))
static unsigned clears;
static u32 mmc_readl(struct sunxi_mmc_host*h,int reg){(void)h;assert(reg==REG_RESP0);return 0x12345678;}
static void mmc_writel(struct sunxi_mmc_host*h,int reg,u32 val){(void)h;assert(reg==REG_RINTR&&val==0xffff);clears++;}
static void stop_result(struct sunxi_mmc_host*host,struct mmc_request*req,u32 ri){
#include "mmc-stop.inc"
}
static unsigned cases;
static void check(struct cfg cfg,struct scatterlist *sg,unsigned original_count,unsigned mapped_count,unsigned n,const unsigned*lengths,const dma_addr_t*addresses){
    struct sunxi_idma_des desc[8];memset(desc,0x5a,sizeof desc);
    struct mmc_data data={sg,original_count};struct sunxi_mmc_host host={desc,0x100000,&cfg,0};
#ifdef BIRD_CANDIDATE
    sunxi_mmc_init_idma_des(&host,&data,mapped_count);
#else
    assert(original_count==mapped_count);
    sunxi_mmc_init_idma_des(&host,&data);
#endif
    for(unsigned i=0;i<n;i++){
        u32 flags=SDXC_IDMAC_DES0_CH|SDXC_IDMAC_DES0_OWN;
        if(i==0)flags|=SDXC_IDMAC_DES0_FD;
        if(i==n-1)flags|=SDXC_IDMAC_DES0_LD|SDXC_IDMAC_DES0_ER;
        else flags|=SDXC_IDMAC_DES0_DIC;
        assert(desc[i].config==flags);
        assert(desc[i].buf_size==(lengths[i]==(1u<<cfg.idma_des_size_bits)?0:lengths[i]));
        assert(desc[i].buf_addr_ptr1==(addresses[i]>>cfg.idma_des_shift));
        assert(desc[i].buf_addr_ptr2==(i==n-1?0:((host.sg_dma+(i+1)*sizeof desc[0])>>cfg.idma_des_shift)));
    }
    assert(desc[n].config==0x5a5a5a5a);cases++;
}
int main(void){
    unsigned widths[]={13,16};
    for(unsigned i=0;i<2;i++)for(unsigned shift=0;shift<=2;shift+=2){
        struct cfg cfg={widths[i],shift};unsigned max=1u<<cfg.idma_des_size_bits;
        struct scatterlist plain[]={{0x200000,512,512},{0x280000,max,max},{0x380000,1024,1024}};
        unsigned len[]={512,max,1024};dma_addr_t addr[]={0x200000,0x280000,0x380000};
        check(cfg,plain,3,3,3,len,addr);
#ifdef BIRD_CANDIDATE
        // Ordinary merged DMA segments while original segment limit holds.
        struct scatterlist merged[]={{0x200000,max,max+1024},{0x380000,1024,1024},{0,0,0}};
        unsigned ml[]={max,1024,1024};dma_addr_t ma[]={0x200000,0x200000+max,0x380000};
        check(cfg,merged,3,2,3,ml,ma);
#endif
    }
    struct sunxi_mmc_host h={0};struct mmc_command cmd={.error=-EIO,.resp={0x99}};struct mmc_request req={&cmd};
    stop_result(&h,&req,SDXC_COMMAND_DONE);assert(cmd.resp[0]==0x12345678);
#ifdef BIRD_CANDIDATE
    assert(cmd.error==0);
#else
    assert(cmd.error==-EIO);
#endif
    cmd.error=0;cmd.resp[0]=0x99;
    stop_result(&h,&req,0);
#ifdef BIRD_CANDIDATE
    assert(cmd.error==-ETIMEDOUT&&cmd.resp[0]==0x99);
#else
    assert(cmd.error==0&&cmd.resp[0]==(u32)-ETIMEDOUT);
#endif
    req.stop=NULL;stop_result(&h,&req,SDXC_COMMAND_DONE);assert(clears==3&&barriers==cases);
    printf("MMC_HOST_OK valid_descriptor_cases=%u barrier_calls=%u ordinary_stop_results=3\n",cases,barriers);
}
