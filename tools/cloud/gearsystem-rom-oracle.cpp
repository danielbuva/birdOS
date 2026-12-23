#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include "Cartridge.h"

static void check(bool ok, const char *what) {
    if (!ok) { std::fprintf(stderr, "FAIL %s\n", what); std::exit(1); }
}

int main() {
    const int sizes[] = {8,16,24,32,48,64,128,256,384,512,768,1024};
    Cartridge c;
    unsigned cases = 0;
    size_t bytes = 0;
    for (int kib : sizes) for (bool gg : {false, true}) for (bool copier : {false, true}) {
        const int n = kib * 1024;
        // Original ordinary diagnostic byte pattern and a standard Sega header;
        // no copyrighted game content. This oracle exercises load metadata, not
        // execution of these layout-only test cartridges.
        std::vector<u8> raw(n);
        for (int i = 0; i < n; ++i) raw[i] = (u8)((unsigned)i * 37U + ((unsigned)i >> 8));
        std::fill(raw.begin(), raw.begin()+32, 0);
        int hdr = n >= 0x8000 ? 0x7ff0 : n >= 0x4000 ? 0x3ff0 : 0x1ff0;
        std::memcpy(raw.data()+hdr, "TMR SEGA", 8);
        raw[hdr+15] = gg ? 0x60 : 0x40;
        std::vector<u8> buf(copier ? 512 : 0, 0x5a);
        buf.insert(buf.end(),raw.begin(),raw.end());
        c.Reset();
        check(c.LoadFromBuffer(buf.data(), (int)buf.size(), gg ? "fixture.gg" : "fixture.sms"), "load");
        check(c.GetROMSize() == n && c.IsReady() && c.IsValidROM(), "metadata");
        const int padded = std::max(c.GetROMBankCount()*0x4000,c.GetROMBankCount8k()*0x2000);
        check(padded >= n, "padded length");
        check(!std::memcmp(c.GetROM(),raw.data(),n),"prefix");
        for (int i=n;i<padded;++i) check(c.GetROM()[i]==0xff,"tail");
        printf("%d %d %d %d %d %d %08x %d %d %d\n",kib,gg,copier,padded,c.GetROMBankCount(),
               c.GetROMBankCount8k(),(unsigned)c.GetCRC(),(int)c.GetType(),(int)c.GetZone(),c.IsGameGear());
        Cartridge::ForceConfiguration config = {c.GetType(), c.GetZone(), Cartridge::CartridgeUnknownRegion,
                gg ? Cartridge::CartridgeGG2ASIC : Cartridge::CartridgeSMS};
        // Forcing ordinary system/mapper config recomputes metadata in the
        // original implementation; compare it, without changing it.
        c.ForceConfig(config);
        check(!std::memcmp(c.GetROM(),raw.data(),n),"forced prefix");
        for (int i=n;i<padded;++i) check(c.GetROM()[i]==0xff,"forced tail");
        printf("forced %08x %d %d %d\n",(unsigned)c.GetCRC(),(int)c.GetType(),(int)c.GetZone(),c.IsGameGear());
        ++cases; bytes+=n;
    }
    printf("PASS %u ordinary layouts; %zu prefix bytes checked each arm\n",cases,bytes);
}
