// SPDX-License-Identifier: GPL-2.0-or-later
#include "tima.h"
#include "savestate.h"
#include <cassert>
#include <cstdio>
#include <cstring>
using namespace gambatte;
int main() {
    Tima live, restored;
    InterruptRequester irq, irq2;
    TimaInterruptRequester i(irq), j(irq2);
    live.setTma(0xff, 0, i);
    live.setTima(0xff, 0, i);
    live.setTac(5, 0, 0, i);
    // Divider bit 3 high: disable creates the falling edge/overflow.
    live.setTac(0, 8, 8, i);
    unsigned char hram[0x200]={};
    SaveState s;
    s.cpu.cycleCounter=8;
    s.mem.ioamhram.set(hram,sizeof hram);
    hram[0x105]=live.tima(8); hram[0x106]=0xff; hram[0x107]=0;
    hram[0x10f]=irq.ifreg(); hram[0x1ff]=0;
    live.saveState(s);irq.saveState(s);
    assert(hram[0x105]==0 && s.mem.tmatime==11 && irq.eventTime(intevent_tima)==11);
    restored.loadState(s,j);irq2.loadState(s);
    printf("saved cc=%lu reload=%lu TAC=%u TIMA=%u next=%lu restored-next=%lu\n",s.cpu.cycleCounter,s.mem.tmatime,hram[0x107],hram[0x105],irq.eventTime(intevent_tima),irq2.eventTime(intevent_tima));
    assert(irq2.eventTime(intevent_tima)==11);
    assert(live.tima(9)==0 && restored.tima(9)==0);
    live.doIrqEvent(i);restored.doIrqEvent(j);
    assert(irq.ifreg()==4 && irq2.ifreg()==4);
    assert(live.tima(11)==255 && restored.tima(11)==255);
    assert(irq.eventTime(intevent_tima)==disabled_time && irq2.eventTime(intevent_tima)==disabled_time);
    assert(live.tima(15)==255 && restored.tima(15)==255);
    puts("PASS actual Tima save/load pending disabled, one IRQ then reload, no recurring IRQ");
}
