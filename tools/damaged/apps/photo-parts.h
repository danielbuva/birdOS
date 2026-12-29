/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * In place of stb_image, which few computers have, for the test of what
 * apps/photos does with damaged pictures: every GIF and BMP is a damaged one. */
#include <stdlib.h>
static int stbi_info_from_memory(const unsigned char *d, int n, int *w, int *h, int *c) { return 0; }
static unsigned char *stbi_load_from_memory(const unsigned char *d, int n, int *w, int *h, int *c, int k) { return NULL; }
static void stbi_image_free(void *p) { free(p); }
