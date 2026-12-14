// Build host only. Resolve the pinned core's own preprocessor conditions,
// including network link settings, before comparing translated tables.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <libretro_core_options.h>

#ifdef CHECK_TABLES
#include "bird-options.h"
#endif

static bool same(const char *a, const char *b)
{
    return a == b || (a && b && !strcmp(a, b));
}

static void field(const char *path, const char *a, const char *b)
{
    if (same(a, b)) return;
#ifdef CHECK_TABLES
    fprintf(stderr, "Core translation mismatch at %s\n", path);
    exit(1);
#else
    printf("      %s = ", path);
    if (!b) puts("NULL;");
    else {
        putchar('"');
        for (const unsigned char *p = (const unsigned char *)b; *p; ++p)
            printf("\\%03o", *p);
        puts("\";");
    }
#endif
}

static void compare(retro_core_options_v2 *base, retro_core_options_v2 *local)
{
    char path[96];
#define FIELD(table, member) do { \
    snprintf(path, sizeof(path), #table "[%u]." #member, i); \
    field(path, a.member, b.member); \
} while (0)
    for (unsigned i = 0; ; i++) {
        const retro_core_option_v2_category &a = base->categories[i], &b = local->categories[i];
        if (!same(a.key, b.key)) {
            fprintf(stderr, "Mismatched category at %u\n", i);
            exit(1);
        }
        if (!a.key) break;
        FIELD(cats, desc);
        FIELD(cats, info);
    }
    for (unsigned i = 0; ; i++) {
        const retro_core_option_v2_definition &a = base->definitions[i], &b = local->definitions[i];
        // Some Nestopia translations predate split overscan controls.
        // Preserve the original order and terminator of each table.
        if (!b.key) {
            if (a.key) {
#ifdef CHECK_TABLES
                exit(1);
#else
                printf("      memset(defs + %u, 0, sizeof(defs) - %u * sizeof(*defs));\n", i, i);
#endif
            }
            break;
        }
        if (!a.key) {
            fprintf(stderr, "Longer translation at %u requires review\n", i);
            exit(1);
        }
        FIELD(defs, key);
        FIELD(defs, desc);
        FIELD(defs, desc_categorized);
        FIELD(defs, info);
        FIELD(defs, info_categorized);
        FIELD(defs, category_key);
        FIELD(defs, default_value);
        for (unsigned j = 0; j < RETRO_NUM_CORE_OPTION_VALUES_MAX; j++) {
            snprintf(path, sizeof(path), "defs[%u].values[%u].value", i, j);
            field(path, a.values[j].value, b.values[j].value);
            snprintf(path, sizeof(path), "defs[%u].values[%u].label", i, j);
            field(path, a.values[j].label, b.values[j].label);
        }
    }
#undef FIELD
}

int main()
{
#ifdef CHECK_TABLES
    // Exercise changes and return to each language. Keep all previous
    // pointers valid as long as the original static tables would live.
    retro_core_options_v2 *seen[RETRO_LANGUAGE_LAST];
    for (unsigned i = 0; i < RETRO_LANGUAGE_LAST; i++)
        seen[i] = bird_options(i);
    for (unsigned i = RETRO_LANGUAGE_LAST; i--;) {
        if (seen[i] != bird_options(i) || !!seen[i] != !!options_intl[i]) return 1;
        if (seen[i]) compare(seen[i], options_intl[i]);
    }
#else
    // Nestopia's older translated layouts share the same differences
    // from English. Emit them only once, in the common constructor.
#ifdef BIRD_LEGACY_OPTIONS
    retro_core_options_v2 *seed = options_intl[1];
#else
    retro_core_options_v2 *seed = &options_us;
#endif
    if (!seed) return 1;
#ifdef BIRD_C_OPTIONS
    // C cores lack C++ local static initialization. Share glibc's
    // one-time guard and keep each translation stable after publication.
    puts("#include <pthread.h>");
    for (unsigned i = 1; i < RETRO_LANGUAGE_LAST; ++i) {
        if (!options_intl[i]) continue;
        printf(R"(
static struct retro_core_options_v2 bird_table_%u;
static void bird_init_%u(void)
{
    static struct retro_core_option_v2_definition defs[sizeof(option_defs_us)/sizeof(*option_defs_us)];
    static struct retro_core_option_v2_category cats[sizeof(option_cats_us)/sizeof(*option_cats_us)];
    memcpy(cats, option_cats_us, sizeof(cats));
    memcpy(defs, option_defs_us, sizeof(defs));
)", i, i);
        compare(seed, options_intl[i]);
        printf("    bird_table_%u.categories = cats;\n    bird_table_%u.definitions = defs;\n}\n", i, i);
    }
    puts(R"(static struct retro_core_options_v2 *bird_options(unsigned language)
{
   if (language == RETRO_LANGUAGE_ENGLISH) return &options_us;
   switch (language) {)");
    for (unsigned i = 1; i < RETRO_LANGUAGE_LAST; ++i) {
        if (!options_intl[i]) continue;
        printf("   case %u: {\n      static pthread_once_t once = PTHREAD_ONCE_INIT;\n"
               "      pthread_once(&once, bird_init_%u);\n      return &bird_table_%u;\n   }\n", i, i, i);
    }
    puts("   default: return NULL;\n   }\n}");
#else
    puts(R"(
struct bird_translation
{
   retro_core_option_v2_definition defs[sizeof(option_defs_us)/sizeof(*option_defs_us)];
   retro_core_option_v2_category cats[sizeof(option_cats_us)/sizeof(*option_cats_us)];
   retro_core_options_v2 options;
   bird_translation()
   {
      memcpy(cats, option_cats_us, sizeof(cats));
      memcpy(defs, option_defs_us, sizeof(defs));
)");
    compare(&options_us, seed);
    puts(R"(      options.categories = cats;
      options.definitions = defs;
   }
};

static retro_core_options_v2 *bird_options(unsigned language)
{
   if (language == RETRO_LANGUAGE_ENGLISH) return &options_us;
   switch (language)
   {)");
    for (unsigned i = 1; i < RETRO_LANGUAGE_LAST; ++i) {
        if (!options_intl[i]) continue;
        printf("   case %u: {\n", i);
        puts("      struct translation : bird_translation { translation() {");
        compare(seed, options_intl[i]);
        puts("      } };\n      static translation local;\n      return &local.options;\n   }");
    }
    puts("   default: return NULL;\n   }\n}");
#endif
#endif
}
