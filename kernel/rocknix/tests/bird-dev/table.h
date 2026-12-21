/* Test records for test-bird-dev.py: /dev/null stands in for a device node. */
#define DEV_TABLE_COUNT 2
static const struct dev_record dev_table[DEV_TABLE_COUNT] = {
    { "c1:3", "/devices/virtual/mem/null", "null",
      "S:input/by-path/platform-test-event\nE:ID_INPUT=1\nG:seat\nG:power-switch\nQ:seat\nV:1\n",
      "seat\npower-switch\n", "input/by-path/platform-test-event\n" },
    { "+sound:card0", "/devices/platform/soc/5096000.codec/sound/card0", "",
      "E:SOUND_INITIALIZED=1\nV:1\n", "", "" },
};
