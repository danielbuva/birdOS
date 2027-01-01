#!/usr/bin/env python3
"""early-onward.c, the ordinary way from the menu to PID 1 in one program: it still stands for the texts it was written for.

What it does is compared with the scripts themselves in Linux on the emulated board (tools/cloud/check-two-lines.py, the
-onward form). This checks what can be checked without that.
"""
import hashlib
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
ROCK, STOCK = ROOT/"kernel/rocknix", ROOT/"kernel/rocknix/stock-root"
sys.path[:0] = [str(ROCK/"provision"), str(ROCK)]
import onward
import two_lines

# The scripts that the program was last compared with. If this fails, look at what changed in them, change the program
# too if it does that thing, run check-two-lines.py with the -onward form, and write down the new digests.
COMPARED = {
    STOCK/"post-flash.sh": "b8af6d365971d94bf12869e58fe0caa891fb486069395511cce81b17a8f1ee21",
    STOCK/"mount-storage.sh": "0f058b1a67d27cb0a93f011b5584639940780150b59fabcd373e93727bca18aa",
    STOCK/"bird-release-loader.sh": "8880b710de716415f4dd07e3aaf37da9994e26189764cf25027f1368f7b4b750",
    ROCK/"provision/two_lines.py": "7c91a6192e3b2726ed025da974e39cd8544a46995104d88770cf1c2c22c80282",
}
for path, digest in COMPARED.items():
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, f"{path.name} changed: does early-onward.c still do what it says?"

source = (ROOT/"tools/system/early-onward.c").read_text()
builder = (ROCK/"build-stock-root-early-initramfs.sh").read_text()
recipe = (ROOT/"tools/system/early.sh").read_text()
assert '#define FACTS "/' + onward.NAME + '"' in source
scripts = builder + "".join(x.read_text() for x in COMPARED)

# The compiler check reads the recipe without a shell. It must see each
# source separately and use the release check's actual list of inputs.
compilers = runpy.run_path(str(ROOT/"tools/compilers/check.py"))
words, = (line for _, name, line in compilers["commands"]() if name == "bird-onward")
flags, files = compilers["split"](words)
with tempfile.TemporaryDirectory() as folder:
    paths = {"/recipe": ROOT/"tools/system", **compilers["onward_inputs"](Path(folder))}
    header = Path(compilers["mapped"](flags[flags.index("-include") + 1], paths))
    assert '"linux/modules.builtin"' in header.read_text()
    sources = [Path(compilers["mapped"](file, paths)) for file in files]
    assert all(file.is_file() for file in sources)
    assert [file.name for file in sources] == ["early-onward.c", "early-blkid.c", "early-fatseal.c",
                                              "bird-release-verify.c", "bird-hand-over.c"]

guest = runpy.run_path(str(ROOT/"tools/cloud/check-two-lines.py"))
# The ordinary next start can itself repair a dirty bit. Neither that clean bit
# nor a first start that only printed the prompt proves a forced pass.
with tempfile.TemporaryDirectory() as folder:
    card = Path(folder)/"card"
    with card.open("wb") as f:
        f.seek(guest["BOOT_AT"] + 0x41)
        f.write(b"\0")
    prompt = "Repairing filesystem...\n\n"
    result = "fsck.fat 4.2\nWriting changes.\n/dev/mmcblk0p1: 12 files\n"
    fixed = guest["repaired"]
    assert fixed(card, prompt + result)
    assert not fixed(card, prompt)
    assert not fixed(card, result + prompt)
    assert not fixed(card, prompt + result.replace("p1:", "p2:"))
    guest["open_bird"](card, 1)
    assert not fixed(card, prompt + result)

