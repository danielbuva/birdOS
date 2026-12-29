#!/usr/bin/env python3
"""Do START and Linux move the word about the two kernels as forms.blood does?

form_take() of boot.c and clear_unfinished() of bird-unfinished.h run on this computer for every state, name, battery and end
of a start, and have to say what takes() and tells() say. So does the updater's Word.try_whole() for whole_try().

    python3 -B forms.py      needs blood in PATH, and a C compiler
"""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "kernel/rocknix/provision"))
import offline  # noqa: E402
HARNESS = r'''
#include <stdbool.h>
#include <stdint.h>
#include <sys/stat.h>
typedef uint32_t u32; typedef uint8_t u8; typedef uint64_t u64;
#define OK 0
#define BROKEN -1
#define ODD -2
struct start_told { int which; };
static struct { char kernel[256]; } choice;
static bool whole, slow_card, kept;
static u32 word;
static u32 readl(unsigned long at) { (void)at; return word; }
static void writel(u32 value, unsigned long at) { (void)at; word = value; }
static int battery_percent(void) { return kept ? 20 : 19; }
static bool fast_path(char *path) { (void)path; return true; }
#define NAME(n) form_name((n) ? "b" : "a", 1)
static int now;
static u32 the_name(void) { return NAME(now); }
#define form_name() the_name()
NUMBERS
TAKE
#undef form_name
static const int states[] = { 0, 1, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 31, 32, 33, 47, 48, 49, 64, 80, 81 };
static void put(const char *root, const char *name, const void *what, int bytes) {
    char path[600]; snprintf(path, sizeof path, "%s/%s", root, name);
    FILE *f = fopen(path, "w"); if (!f) exit(3); fwrite(what, 1, bytes, f); fclose(f);
}
static void say(void) { printf(" %u/%d", word & 255, word >> 8 == NAME(0) >> 8 ? 0 : word >> 8 == NAME(1) >> 8 ? 1 : 2); }
int main(int argc, char **argv) {
    const char *root = argv[1], *chip = "sys/devices/platform/soc/7000000.rtc/nvmem0/nvmem";
    char path[600]; (void)argc;
    put(root, "proc/cmdline", "quiet bird_release=a x\n", 23);
    for (unsigned i = 0; i < sizeof states / sizeof *states; i++) for (int whose = 0; whose < 3; whose++) {
        u32 before = (whose == 2 ? 0x12345600 : NAME(whose)) | states[i];
        printf("word %d/%d", states[i], whose);
        for (int attempt = 0; attempt < 2; attempt++) for (kept = 0; ; kept = 1) {
            struct start_told from = { attempt };
            word = before; whole = slow_card = false;
            int err = form_take(&from);
            printf(" %d", err ? 3 : whole ? 2 : slow_card ? 1 : 0); say();
            if (kept) break;
        }
        for (int runs = 0; runs < 3; runs++) for (int late = 0; late < 2; late++) for (int ready = 0; ready < 2; ready++) {
            unsigned words[8] = { 0, 0, 0, before, 0, 0, 0x42534601u + late, 0 };
            put(root, chip, words, sizeof words);
            snprintf(path, sizeof path, "%s/proc/device-tree/chosen/bird,boot-form", root);
            if (runs == 2) unlink(path); else put(root, "proc/device-tree/chosen/bird,boot-form", runs ? "whole" : "fast", runs ? 6 : 5);
            if (clear_unfinished(root, ready)) exit(4);
            snprintf(path, sizeof path, "%s/%s", root, chip);
            FILE *f = fopen(path, "r"); if (!f || fread(words, 1, sizeof words, f) != sizeof words) exit(5); fclose(f);
            word = words[3]; say();
        }
        printf("\n");
    }
}
'''


def real():
    boot = (REPO / "kernel/bird-boot/boot.c").read_text()
    take = re.search(r"static int form_take\(.*?\n}\n", boot, re.S)[0]
    numbers = "\n".join(re.findall(r"^#define FORM\w*\s+\S+.*$", (REPO / "kernel/bird-boot/boot.h").read_text(), re.M))
    # Both files name their states alike.
    names = re.findall(r"#define (FORM\w*)", numbers)
    numbers = re.sub(r"\bFORM", "S_FORM", numbers)
    take = re.sub(r"\bFORM", "S_FORM", take)
    assert len(names) > 6
    source = '#include "bird-unfinished.h"\n#include <stdlib.h>\n' + HARNESS.replace("NUMBERS", numbers).replace("TAKE", take)
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        for folder in ("sys/devices/platform/soc/7000000.rtc/nvmem0", "proc/device-tree/chosen", "run/bird", "flash/bird-releases/a"):
            (work / folder).mkdir(parents=True)
        (work / "flash/bird-releases/a/FAST").write_text("x")
        (work / "forms.c").write_text(source)
        subprocess.run(["cc", "-std=gnu11", "-w", "-I", REPO / "tools/system", work / "forms.c", "-o", work / "forms"], check=True)
        return rows(subprocess.run([work / "forms", work], check=True, stdout=subprocess.PIPE, text=True).stdout)


class Chip(offline.Word):
    def __init__(self, word):
        self.word = word

    def access(self, value=None, offset=offline.Word.OFFSET):
        assert offset == self.FORM
        self.word = self.word if value is None else value
        return self.word


def second_try(at):
    """The word that the updater leaves before the second try of build b."""
    state, whose = map(int, at.split("/"))
    names = [offline.form_name("a"), offline.form_name("b"), 0x12345600]
    chip = Chip(names[whose] | state)
    chip.try_whole("b")
    return f" {chip.word & 255}/{names.index(chip.word & ~255)}"


def rows(said):
    return dict(re.findall(r"word (\d+/\d)((?: \S+)+)", said))


def main():
    said = subprocess.run(["blood", "test", "--show-output", "-k", "forms answers"], cwd=HERE, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True).stdout
    model = rows(said)
    code = {at: line + second_try(at) for at, line in real().items()}
    assert len(code) == 66 and model.keys() == code.keys(), said[-2000:]
    odd = [(at, model[at], code[at]) for at in code if model[at].split() != code[at].split()]
    for at, one, other in odd:
        print(f"{at}: the model says {one}, the code {other}")
    print(f"{len(code)} words, {len(odd)} differ")
    return bool(odd)


if __name__ == "__main__":
    raise SystemExit(main())
