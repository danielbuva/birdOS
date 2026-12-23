/* Actual request-preparation block, authored ordinary queue lifecycle. */
#include <assert.h>
#include <stdio.h>
#include <stdbool.h>
#define RQF_DONTPREP (1u<<0)
#define MQRQ_XFER_SINGLE_BLOCK (1u<<0)
#define OTHER (1u<<5)
struct pdu {unsigned retries,flags;};
struct request {unsigned rq_flags;struct pdu state;};
static struct pdu *req_to_mmc_queue_req(struct request *r){return &r->state;}
static void prepare(struct request *req){
#include "queue-prepare.inc"
}
int main(void){
    struct request req={.rq_flags=OTHER};
    unsigned reused_flags=0;
    for(unsigned i=0;i<128;i++){
        req.rq_flags=OTHER;
        req.state.retries=3;
        req.state.flags=MQRQ_XFER_SINGLE_BLOCK;
        prepare(&req);
        assert(req.rq_flags==(RQF_DONTPREP|OTHER)&&req.state.retries==0);
        if(req.state.flags)reused_flags++;
        // Ordinary requeue of the already-prepared request keeps its state.
        req.state.retries=2;req.state.flags=MQRQ_XFER_SINGLE_BLOCK;
        prepare(&req);
        assert(req.rq_flags==(RQF_DONTPREP|OTHER)&&req.state.retries==2&&req.state.flags==MQRQ_XFER_SINGLE_BLOCK);
    }
#ifdef BIRD_CANDIDATE
    assert(reused_flags==0);
#else
    assert(reused_flags==128);
#endif
    printf("REQUEST_LIFECYCLE_OK slots=128 unexpected_inherited_flags=%u retries_preserved=128\n",reused_flags);
}