way = guest["took_way"]
answer = "LOG [ 0.123456] bird-init onward="
yes, no = answer+"ordinary\n", answer+"not ordinary, 14\n"
assert way("whole", yes) and way("refused-14-slow", no) and way("old-update", no)
assert not way("refused-13", no) and not way("whole", no) and not way("old-update", yes)
assert set(guest["REFUSAL"]) == {name for name, (_, reason) in guest["CASES"].items() if reason is not None}
for name, step in guest["REFUSAL"].items():
    said_no = f"[ 0.012345] bird-init onward=not ordinary, {step:02}\n"
    assert way(name, said_no) and not way(name, yes) and not way(name, said_no * 2)
    assert not way(name, "reboot: Restarting\n") and not way(name, answer+"not ordinary, 01\n")
for wrong in ("PID1 1\n", yes+no, yes+yes, no+no, yes.rstrip()+"more\n"):
    assert not way("whole", wrong) and not way("refused-14", wrong)

# Each mark in the log is one that the scripts write.
said = re.findall(r'mark\("(?:bird-init|bird-handoff) ((?:step|release|mark)=\w+)"\)', source)
assert len(said) > 15
steps = "load_modules check_disks mount_flash mount_sysroot mount_storage load_splash check_update prepare_sysroot".split()
for mark in said:
    kind, name = mark.split("=")
    assert mark in scripts or kind == "step" and name in steps or kind == "release" and f"bird_release_step {name}" in scripts, mark

# The script's lines for a hand-over that isn't the ordinary one.
rest = (STOCK/"bird-hand-rest.sh").read_text().partition("BIRD_HAND_OVER=$1\n")[2].splitlines()
assert len(rest) == 14
stock = {"/usr/bin/busybox mount --move /" + x + " /sysroot/" + x for x in ("dev", "proc", "sys", "run")} | {"/usr/bin/busybox rm -fr /tmp", "fi"}
for line in rest:
    assert line in stock or line in builder or line.replace("\\", "\\\\").replace('"', '\\"') in builder, line


def archive_files(program, script):
    return {"usr/sbin/bird-onward": [(0o100755, 1, program)], "bird-hand-rest.sh": [(0o100755, 1, script)]}


