// SPDX-License-Identifier: GPL-2.0-or-later
// Ordinary synthetic RAM equality checks for unselected Flycast state profiler.
// No generated native code is executed or retained by this diagnostic.
#include "state_load_probe.h"
#include <array>
#include <cassert>
#include <cstdio>

int main()
{
    const size_t page = 4096;
    std::array<uint8_t, 4 * page> ram{};
    for (size_t i = 0; i < ram.size(); ++i)
        ram[i] = static_cast<uint8_t>((i * 17 + i / page) & 255);
    StateLoadPages probe;
    probe.begin(ram.data(), ram.size(), page);
    assert(probe.capture(32, 16));
    assert(probe.capture(64, 8)); // overlapping capture of first page
    assert(probe.capture(page - 8, 16)); // ordinary two-page range
    assert(probe.capture(2 * page + 64, 8));
    assert(probe.count() == 3 && probe.capturedBytes() == 3 * page);
    assert(!probe.matches(32, 16)); // no comparison made yet
    assert(probe.compare(ram.data(), ram.size()) == 3);
    assert(probe.matches(32, 16) && probe.matches(page - 8, 16));

    ram[35] ^= 1; // ordinary modified code bytes
    assert(probe.compare(ram.data(), ram.size()) == 2);
    assert(!probe.matches(32, 16) && !probe.matches(page - 8, 16));
    assert(probe.matches(2 * page + 64, 8));
    ram[35] ^= 1;

    ram[300] ^= 1; // data on the same page as code, not only opcode bytes
    assert(probe.compare(ram.data(), ram.size()) == 2);
    assert(!probe.matches(32, 16));
    ram[300] ^= 1;

    ram[page + 3] ^= 1;
    assert(probe.compare(ram.data(), ram.size()) == 2);
    assert(probe.matches(32, 16) && !probe.matches(page - 8, 16));
    ram[page + 3] ^= 1;

    ram[3 * page] ^= 1; // unrelated page never copied by the probe
    assert(probe.compare(ram.data(), ram.size()) == 3);
    assert(probe.matches(32, 16) && probe.matches(page - 8, 16));
    assert(!probe.matches(3 * page, 1)); // unobserved, not a match

    auto replacement = ram;
    assert(probe.compare(replacement.data(), replacement.size()) == 0);
    assert(!probe.matches(32, 16));
    assert(probe.compare(ram.data(), ram.size() - page) == 0);
    assert(!probe.matches(32, 16));
    assert(!probe.capture(ram.size() - 2, 4));
    assert(!probe.capture(0, 0));
    assert(probe.count() == 3);

    probe.begin(nullptr, 0, page); // new cold session / unsupported context
    assert(!probe.capture(0, 16) && !probe.matches(0, 16));
    assert(probe.compare(ram.data(), ram.size()) == 0);
    std::puts("10 ordinary backed-page probe checks PASS; no native code reuse");
}
