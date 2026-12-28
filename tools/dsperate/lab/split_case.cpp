// SPDX-License-Identifier: GPL-3.0-or-later
// Split display skips fetching the software 3D row. With --guard the
// previously installed row becomes unreadable before the split pass.
#include "core/nds.h"
#include <array>
#include <cstdio>
#include <cstring>
#include <memory>
#include <sys/mman.h>
#include <unistd.h>

using namespace ds;

int main(int argc, char** argv) {
  const bool guard = argc == 2;
  if (argc > 2 || (guard && std::strcmp(argv[1], "--guard"))) return 2;
  auto n = std::make_unique<NDS>();
  const long page = sysconf(_SC_PAGESIZE);
  if (page < 1024) return 2;
  void* p = mmap(nullptr, page, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  if (p == MAP_FAILED) { std::perror("mmap"); return 2; }
  auto* line = static_cast<gpu::Pixel*>(p);
  for (u32 i = 0; i < 256; ++i) line[i] = 0x1F003F00;

  n->io.powcnt1 = 0x820F;
  n->gpu.set_powcnt(0x820F);
  auto& en = n->gpu.engine[0];
  auto w16 = [&](u32 address, u16 value) { n->bus.dma_write16(Cpu::ARM9, address, value); };
  w16(0x04000240, 0x0081);
  n->bus.dma_write32(Cpu::ARM9, 0x04000000, 0x00010308);  // BG0 3D and BG1
  w16(0x04000008, 1);  // BG0 behind BG1
  w16(0x0400000A, 4);  // BG1 text, tiles at 0x4000
  w16(0x05000000, 0x7C00);
  w16(0x05000002, 0x001F);
  for (u32 x = 0; x < 32; ++x) w16(0x06000000 + 2 * x, 1);
  n->bus.dma_write32(Cpu::ARM9, 0x06004020, 0x00001111);
  w16(0x04000050, 0x2142);  // blend BG1 over BG0 or backdrop
  w16(0x04000052, 0x0808);
  en.apply_pending();
  for (int i = 0; i < 3; ++i) en.pre_draw(0, false);
  en.render_sprites(0);

  en.set_split3d(gpu::Split3D::Gpu);
  en.set_3d_line(nullptr);
  en.render_line(0);
  if (!en.split_on()) return 2;
  std::array<u32, 256> words{}, pixels{};
  std::memcpy(words.data(), en.split(), sizeof words);
  std::memcpy(pixels.data(), en.output(), sizeof pixels);
  for (u32 x = 0; x < 256; ++x) {
    const u32 expected = (x & 4) ? 0xFF3E0000u : 0xFF1F001Fu;
    if (pixels[x] != expected) {
      std::fprintf(stderr, "BG1 control x=%u got %08x expected %08x\n", x, pixels[x], expected);
      return 1;
    }
  }
  en.set_split3d(gpu::Split3D::Off);
  en.set_3d_line(line);
  en.render_line(0);
  if (en.split_on() || en.output()[4] != 0xFF003F00u) return 2;
  en.set_split3d(gpu::Split3D::Gpu);
  if (guard && mprotect(p, page, PROT_NONE)) { std::perror("mprotect"); return 2; }
  en.render_line(0);
  const bool ok = en.split_on() && !std::memcmp(pixels.data(), en.output(), sizeof pixels) &&
                  !std::memcmp(words.data(), en.split(), sizeof words);
  en.set_3d_line(nullptr);
  munmap(p, page);
  std::printf("%s split BG1, backdrop and merge words %s\n",
              guard ? "Guarded" : "Readable", ok ? "OK" : "differ");
  return !ok;
}
