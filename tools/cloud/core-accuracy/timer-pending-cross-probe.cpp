// SPDX-License-Identifier: GPL-2.0-or-later
#include "tima.h"
#include "savestate.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
using namespace gambatte;
static void tac(Tima &t,unsigned data,unsigned long cc,unsigned div,TimaInterruptRequester req) {
#ifdef PROPOSAL
    t.setTac(data,cc,div,req);
#else
    (void)div; t.setTac(data,cc,req);
#endif
}
int main(int argc,char**argv) {
    if(argc!=3)return 2;
    Tima t;
    InterruptRequester irq;
    TimaInterruptRequester i(irq);
    SaveState s;
    unsigned char hram[0x200]={};
    s.mem.ioamhram.set(hram,sizeof hram);
    if(!strcmp(argv[1],"create")){
        bool disabled=!strcmp(argv[2],"disabled");
        unsigned long cc=disabled?8:16;
        t.setTma(255,0,i);t.setTima(255,0,i);tac(t,5,0,0,i);
        if(disabled)tac(t,0,cc,8,i);
        s.cpu.cycleCounter=cc;
        hram[0x105]=t.tima(cc); hram[0x106]=255; hram[0x107]=disabled?0:5;
        hram[0x10f]=irq.ifreg();hram[0x1ff]=0;
        t.saveState(s);irq.saveState(s);
        printf("%lu %lu %lu %u %u %u %u %u %u %lu\n",cc,s.mem.timaLastUpdate,s.mem.tmatime,hram[0x105],hram[0x106],hram[0x107],hram[0x10f],s.mem.IME,s.mem.halted,s.mem.minIntTime);
        return 0;
    }
    FILE*f=fopen(argv[2],"r");if(!f)return 2;
    unsigned tima,tma,tacv,ifreg,ime,halt;
    if(fscanf(f,"%lu %lu %lu %u %u %u %u %u %u %lu",&s.cpu.cycleCounter,&s.mem.timaLastUpdate,&s.mem.tmatime,&tima,&tma,&tacv,&ifreg,&ime,&halt,&s.mem.minIntTime)!=10)return 2;
    fclose(f);
    hram[0x105]=tima;hram[0x106]=tma;hram[0x107]=tacv;hram[0x10f]=ifreg;s.mem.IME=ime;s.mem.halted=halt;
    t.loadState(s,i);irq.loadState(s);
    unsigned long reload=s.mem.tmatime;
    printf("loaded cc=%lu tac=%u due=%lu scheduled=%lu TIMA=%u IF=%u\n",s.cpu.cycleCounter,tacv,reload,irq.eventTime(intevent_tima),t.tima(s.cpu.cycleCounter),irq.ifreg());
    if(irq.eventTime(intevent_tima)==reload)t.doIrqEvent(i);
    printf("at due TIMA=%u IF=%u next=%lu\n",t.tima(reload),irq.ifreg(),irq.eventTime(intevent_tima));
    return 0;
}
