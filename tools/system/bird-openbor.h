/* The archive keeps its own descriptor. Only this basename reaches the
 * engine's fixed-size derived filenames. Leave room for ".controls". */
#ifndef BIRD_OPENBOR_H
#define BIRD_OPENBOR_H
#include <stddef.h>
#define BIRD_BOR_STEM (255 - 9)
extern char bird_bor_title[BIRD_BOR_STEM + 1];
int bird_bor_open(const char *path, char *pack, size_t capacity);
int bird_bor_mapper(void);
enum bird_bor_file { BOR_GAME, BOR_SCORE, BOR_CONFIG, BOR_DEFAULT, BOR_KEYS,
                     BOR_SCRIPT, BOR_CUSTOM, BOR_FILES };
/* Both return 0. The first: the card could not give the file back. The second: it
 * could, and the engine can't use what is in it. */
int bird_bor_protect(enum bird_bor_file type);
int bird_bor_useless(enum bird_bor_file type);
int bird_bor_error(const char *path);
int bird_bor_status(int status);
int bird_bor_read(enum bird_bor_file type, const char *path, void *data, size_t size,
                  unsigned version);
int bird_bor_write(enum bird_bor_file type, const char *path, const void *data,
                   size_t length, int newline);
int bird_bor_checkpoint(const char *game, const void *levels, size_t bytes,
                        char *script, const void *data, size_t length);
int bird_bor_pending(const char *path);
#endif
