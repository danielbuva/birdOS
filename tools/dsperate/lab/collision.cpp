// SPDX-License-Identifier: GPL-3.0-or-later
// Link the normal core, compiling this driver with -fno-access-control.
// Two palettes hash to one direct-map slot. Check actual screen pixels
// before inspecting which polygons needed a decoded texture.
#include "core/nds.h"

#include <cstdio>
#include <cstring>
#include <memory>

using namespace ds;

namespace {
constexpr u32 texture = 3u << 26;  // 8 x 8, 16 colours, no transformation
constexpr u32 a = 0, b = 0x1055;
constexpr u32 slot(u32 palette) {
  const u64 key = (static_cast<u64>(texture) << 32) | palette;
  return static_cast<u32>((key * 0x9e3779b97f4a7c15ULL) >> 57);
}
static_assert(a != b && slot(a) == 126 && slot(b) == slot(a));

// RGB666 with five-bit alpha. A zero palette word at index 1 is opaque
// black, so a missing quad or an incorrectly transparent texel fails too.
constexpr u32 red = 0x1f00003f, green = 0x1f003f00, blue = 0x1f3f0000;
constexpr u32 black = 0x1f000000, cyan = green | blue;
struct Mapping { u32 banks, colour; };
constexpr Mapping mapping[] = {{3, cyan}, {0, black}, {1, green}, {2, blue}, {3, cyan}};
constexpr int centres[] = {48, 128, 208};
}

int main(int argc, char** argv) {
  // Negative controls change only the input. All must fail at a pixel.
  const bool alias = argc == 2 && !std::strcmp(argv[1], "--fault=alias");
  const bool stale = argc == 2 && !std::strcmp(argv[1], "--fault=stale");
  const bool single = argc == 2 && !std::strcmp(argv[1], "--fault=single");
  const bool last = argc == 2 && !std::strcmp(argv[1], "--fault=last");
  if (argc != 1 && !(alias || stale || single || last)) return 2;
  auto machine = std::make_unique<NDS>();
  auto& bus = machine->bus;
  auto& gx = machine->gpu3d;
  auto bank = [&](u32 id, u8 v) { bus.write8(Cpu::ARM9, 0x04000240 + id, v); };
  auto w16 = [&](u32 addr, u16 v) { bus.dma_write16(Cpu::ARM9, addr, v); };
  auto w32 = [&](u32 addr, u32 v) { bus.dma_write32(Cpu::ARM9, addr, v); };
  auto cmd = [&](u32 op, u32 v) { w32(0x04000400 + 4 * op, v); };
  w16(0x04000304, 0x820f);
  for (u32 id : {0u, 4u, 5u, 6u}) bank(id, 0x80);
  for (u32 i = 0; i < 32; i += 4) w32(0x06800000 + i, 0x11111111);
  w16(0x06880002, 0x801f);  // E supplies palette A, index 1, with bit 15 set
  w16(0x06890552, 0x03e0);  // F and G overlap at palette B, index 1
  w16(0x06894552, 0x7c00);
  bank(0, 0x83);
  bank(4, 0x83);
  w16(0x04000060, 1);
  w16(0x04000340, 0);
  w32(0x04000350, 0);
  w32(0x04000354, 0x7fff);
  unsigned frame = 0;
  for (u32 mode : {0u, 1u}) {  // modulate white, then decal
    for (auto m : mapping) {
      u32 banks = m.banks;
      if (single && frame == 0) banks = 1;
      if (stale && frame == 1) banks = 3;
      bank(5, (banks & 1) ? 0x93 : 0);
      bank(6, (banks & 2) ? 0x93 : 0);
      cmd(0x10, 0); cmd(0x15, 0);
      cmd(0x10, 1); cmd(0x15, 0);
      cmd(0x60, 0xbfff0000);
      for (u32 j = 0; j < 3; ++j) {
        // Distinct polygon IDs force resubmission even at a repeated mapping.
        cmd(0x29, 0xc0 | (mode << 4) | (31u << 16) | ((1 + frame * 3 + j) << 24));
        cmd(0x2a, texture);
        cmd(0x2b, ((j == 1 && !alias) || (j == 2 && last)) ? b : a);
        cmd(0x40, 1); cmd(0x20, 0x7fff); cmd(0x22, 0);
        for (int i = 0; i < 4; ++i) {
          const int x = centres[j] + ((i == 1 || i == 2) ? 24 : -24);
          const u16 vx = static_cast<u16>((x - 128) * 32);
          const u16 vy = static_cast<u16>(i < 2 ? 2048 : -2048);
          cmd(0x23, vx | (static_cast<u32>(vy) << 16)); cmd(0x23, 0);
        }
        cmd(0x41, 0);
      }
      cmd(0x50, 0);
      gx.vblank();
      gx.render_frame();
      gx.sync_raster();
      const auto picture = gx.frame_ref(false);
      if (!picture.out || gx.render_polygon_count() != 3) return 2;
      // The quads span lines 48 to 144. Leave a one-dot inset to avoid
      // depending on the edge fill rule. The background is transparent.
      for (int y = 49; y < 143; ++y) {
        const auto* row = gx.line(picture, y);
        if (!row || row[0] != 0) return 2;
        for (int j = 0; j < 3; ++j) {
          const u32 expected = j == 1 ? m.colour : red;
          for (int x = centres[j] - 23; x < centres[j] + 23; ++x) {
            if (row[x] != expected) {
              std::fprintf(stderr, "collision frame %u pixel (%d,%d) got %08x expected %08x\n",
                           frame, x, y, row[x], expected);
              return 1;
            }
          }
        }
      }
      const auto& views = gx.renderer().poly_texels_;
      if (views.size() != 3) return 2;
      for (u32 j = 0; j < 3; ++j) {
        const auto& p = *gx.render_polygons()[j];
        const bool cached = j == 1 && (m.banks == 0 || m.banks == 3);
        if (p.texparam != texture || p.texpal != (j == 1 ? b : a) || bool(views[j]) != cached) {
          std::fprintf(stderr, "collision frame %u polygon %u texture %08x palette %04x cached %d expected %d\n",
                       frame, j, p.texparam, p.texpal, int(bool(views[j])), int(cached));
          return 1;
        }
      }
      ++machine->frame_count;
      ++frame;
    }
  }
  std::printf("%u A/B/A pictures OK, direct-map slot %u\n", frame, slot(a));
}
