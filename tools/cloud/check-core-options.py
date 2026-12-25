#!/usr/bin/env python3
"""A core option nobody chose stays out of the card's file, so a later build's default counts.

  check-core-options.py TREE

TREE: RetroArch's source with our patches. Its own option code is compiled for this computer and
plays through what a card lives: a first game, a change, a build with another default."""
import pathlib, subprocess, sys, tempfile

tree = pathlib.Path(sys.argv[1]).resolve()
common = tree / "libretro-common"
SOURCES = ["core_option_manager.c"] + ["libretro-common/" + name for name in (
    "file/config_file.c", "file/file_path.c", "file/file_path_io.c", "lists/string_list.c", "lists/nested_list.c",
    "string/stdstring.c", "compat/compat_strl.c", "compat/compat_posix_string.c", "compat/fopen_utf8.c",
    "encodings/encoding_utf.c", "streams/file_stream.c", "vfs/vfs_implementation.c", "time/rtime.c")]
HARNESS = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "core_option_manager.h"
#include <file/config_file.h>
/* play FILE FIRST DEFAULT [KEY=VALUE]: one game of a core with the options "size" and "sound", whose
 * default for size is DEFAULT. FILE is the core's file, FIRST what a first start reads. Prints what
 * the game got. */
int main(int argc, char **argv)
{
   struct retro_core_option_v2_definition defs[] = {
      { "size", "Size", NULL, NULL, NULL, NULL, { {"1"}, {"2"}, {"3"}, {NULL} }, argv[3] },
      { "sound", "Sound", NULL, NULL, NULL, NULL, { {"on"}, {"off"}, {NULL} }, "on" },
      { NULL } };
   struct retro_core_options_v2 all = { NULL, defs };
   FILE *there = fopen(argv[1], "r");
   core_option_manager_t *opt = core_option_manager_new(argv[1], there ? "" : argv[2], &all, false);
   size_t i, k;
   if (there) fclose(there);
   for (i = 0; i < opt->size; i++)
      printf("%s=%s ", opt->opts[i].key, opt->opts[i].vals->elems[opt->opts[i].index].data);
   if (argc > 4)
      for (i = 0; i < opt->size; i++)
         for (k = 0; k < opt->opts[i].vals->size; k++)
         {
            char both[64];
            snprintf(both, sizeof(both), "%s=%s", opt->opts[i].key, opt->opts[i].vals->elems[k].data);
            if (!strcmp(both, argv[4])) core_option_manager_set_val(opt, i, k, false);
         }
   core_option_manager_flush(opt, opt->conf); /* as runloop_deinit_core_options does */
   config_file_write(opt->conf, opt->conf_path, true);
   core_option_manager_free(opt);
   return 0;
}
"""
STUBS = "const char *msg_hash_to_str(int m) { (void)m; return \"\"; }\n" + "".join(
    f"void RARCH_{level}(const char *f, ...) {{ (void)f; }}\n" for level in ("LOG", "WARN", "ERR", "DBG"))

failed = 0
with tempfile.TemporaryDirectory() as folder:
    work = pathlib.Path(folder)
    (work / "play.c").write_text(HARNESS)
    (work / "stubs.c").write_text(STUBS)
    subprocess.run(["cc", "-g", "-fsanitize=address,undefined", "-w", "-DRARCH_INTERNAL",
                    f"-I{tree}", f"-I{common}/include", "-o", work / "play", work / "play.c", work / "stubs.c",
                    *(tree / name for name in SOURCES), "-lm"], check=True)

    def story(name, first, *games):
        """games: (default for size, a change or None, what the game must get, what the file must hold after)"""
        global failed
        card, seed = work / "core.opt", work / "first.cfg"
        card.unlink(missing_ok=True)
        seed.write_text(first)
        for default, change, got, held in games:
            out = subprocess.run([work / "play", card, seed, default, *([change] if change else [])],
                                 check=True, capture_output=True, text=True).stdout.strip()
            text = "".join(card.read_text().replace(" ", "").replace('"', "").split("\n")) if card.exists() else None
            if (out, text) != (got, held):
                failed += 1
                print(f"FAIL {name}: the game got {out!r}, the file holds {text!r}, not {got!r} and {held!r}")
                return
        print("ok  ", name)

    story("a later default arrives", "", ("1", None, "size=1 sound=on", None), ("2", None, "size=2 sound=on", None))
    story("a choice stays through a later default", "", ("1", "size=3", "size=1 sound=on", "size=3"),
          ("2", None, "size=3 sound=on", "size=3"))
    story("a choice taken back stays taken back", "", ("1", "size=3", "size=1 sound=on", "size=3"),
          ("1", "size=1", "size=3 sound=on", "size=1"), ("2", None, "size=1 sound=on", "size=1"))
    story("the values of a first start stay", "size = 2\n", ("1", None, "size=2 sound=on", "size=2"),
          ("3", None, "size=2 sound=on", "size=2"))
    story("a first start's value set to the default stays", "size = 2\n", ("1", "size=1", "size=2 sound=on", "size=1"),
          ("1", None, "size=1 sound=on", "size=1"))
sys.exit(1 if failed else 0)
