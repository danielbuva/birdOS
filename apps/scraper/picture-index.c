/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Host tool behind picture-index.py, so that both sides use match.h.
 *   picture-index keys            name per line in, "key<TAB>key..." out
 *   picture-index match FILE DIR [likeness]  stem per line in, "how<TAB>collection<TAB>kind<TAB>picture" out */
#include <stdio.h>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include "match.h"

int main(int argc, char **argv)
{
    char line[4096], key[MATCH_KEY];
    struct words w;
    struct match_index x;
    const struct match_system *system = NULL;
    if (argc >= 4 && !strcmp(argv[1], "match")) {
        struct stat s;
        int fd = open(argv[2], O_RDONLY);
        void *data = fd < 0 || fstat(fd, &s) ? MAP_FAILED : mmap(NULL, (size_t)s.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
        if (data == MAP_FAILED || !match_open(&x, data, (size_t)s.st_size) || !(system = match_system(argv[3])))
            return fprintf(stderr, "no index or system\n"), 1;
    } else if (argc != 2 || strcmp(argv[1], "keys"))
        return fprintf(stderr, "keys | match INDEX DIRECTORY\n"), 2;
    while (fgets(line, sizeof(line), stdin)) {
        line[strcspn(line, "\n")] = 0;
        if (system) {
            struct match_answer a = match_game(&x, system, line, NULL, NULL);
            if (a.how)
                printf("%c\t%s\t%c\t%s\n", a.how, x.sets[a.set].name, match_kind(&x, a.picture), match_name(&x, a.picture));
            else
                puts("-");
            continue;
        }
        for (int part = 0; match_words(&w, line, (int)strlen(line), part); part++) {
            match_key(key, &w);
            printf("%s%s", part ? "\t" : "", key);
        }
        putchar('\n');
    }
    return 0;
}
