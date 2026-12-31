#!/usr/bin/env python3
"""Host-only About snapshot and native pixels, with invented device facts."""
from pathlib import Path
import argparse
import os
import subprocess
import sys
import tempfile
from host_requirements import kit_requirement
from host_wait import process_read, process_wait

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps/kit"))
import try_app

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("--shots", type=Path)
ap.add_argument("--first-frame-delay-ms", type=int, default=0, choices=(0, 300),
                help="test fixture only: demonstrate a delayed first draw")
args = ap.parse_args()
with tempfile.TemporaryDirectory(prefix="bird-about-") as tmp:
    folder = Path(tmp)
    card = folder / "fixture"
    def put(path, value):
        p = card / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(value.encode() if isinstance(value, str) else value)

    for path, value in {
        "proc/device-tree/model": b"Anbernic RG34XX-SP\0",
        "proc/device-tree/serial-number": b"SAMPLE-001\0",
        "usr/lib/os-release": "VERSION_ID=0.1.0\n",
        "proc/sys/kernel/osrelease": "7.0.0-example\n",
        "proc/meminfo": "MemTotal: 987654 kB\n",
        "proc/zoneinfo": "  low 100\n  high 200\n",
        "proc/uptime": "90061.25 0.0\n",
        "sys/class/power_supply/battery/capacity": "72\n",
        "sys/class/power_supply/battery/charge_full": "3000\n",
        "sys/class/power_supply/battery/charge_full_design": "3300\n",
        "sys/class/power_supply/battery/temp": "263\n",
        "sample-ip": "192.0.2.18\n",
        "sys/class/net/wlan0/address": "02:00:00:00:00:18\n",
        "sys/class/bluetooth/hci0/address": "02:00:00:00:00:19\n",
        "proc/self/mountinfo": "1 0 179:1 / /run/bird-data rw - vfat /dev/mmcblk0p1 rw\n2 0 179:9 / /run/bird/second/card0 rw - vfat /dev/mmcblk1p1 rw\n",
    }.items():
        put(path, value)
    for disk, host, sectors, minor in [("mmcblk0", "4020000", 62500000, 1), ("mmcblk1", "4022000", 125000000, 9)]:
        target = f"sys/devices/{host}.mmc/{disk}"
        put(target + "/size", str(sectors))
        cls = card / "sys/class/block" / disk
        cls.parent.mkdir(parents=True, exist_ok=True)
        cls.symlink_to(card / target)
        dev = card / "sys/dev/block" / f"179:{minor}"
        dev.parent.mkdir(parents=True, exist_ok=True)
        dev.symlink_to(card / target)
    notices = folder / "notices"
    notices.mkdir()
    (notices / "Example.txt").write_text("Original fictional notice for this interface test.\n")
    source = folder / "test.c"
    source.write_text(r'''
#define main licenses_main
#include "bird-licenses.c"
#undef main
#include <assert.h>
static bool free_fixture(const char *root,const char *place,unsigned maj,unsigned min,uint64_t *bytes)
{
    assert(*root && maj==179);
    assert((min==1 && !strcmp(place,"/run/bird-data")) ||
           (min==9 && !strcmp(place,"/run/bird/second/card0")));
    *bytes=(min==1 ? 12ull : 24ull)<<30;
    return true;
}
static const char *fact(struct about_snapshot *s,const char *key)
{
    for (int i=0;i<s->count;i++) if (!strcmp(s->facts[i].key,key)) return s->facts[i].value;
    return NULL;
}
static void shown(void)
{
    fputs("frame\n",stderr);
    fflush(stderr);
}
int main(int argc,char **argv)
{
    assert(argc==3); struct about_rows a={0};
    about_collect(&a.snapshot,argv[1],free_fixture);
    assert(a.snapshot.count==20);
    assert(!strcmp(fact(&a.snapshot,"MODEL"),"Anbernic RG34XX-SP"));
    assert(fact(&a.snapshot,"PROCESSOR") && fact(&a.snapshot,"GRAPHICS") && fact(&a.snapshot,"SCREEN SIZE"));
    {   /* A handheld without a serial number has no line for one. */
        char serial[512];
        snprintf(serial,sizeof(serial),"%s/proc/device-tree/serial-number",argv[1]);
        FILE *f=fopen(serial,"w"); assert(f); fputc(0,f); fclose(f);
        struct about_snapshot without={0};
        about_collect(&without,argv[1],free_fixture);
        assert(without.count==19 && !fact(&without,"SERIAL NUMBER"));
        f=fopen(serial,"w"); assert(f); fwrite("SAMPLE-001",1,11,f); fclose(f);
    }
    assert(!strcmp(fact(&a.snapshot,"TF SLOT 1 DATA FREE"),"12.0 GiB"));
    assert(!strcmp(fact(&a.snapshot,"TF SLOT 2 DATA FREE"),"24.0 GiB"));
    assert(!strcmp(fact(&a.snapshot,"BATTERY HEALTH"),"90%"));
    assert(!strcmp(fact(&a.snapshot,"UPTIME"),"1d 01:01:01"));
    assert(!fact(&a.snapshot,"BUILD DATE"));
    struct about_snapshot missing={0};
    about_collect(&missing,"/nonexistent-bird-about-test-fixture",free_fixture);
    assert(missing.count==0);
    assert(kit_open(0)); about_prepare(&a);
    for (int row=0;row<a.count;row++) {
        const char *name=about_label(&a,row), *value=about_value(&a,row);
        assert(kit_text_width(name,2)+(value?kit_text_width(value,2)+12:0)<=596);
    }
    kit_on_show(shown);
    if (getenv("BIRD_ABOUT_TEST_DELAY")) usleep(300000);
    about_screen(argv[1],argv[2],free_fixture);
    kit_close();
    return 0;
}
''')
    cc = os.environ.get("CC", "cc")
    binary = folder / "about"
    missing = kit_requirement(cc)
    if missing:
        print(f"skip - app kit {missing}")
    else:
        subprocess.run([cc,"-std=gnu11","-Wall","-Wextra","-Werror","-I",str(ROOT/"apps/kit"),
                        "-I",str(ROOT/"launcher"),"-I",str(ROOT/"tools/system"),"-o",str(binary),str(source),
                        str(ROOT/"apps/kit/bird-kit.c"),str(ROOT/"apps/kit/qrcodegen.c"),"-lm","-ldl","-lpthread"],check=True)
    words = folder / "words"
    subprocess.run([sys.executable,ROOT/"generate-launcher-menu.py","--languages",words],check=True)
    catalog=folder/"made-up.h"
    subprocess.run([sys.executable, ROOT/"kernel/rocknix/tests/made-up-library.py",catalog,folder/"same.catalog"],check=True)
    menu=folder/"menu"
    subprocess.run([os.environ.get("CC","clang"),"-std=c11","-O1","-Wall","-Wextra","-Werror","-Wno-unused-function","-Wno-unused-variable",
                    f'-DBIRD_CATALOG_HEADER="{catalog}"',f'-DBIRD_TEST_LANGUAGES="{words}"',
                    ROOT/"kernel/rocknix/tests/about-menu-host.c","-o",menu],check=True)
    if args.shots: args.shots.mkdir(parents=True,exist_ok=True)
    subprocess.run([menu],check=True,env={**os.environ,**({"BIRD_SHOTS":str(args.shots.resolve())} if args.shots else {})})
    glyphs={chr(int(line.split()[0][2:],16)) for line in (ROOT/"launcher/menu-text/glyphs.txt").read_text().splitlines() if line.startswith("U+")}
    keys={"ABOUT","MODEL","PROCESSOR","GRAPHICS","SCREEN SIZE","VERSION","KERNEL VERSION","MEMORY","RAM RESERVE",
          "TF SLOT 1","TF SLOT 2","TF SLOT 1 DATA FREE","TF SLOT 2 DATA FREE","BATTERY LEVEL","BATTERY HEALTH",
          "BATTERY TEMPERATURE","WI-FI IP ADDRESS","WI-FI MAC ADDRESS","BLUETOOTH ADDRESS","SERIAL NUMBER","UPTIME","Good","Hot","Cold","Dead"}
    for lang in ("en","de","es","fr","it","ja","ko","pt","ru","zh"):
        if lang!="en":
            translations=dict(line.split("\t",1) for line in (ROOT/f"launcher/screen-text/{lang}.tsv").read_text().splitlines()
                              if line and not line.startswith("#"))
            assert keys<=translations.keys()
            assert all(c in glyphs for k in keys for c in translations[k] if ord(c)>=0x3000), lang
        if missing:
            continue
        env = {"KIT_WORDS":str(words),"KIT_LANGUAGE":"" if lang=="en" else lang,
               "KIT_LOOK":str(folder/"no-look"), "KIT_LAYOUT":str(folder/"layout"),
               "KIT_LAYOUT_STYLE":str(folder/"style"), "KIT_CONTROLS":str(folder/"controls")}
        if args.first_frame_delay_ms:
            env["BIRD_ABOUT_TEST_DELAY"] = "1"
        app = try_app.App([str(binary),str(card),str(notices)],env=env,stderr=subprocess.PIPE)
        def frame(what, button=None):
            if button:
                app.press(button,settle=0)
            line = process_read(app.process,app.process.stderr.readline,
                                f"{lang}: {what} complete frame",seconds=10)
            assert line==b"frame\n" and app.process.poll() is None,(lang,what,line)
            return app.pixels()
        first = frame("About")
        assert first != bytes(try_app.W*try_app.H*4), lang
        if args.shots:
            args.shots.mkdir(parents=True,exist_ok=True)
            app.shot(args.shots / f"{lang}-about.png")
        before = frame("bottom","up") # wraps to final licenses
        if args.shots: app.shot(args.shots / f"{lang}-bottom.png")
        assert before != first
        assert frame("licenses","a") != before
        frame("license notice","a")
        frame("licenses return","b")
        assert frame("About return","b")==before, lang
        assert frame("top","down")==first, lang
        app.press("b",settle=0)
        assert process_wait(app.process,f"{lang}: Back",seconds=10)==0,lang
        assert app.end()==0,lang
    if not missing:
        print("PASS: ten native About/scroll/license round trips with original fixture")
