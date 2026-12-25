#!/usr/bin/env python3
"""RetroArch finds its pads, keys and mice from bird-dev's records.

Compiles tools/system/bird-udev.h against a small stand-in for libudev, with records and
device nodes in a folder. The order must be libudev's, by path in /sys, because it decides
which pad is player one. A whole RetroArch is compared by tools/system/check-input.py.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
header = (ROOT / "tools/system/bird-udev.h").read_text()
patch = (ROOT / "tools/system/bird-lean.patch").read_text()
added = [l for l in patch.splitlines() if l.startswith("+") and not l.startswith("+++")]
assert not any("udev_enumerate_" in l for l in added)
assert sum(l.startswith("-") and "udev_enumerate_scan_devices" in l for l in patch.splitlines()) == 4

LIBUDEV = """
#pragma once
#include <sys/types.h>
struct udev;
struct udev_device;
struct udev_device *udev_device_new_from_devnum(struct udev *, char, dev_t);
struct udev_device *udev_device_unref(struct udev_device *);
const char *udev_device_get_syspath(struct udev_device *);
"""
TEST = r"""
#include <assert.h>
#include <stdbool.h>
#include "libudev.h"
#include <sys/stat.h>
static int node(const char *path, struct stat *st);
#include "bird-udev.h"

/* event number, its path in /sys */
struct udev_device { unsigned event; const char *syspath; };
static struct udev_device devices[] = {
   {0,  "/sys/devices/platform/gpio-keys-volume/input/input0/event0"},
   {2,  "/sys/devices/platform/soc/5200000.usb/usb2/input/input9/event2"},
   {3,  "/sys/devices/platform/rocknix-singleadc-joypad/input/input3/event3"},
   {10, "/sys/devices/platform/soc/5200000.usb/usb1/input/input11/event10"},
   {11, "/sys/devices/virtual/misc/uhid/input/input12/event11"},
};
static int open_devices;

static int node(const char *path, struct stat *st)
{
   unsigned n;
   memset(st, 0, sizeof(*st));
   assert(sscanf(strrchr(path, '/'), "/event%u", &n) == 1);
   st->st_rdev = makedev(13, 64 + n);
   return access(path, F_OK);
}

struct udev_device *udev_device_new_from_devnum(struct udev *u, char type, dev_t number)
{
   assert(type == 'c' && major(number) == 13);
   for (unsigned i = 0; i < sizeof(devices) / sizeof(*devices); i++)
      if (devices[i].event == minor(number) - 64)
         return open_devices++, &devices[i];
   return NULL;      /* gone since the folder was read */
}
struct udev_device *udev_device_unref(struct udev_device *d) { open_devices--; return NULL; }
const char *udev_device_get_syspath(struct udev_device *d) { return d->syspath; }

static void expect(const char *property, const char *events)
{
   struct udev_device *found[BIRD_UDEV_MOST];
   char seen[64] = "";
   unsigned count = bird_udev_find(NULL, property, found);
   for (unsigned i = 0; i < count; i++)
   {
      snprintf(seen + strlen(seen), sizeof(seen) - strlen(seen), "%u ", found[i]->event);
      udev_device_unref(found[i]);
   }
   if (strcmp(seen, events)) { printf("%s: %s, not %s\n", property ? property : "all", seen, events); exit(1); }
   assert(!open_devices);
}

int main(void)
{
   expect("ID_INPUT_JOYSTICK", "3 10 2 11 ");   /* the built-in pad first */
   expect("ID_INPUT_KEY", "0 ");                /* neither ..._KEYBOARD=1 nor ..._KEY=0 */
   expect("ID_INPUT_KEYBOARD", "2 ");
   expect("ID_INPUT_MOUSE", "");
   expect(NULL, "0 3 10 2 11 ");
   return 0;
}
"""
RECORDS = {
    64: "S:input/by-path/platform-gpio-keys-volume-event\nE:ID_INPUT=1\nE:ID_INPUT_KEY=1\nV:1\n",
    66: "E:ID_INPUT_JOYSTICK=1\nE:ID_INPUT_KEYBOARD=1\nV:1\n",
    67: "E:ID_INPUT=1\nE:ID_INPUT_JOYSTICK=1\n",
    74: "E:ID_INPUT_KEY=0\nE:ID_INPUT_JOYSTICK=1\n",
    75: "I:1\nE:ID_INPUT_JOYSTICK=1\nE:ID_INPUT_MOUSE=10\n",
    76: "E:ID_INPUT_JOYSTICK=1\n",     # event12 has a record but no device any more
    0: "E:ID_INPUT_JOYSTICK=1\n",      # js0
}
cc = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "nodes").mkdir()
    (tmp / "records").mkdir()
    for name in ("event11", "event0", "event12", "event2", "event10", "event3", "event4", "js0", "mice"):
        (tmp / "nodes" / name).touch()
    for number, text in RECORDS.items():
        (tmp / "records" / f"c13:{number}").write_text(text)
    for old, new in ((' "/run/udev/data/c%u:%u"', f' "{tmp}/records/c%u:%u"'), ('"/dev/input"', f'"{tmp}/nodes"'),
                     ('"/dev/input/%s"', f'"{tmp}/nodes/%s"'), ("stat(path, &st)", "node(path, &st)"),
                     ("char path[64], line[64]", "char path[4096], line[64]"), ("sizeof(entry->d_name) + 16", "4096"),
                     ("#include <libudev.h>", "")):
        assert header.count(old) == 1, old
        header = header.replace(old, new)
    (tmp / "bird-udev.h").write_text(header)
    (tmp / "libudev.h").write_text(LIBUDEV)
    (tmp / "test.c").write_text(TEST)
    if subprocess.run([cc, "-E", "-include", "sys/sysmacros.h", "-x", "c", "/dev/null"], capture_output=True).returncode:
        print("SKIP: no Linux headers")
        raise SystemExit(77)
    subprocess.run([cc, "-D_GNU_SOURCE", "-O1", "-Wall", "-Werror", "-fsanitize=address,undefined", "-o", tmp / "test", tmp / "test.c"], check=True)
    subprocess.run([tmp / "test"], check=True)
print("PASS devices by their records, in libudev's order")