with tempfile.TemporaryDirectory() as folder:
    work = Path(folder)
    log = work/"watchdog"
    mark = b"schema=bird-early-storage-watchdog-v1\n"
    done = b"capture=complete\n"
    log.write_bytes(mark+b"unfinished\n")
    assert not guest["last_watchdog"](log)
    log.write_bytes(mark+b"first\n"+done+mark+b"last\n"+done+mark+b"unfinished\n")
    assert guest["last_watchdog"](log) == mark+b"last\n"
    log.write_bytes(mark+b"kept\n"+done+mark+bytes(1 << 20)+done)
    assert guest["last_watchdog"](log) == mark+b"kept\n"
    # The damaged-release cases compare all of the ext4 image, beyond its superblock too.
    raw = bytearray(1 << 17)
    raw[1080:1082] = b"\x53\xef"
    start = guest["BOOT_AT"] + guest["BOOT_SIZE"] + 4096
    storage, card = work/"storage", work/"card"
    storage.write_bytes(raw)
    with card.open("wb") as out:
        out.seek(start)
        out.write(raw)
    assert guest["same_storage"](card, storage)
    for offset in (0, 1076, len(raw)-1):
        with card.open("r+b") as out:
            out.seek(start+offset)
            out.write(b"x")
        assert not guest["same_storage"](card, storage)
        with card.open("r+b") as out:
            out.seek(start+offset)
            out.write(b"\0")
    # Only the /init built for this archive looks up the program at boot.
    tools = {key: path for key, cmd in (("CLANG", "clang"), ("LLD", "ld.lld"), ("READELF", "llvm-readelf"))
             if (path := shutil.which(cmd))}
    if sys.platform == "darwin" or len(tools) == 3:
        for enabled in (False, True):
            name = "bird-early-init" + ("-onward" if enabled else "")
            env = os.environ.copy()
            if sys.platform != "darwin":
                env.update(tools)
            for device in ("", "rg35xxsp"):
                subprocess.run(["sh", ROCK/"build-bird-local-binary.sh", "--build", name,
                                "--object", work/"init.o", "--output", work/"init"], check=True,
                               env=dict(env, BIRD_DEVICE=device))
                binary = (work/"init").read_bytes()
                assert (b"/usr/sbin/bird-onward\0" in binary) == enabled and b"/bird-init-shell\0" in binary
                assert b"/brightness\0" in binary and (b"/bl_power\0" in binary) == (device == "")
    else:
        print("skip - the two /init programs need clang, lld and llvm-readelf")
    hand = (STOCK/"bird-hand-rest.sh").read_bytes()
    sample = b"\x7fELF/bird-onward.card\0linux/modules.builtin\0"
    onward.check_second(archive_files(sample, hand))
    for bad in ({}, archive_files(sample, hand+b"extra"), archive_files(b"", hand), archive_files(b"\x7fELF", hand),
                {**archive_files(sample, hand), "bird-hand-rest.sh": [(0o120755, 1, hand)]}):
        try:
            onward.check_second(bad)
        except ValueError:
            continue
        raise AssertionError("took a second archive for another /init")
    texts = []
    for name in ("post-flash.sh", "mount-storage.sh"):
        shutil.copy(STOCK/name, work/name)
        texts.append((work/name).read_bytes())
    first = onward.layout(*texts)
    two_lines.apply(work/"post-flash.sh", work/"mount-storage.sh")
    second = onward.layout(*((work/x).read_bytes() for x in ("post-flash.sh", "mount-storage.sh")))
    assert first != second and all(x.endswith("\t/dev/mmcblk0p6\tMUOS/runtime/ROCKNIX-STORAGE") for x in (first, second))
    for wrong in (("a b", first), ("v9",), ("v9", *[first]*9)):
        try:
            onward.facts(*wrong)
        except ValueError:
            continue
        raise AssertionError(wrong)

    # The program's own reading of that file, on this computer.
    (work/"facts").write_text(onward.facts("v9-test", first, second))
    at, end = source.index("struct layout {"), source.index("#ifdef ONWARD_TEST")
    (work/"know.c").write_text("""#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
typedef unsigned int u32;
typedef unsigned long u64;
static const char *FACTS;
static long content(const char *path, char *to, long most)
{
    int fd = open(path, O_RDONLY);
    long n = read(fd, to, (size_t)most);
    if (n < 0 || n == most)
        return -1;
    to[n] = 0;
    return n;
}
""" + source[at:end] + """
int main(int argc, char **argv)
{
    FACTS = argv[argc - 1];
    layout = layouts;
    if (!know())
        return 1;
    printf("%s\\n%s\\n%s\\n", release, root, named);
    for (; layout < layouts + 8 && layout->hook; layout++)
        printf("%s\\t%s\\t%s\\t%s\\n", layout->hook, layout->storage, layout->device, layout->file);
    return 0;
}
""")
    subprocess.run([shutil.which("clang") or "cc", "-Wall", "-Wextra", "-Werror", work/"know.c", "-o", work/"know"], check=True)
    said = subprocess.run([work/"know", work/"facts"], check=True, capture_output=True, text=True).stdout
    assert said == f"v9-test\n/flash/bird-releases/v9-test\nbird_release=v9-test\n{first}\n{second}\n", said
    whole = (work/"facts").read_bytes()
    for bad in (b"", b"v9-test", b"v9-test\n", b"\n", whole+b"\0", whole+b"\0short", whole[:-1], whole[:-30],
                whole.replace(b"\t", b" ", 1), whole.replace(b"/dev/mmcblk0p6", b""),
                b"v"*90 + whole, b"v9\n" + (first+"\n").encode()*9, b"v9-test\n" + b"a\tb\tc\td\n"*9, b"v9-test\n"*300):
        (work/"facts").write_bytes(bad)
        assert subprocess.run([work/"know", work/"facts"], capture_output=True).returncode == 1, bad[:60]

    # A read may fail after returning what looks like the last byte or directory entry.
    # Feed the real checks a short read and an error, or the same read and EOF.
    (work/"reads.c").write_text("""#include <assert.h>
""" + source[source.index("typedef unsigned int u32;"):source.index("static long call(")] + """
static long file, lookup, end, step;
static long call(long op, long a, long b, long c, long d, long e)
{
    (void)a; (void)d; (void)e;
    switch (op) {
    case SYS_openat: return file;
    case SYS_close: return 0;
    case SYS_newfstatat:
        if (!lookup)
            ((u64 *)c)[2] = FILE;
        return lookup;
    case SYS_read:
        if (step++) return end;
        *(char *)b = 'x';
        return 1;
    case SYS_getdents64:
        if (step++) return end;
        *(unsigned short *)(b + 16) = 24;
        *(char *)(b + 19) = '.';
        return 24;
    default: return -1;
    }
}
""" + source[source.index("static long open("):source.index("static void rest(")] +
        source[source.index("static u32 kind("):source.index("static int put(")] +
        source[source.index("static int empty("):source.index("/* Beside the release check.")] + """
int main(void)
{
    char buf[16];
    file = 5;
    for (end = -5; end <= 0; end += 5) {
        step = 0;
        assert(content("state", buf, sizeof buf) == (end ? -1 : 1));
        step = 0;
        assert(empty(".update") == !end);
    }
    file = lookup = -2;
    assert(!kind("missing", 0) && absent("missing") && empty("missing"));
    lookup = 0;
    assert(!absent("link") && !empty("link"));
    file = lookup = -5;
    assert(kind("error", 0) && kind("error", 0) != FILE && !absent("error") && !empty("error"));
    return 0;
}
""")
    subprocess.run([shutil.which("clang") or "cc", "-O2", "-Wall", "-Wextra", "-Werror",
                    work/"reads.c", "-o", work/"reads"], check=True)
    subprocess.run([work/"reads"], check=True)
    if not shutil.which("aarch64-linux-gnu-gcc"):
        print("skip - early-onward.c was not compiled: no aarch64-linux-gnu-gcc")
        raise SystemExit
    # As early.sh compiles it, without its paths.
    lines = re.search(r'(?m)^if \[ "\$early_onward" = 1 \]; then\n(.*?)^fi\n', recipe, re.S)[1]
    header = subprocess.run([sys.executable, "-B", ROOT/"tools/system/card.py", "--input-header"], check=True, capture_output=True, text=True)
    (work/"root/usr/sbin").mkdir(parents=True)
    flags = lines.replace("/recipe/", f"{ROOT}/tools/system/").replace("/bird/", f"{STOCK}/")
    assert flags.count("-DBIRD_ONWARD ") == 1
    for reads, held in (("0", False), ("0", True), ("1", False), ("1", True)):
        build = flags.replace("-DBIRD_ONWARD ", "-DBIRD_ONWARD -DBIRD_CLICK_DEVICE=1 ") if held else flags
        subprocess.run(["bash", "-euc", build], check=True, cwd=work/"root",
                       env=dict(os.environ, early_seal_reads=reads, CROSS_COMPILE="aarch64-linux-gnu-", ONWARD_INPUTS=header.stdout.rstrip("\n")))
        program = (work/"root/usr/sbin/bird-onward").read_bytes()
        onward.check_second(archive_files(program, (work/"root/bird-hand-rest.sh").read_bytes()))
        assert b"/bird-onward.card" in program and b"linux/modules.builtin" in program and len(program) < 40000
        assert b"bird-init onward=ordinary" not in program
        assert (work/"root/bird-hand-rest.sh").read_bytes() == (STOCK/"bird-hand-rest.sh").read_bytes()
print("ok - the one program stands for the scripts of today")
