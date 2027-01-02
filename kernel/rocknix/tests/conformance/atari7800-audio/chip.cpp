// SPDX-License-Identifier: GPL-2.0-or-later
// Thin original host wrapper: direct TIA generator ticks, no save/load.
#include "AudioChannel.hxx"
#include <cstdlib>
#include <cstdio>

int main(int argc, char** argv) {
    if (argc != 7) return 2;
    AudioChannel ch[2];
    for (size_t i=0;i<2;++i) {
        ch[i].reset();
        ch[i].audc(std::atoi(argv[1+i*3]));
        ch[i].audf(std::atoi(argv[2+i*3]));
        ch[i].audv(std::atoi(argv[3+i*3]));
    }
    for (unsigned t=0;t<4096;++t) {
        for (auto& c:ch) { c.phase0(); c.phase1(); }
        for (auto& c:ch) std::putchar(c.actualVolume());
    }
    return std::ferror(stdout) ? 1 : 0;
}
