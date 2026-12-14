#!/bin/sh
# Exercise the table transform without the optional source archives.
set -eu
cd "$(dirname "$0")/../../.."
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cat >"$work/libretro_core_options.h" <<'HEADER'
#define RETRO_NUM_CORE_OPTION_VALUES_MAX 2
#define RETRO_LANGUAGE_LAST 4
#define RETRO_LANGUAGE_ENGLISH 0
struct retro_core_option_v2_category { const char *key, *desc, *info; };
struct choice { const char *value, *label; };
struct retro_core_option_v2_definition {
    const char *key, *desc, *desc_categorized, *info, *info_categorized, *category_key;
    choice values[RETRO_NUM_CORE_OPTION_VALUES_MAX];
    const char *default_value;
};
struct retro_core_options_v2 {
    retro_core_option_v2_category *categories;
    retro_core_option_v2_definition *definitions;
};
retro_core_option_v2_category option_cats_us[] = {{"video", "Display", 0}, {}};
retro_core_option_v2_category cats[] = {{"video", "Écran", ""}, {}};
retro_core_option_v2_definition option_defs_us[] = {{"x"}, {"y"}, {}};
retro_core_option_v2_definition first[] = {
    {"old", "Écran", "", 0, 0, "video", {{"0", "Off"}}, "0"}, {}
};
retro_core_option_v2_definition other[] = {
    {"old", "Ecran", 0, "\"\\", "", 0, {{"1", "On"}}, "1"}, {}
};
retro_core_options_v2 options_us = {option_cats_us, option_defs_us};
retro_core_options_v2 one = {cats, first}, two = {option_cats_us, other};
retro_core_options_v2 *options_intl[] = {&options_us, &one, &two, 0};
HEADER
for mode in -DBIRD_LEGACY_OPTIONS -UBIRD_LEGACY_OPTIONS; do
    compile() {
        c++ -std=c++11 -I"$work" "$mode" "$@" tools/system/core-options.cpp -o "$work/options"
    }
    compile
    "$work/options" >"$work/bird-options.h"
    compile -DCHECK_TABLES
    "$work/options"
    # The checker must distinguish a missing language from a fallback.
    sed 's/case 2: {/case 3: {/' "$work/bird-options.h" >"$work/changed"
    mv "$work/changed" "$work/bird-options.h"
    compile -DCHECK_TABLES
    if "$work/options"; then exit 1; fi
done
