/* Ordinary driver start/stop lifecycle and transport-result oracle.
 * Actual adapted start/stop and RX service body, mocked hardware.
 * No real radio, crafted traffic, device fault reproduction or timing. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#define RTK_MAX_TX_QUEUE_NUM 4
#define SZ_64K 65536u
#define REG_SDIO_RX0_REQ_LEN 0u
#define REG_SDIO_HISR 1u
#define REG_SDIO_HISR_RX_REQUEST 1u
typedef uint32_t u32;
struct work_data {int work;};
struct rtw_sdio { int sdio_func,irq_lock; bool running;struct work_data work_data,*tx_handler_data;int tx_queue[4];};
struct rtw_dev {void* priv;int hw;bool legacy;};
static struct rtw_sdio s;static struct rtw_dev d;
static bool host_claimed,locked,enabled;static unsigned agg,purges,cancels,reads,fifos;
static int result;
static void sdio_claim_host(int f){assert(f==s.sdio_func&&!host_claimed&&!locked);host_claimed=true;}
static void sdio_release_host(int f){assert(f==s.sdio_func&&host_claimed&&!locked);host_claimed=false;}
static void mutex_lock(int*m){assert(m==&s.irq_lock&&!locked);locked=true;}
static void mutex_unlock(int*m){assert(m==&s.irq_lock&&locked);locked=false;}
static void rtw_sdio_enable_rx_aggregation(struct rtw_dev*r){assert(r==&d&&!host_claimed&&!locked);agg++;}
static void rtw_sdio_enable_interrupt(struct rtw_dev*r){assert(r==&d&&host_claimed&&locked&&s.running);enabled=true;}
static void rtw_sdio_disable_interrupt(struct rtw_dev*r){assert(r==&d&&host_claimed&&locked&&!s.running);enabled=false;}
static void ieee80211_purge_tx_queue(int hw,int*q){assert(hw==d.hw&&!host_claimed&&!locked);*q=0;purges++;}
static void cancel_work_sync(int*work){assert(work==&s.work_data.work&&!host_claimed&&!locked&&!s.running&&!enabled);cancels++;}
static bool rtw_chip_wcpu_8051(struct rtw_dev*r){assert(r==&d);return r->legacy;}
static u32 rtw_read16(struct rtw_dev*r,unsigned reg){assert(r==&d&&reg==REG_SDIO_RX0_REQ_LEN&&r->legacy);return reads++<2?128:0;}
static u32 rtw_read32(struct rtw_dev*r,unsigned reg){
    assert(r==&d);
    if(reg==REG_SDIO_HISR){assert(r->legacy);return REG_SDIO_HISR_RX_REQUEST;}
    assert(reg==REG_SDIO_RX0_REQ_LEN&&!r->legacy);return reads++<2?128:0;
}
static int rtw_sdio_rxfifo_recv(struct rtw_dev*r,u32 len){assert(r==&d&&len==128);fifos++;return result;}
#include "sdio-lifecycle.inc"
int main(void){
    s.tx_handler_data=&s.work_data;d.priv=&s;
    for(unsigned cycle=0;cycle<32;cycle++){
        for(int i=0;i<RTK_MAX_TX_QUEUE_NUM;i++)s.tx_queue[i]=i+1;
        assert(rtw_sdio_start(&d)==0&&s.running&&enabled&&!host_claimed&&!locked);
        for(int i=0;i<RTK_MAX_TX_QUEUE_NUM;i++){assert(!s.tx_queue[i]);s.tx_queue[i]=i+1;}
        rtw_sdio_stop(&d);assert(!s.running&&!enabled&&!host_claimed&&!locked);
        for(int i=0;i<RTK_MAX_TX_QUEUE_NUM;i++)assert(!s.tx_queue[i]);
    }
    assert(agg==32&&cancels==32&&purges==256);
    for(int legacy=0;legacy<=1;legacy++){
        d.legacy=legacy;result=0;reads=fifos=0;
        rtw_sdio_rx_isr(&d);assert(fifos==2&&reads==3);
        result=-EIO;reads=fifos=0;
        rtw_sdio_rx_isr(&d);assert(fifos==1&&reads==1);
    }
    printf("SDIO_LIFECYCLE_OK cycles=32 queue_purges=%u cancelled=%u ordinary_rx_paths=4\n",purges,cancels);
}
