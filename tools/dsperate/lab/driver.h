// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdlib>

// A combined executable keeps the same core and link layout for all
// measurements and collects just one set of profiles per build.
#ifdef DS_DRAWING_LAB
#define LAB_ENTRY(name) name
int raster_cost(int, char**);
int geometry_cost(int, char**);
int layers_cost(int, char**);
int display_cost(int, char**);
#else
#define LAB_ENTRY(name) main
#endif

static inline unsigned scene_seed(unsigned initial) {
#ifdef DS_DRAWING_LAB
  if (const char* training = std::getenv("DS_LAB_SEED"))
    return static_cast<unsigned>(std::strtoul(training, nullptr, 0));
#endif
  return initial;
}
