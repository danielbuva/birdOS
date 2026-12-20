/* The archive keeps its own descriptor. Only this basename reaches the
 * engine's fixed-size derived filenames. Leave room for ".controls". */
#ifndef BIRD_OPENBOR_H
#define BIRD_OPENBOR_H
#include <stddef.h>
#define BIRD_BOR_STEM (255 - 9)
extern char bird_bor_title[BIRD_BOR_STEM + 1];
int bird_bor_open(const char *path, char *pack, size_t capacity);
int bird_bor_mapper(void);
#endif
