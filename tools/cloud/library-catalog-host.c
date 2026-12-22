/* Read a fixture catalog emitted by the mounted-card indexer with the real
 * launcher loader and path lookup implementation, not a Python re-encoding. */
#define BIRD_TEST_CARD_CATALOG "unused"
#define BIRD_TEST_SAME_CATALOG "unused"
#define main runtime_host_main
#include "../../kernel/rocknix/tests/launcher-runtime-host.c"
#undef main

int main(int argc, char **argv) {
    u64 bytes = 0;
    u32 count = 0;
    char line[4096];
    char *data;
    FILE *expected;
    unsigned char *seen;

    if (argc != 3) {
        fprintf(stderr, "usage: library-catalog-host CATALOG EXPECTED_PATHS\n");
        return 2;
    }
    data = host_read_file(argv[1], &bytes);
    expected = fopen(argv[2], "r");
    if (!data || !expected || host_load_catalog_bytes(data, bytes) != CATALOG_LOAD_ADOPTED) {
        fprintf(stderr, "could not adopt fixture catalogue\n");
        return 1;
    }
    seen = calloc(catalog.entry_count, 1);
    if (!seen && catalog.entry_count) return 1;
    while (fgets(line, sizeof(line), expected)) {
        size_t length = strlen(line);
        u32 index;
        if (!length || line[length-1] != '\n') return 1;
        line[--length] = 0;
        index = catalog_find_entry_by_path(line, (u32)length);
        if (index >= catalog.entry_count || seen[index] ||
            strcmp(catalog_entry_path(index), line)) {
            fprintf(stderr, "unexpected lookup: %s\n", line);
            return 1;
        }
        seen[index] = 1;
        count++;
    }
    if (ferror(expected) || count != catalog.entry_count) {
        fprintf(stderr, "catalogue paths: expected %u got %u\n", count, catalog.entry_count);
        return 1;
    }
    printf("launcher adopted %u entries, all paths matched\n", count);
    fclose(expected);
    free(seen);
    free(data);
    return 0;
}
