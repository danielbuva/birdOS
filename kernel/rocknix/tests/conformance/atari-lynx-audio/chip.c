// SPDX-License-Identifier: MIT
// Thin original wrapper for native libvgm Mikey; only ordinary register writes.
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include "emu/cores/mikey.h"

#define N 8192
int main(int argc, char** argv) {
    if (argc < 3 || (argc % 2) != 1) return 2;
    DEV_GEN_CFG cfg = {0};
    DEV_INFO info = {0};
    cfg.clock = 16000000;
    const DEV_DEF *dev = sndDev_Mikey.cores[0];
    if (dev->Start(&cfg,&info)!=0 || info.sampleRate!=1000000) return 3;
    void *chip=info.dataPtr->chipInf;
    dev->Reset(chip);
    DEVFUNC_WRITE_A8D8 write=(DEVFUNC_WRITE_A8D8)dev->rwFuncs[0].funcPtr;
    for (int i=1;i<argc;i+=2)write(chip,(UINT8)atoi(argv[i]),(UINT8)atoi(argv[i+1]));
    DEV_SMPL left[N],right[N],*outputs[2]={left,right};
    dev->Update(chip,N,outputs);
    for (int i=0;i<N;i++) {
        uint32_t pair[2]={(uint32_t)left[i],(uint32_t)right[i]};
        for (int j=0;j<2;j++)for (int b=0;b<4;b++)putchar((pair[j]>>(b*8))&255);
    }
    dev->Stop(chip);
    return ferror(stdout)?1:0;
}
