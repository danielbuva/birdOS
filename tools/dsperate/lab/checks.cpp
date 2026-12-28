// SPDX-License-Identifier: GPL-3.0-or-later
// A single link for repeated rollback builds. Preserve argc and argv.
#include <cstring>

int check_render3d_scenes(int, char**);
int check_again_scenes(int, char**);
int check_test_gpu();

int main(int argc, char** argv) {
  if (!argc) return 64;
  const char* slash = std::strrchr(argv[0], '/');
  const char* name = slash ? slash + 1 : argv[0];
  if (!std::strcmp(name, "render3d_scenes")) return check_render3d_scenes(argc, argv);
  if (!std::strcmp(name, "again_scenes")) return check_again_scenes(argc, argv);
  if (!std::strcmp(name, "test_gpu")) return check_test_gpu();
  return 64;
}
