// SPDX-License-Identifier: GPL-3.0-or-later
// One executable for all four drawing costs, with or without a profile.
#include "driver.h"
#include <cstdio>
#include <cstring>

int main(int argc, char** argv) {
  if (argc > 1) {
    if (!std::strcmp(argv[1], "raster")) return raster_cost(argc - 1, argv + 1);
    if (!std::strcmp(argv[1], "geometry")) return geometry_cost(argc - 1, argv + 1);
    if (!std::strcmp(argv[1], "layers")) return layers_cost(argc - 1, argv + 1);
    if (!std::strcmp(argv[1], "display")) return display_cost(argc - 1, argv + 1);
  }
  std::fputs("usage: drawing raster|geometry|layers|display PICTURES [ARGS...]\n", stderr);
  return 2;
}
