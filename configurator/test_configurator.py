#!/usr/bin/env python3
"""Host tests for the birdOS release configurator catalog and pack builder."""

import importlib.util
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
spec = importlib.util.spec_from_file_location("build_catalog", HERE / "build-catalog.py")
bc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bc)


class Catalog(unittest.TestCase):
    def setUp(self):
        self.model = bc.build_model()
        self.by_id = {o["id"]: o for o in self.model["options"]}

    def test_generated_catalog_is_current(self):
        r = subprocess.run([sys.executable, str(HERE / "build-catalog.py"), "--check"])
        self.assertEqual(r.returncode, 0)

    def test_portmaster_pack_cannot_fall_back_to_system_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = pathlib.Path(tmp) / "out"
            result = subprocess.run([sys.executable, str(HERE / "build-packs.py"),
                                     "--out", str(out), "--system-root", tmp,
                                     "--release", "fixture", "--only", "portmaster-runtime"],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("requires --portmaster-archive", result.stderr)
            self.assertFalse((out / "packs-manifest.json").exists())

    def test_every_dispatched_folder_has_an_option(self):
        folders = {o.get("folder") for o in self.model["options"]}
        self.assertEqual(set(bc.dispatcher_tuples()) - folders, set())

    def test_dispatcher_launcher_and_indexer_agree_on_folders(self):
        # A folder the dispatcher runs but the launcher or the on-device
        # indexer doesn't know would never show up in the menu.
        dispatched = set(bc.dispatcher_tuples())
        self.assertEqual(set(bc.display_names()), dispatched)
        index = ROOT / "bird-library-index.py"
        text = index.read_text()
        block = text[text.index("ROM_ALIASES"):text.index("MEDIA_ALIASES")]
        import re
        self.assertEqual(set(re.findall(r'^    "([^"]+)":', block, re.M)), dispatched)

    def test_untested_and_noted_systems_are_dispatched(self):
        dispatched = set(bc.dispatcher_tuples())
        self.assertLessEqual(bc.UNTESTED | set(bc.NOTES) | set(bc.BIOS) | bc.COMPUTERS, dispatched)
        for folder in bc.UNTESTED:
            self.assertEqual(self.by_id["sys-" + folder.lower()]["status"], "untested")

    def test_portmaster_needs_wifi(self):
        self.assertIn("wifi", self.by_id["portmaster"]["requires"])

    def test_presets_are_closed_under_requires_and_nested(self):
        sets = {}
        for p in self.model["presets"]:
            s = set(p["options"])
            for oid in s:
                self.assertTrue(set(self.by_id[oid]["requires"]) <= s, (p["id"], oid))
                self.assertIn(self.by_id[oid]["status"], bc.SELECTABLE)
            sets[p["id"]] = s
        order = ["ultra-minimal", "minimal", "standard", "full"]
        for a, b in zip(order, order[1:]):
            self.assertTrue(sets[a] < sets[b], (a, b))

    def test_hdmi_is_a_dtb_choice_left_out_of_small_presets(self):
        self.assertEqual(self.by_id["hdmi"]["dtb"], "hdmi-on")
        # Delivered as a tiny DTB pack so it can be added to a card later.
        self.assertEqual(self.by_id["hdmi"]["packs"], ["dtb-hdmi-on"])
        presets = {p["id"]: p["options"] for p in self.model["presets"]}
        for small in ("ultra-minimal", "minimal", "standard"):
            self.assertNotIn("hdmi", presets[small])
        self.assertIn("hdmi", presets["full"])

    @unittest.skipUnless(shutil.which("node"), "Node.js needed for the page download test")
    def test_page_downloads_complete_matching_pack_sets(self):
        # Exercise the page script up to UI startup, supplying just the DOM
        # and fetch calls used by the download. Read the actual generated zip.
        page = (ROOT / "site/index.html").read_text()
        script = page.split("<script>")[-1].split("  initBackground();")[0]
        harness = """
const assert = require('node:assert/strict');
const crypto = require('node:crypto').webcrypto;
const window = {}, location = {href: 'https://example.test/'};
const elements = {download: {}, status: {replaceChildren() {}, append() {}}};
const document = {
  getElementById: id => elements[id],
  createElement: () => ({setAttribute() {}, click() {}, remove() {}}),
  createTextNode: text => text, body: {append() {}}
};
let zip, requests = [];
const URL = {createObjectURL(blob) { zip = blob; }};
const setTimeout = () => {};
const fetch = async path => {
  requests.push(path);
  return {ok: true, arrayBuffer: async () => new Uint8Array([1,2,3]).buffer};
};
"""
        scenario = """
  catalog = JSON.parse(require('node:fs').readFileSync('site/catalog.json'));
  catalog.options.forEach(o => byId[o.id] = o);
  closureAdd("portmaster");
  assert(selected.has("wifi"));
  const pm = catalog.packs["portmaster-runtime"];
  assert(pm.download_bytes > 0 && pm.expanded_bytes > 0);
  assert.equal(packBytes("portmaster-runtime"), pm.download_bytes);
  const estimate = totals(selected);
  assert.equal(estimate.installed, catalog.sizes.base + pm.expanded_bytes +
    pm.download_bytes + packBytes("wifi") + packBytes("python"));
  assert.equal(estimate.download, baseBytes() + pm.download_bytes + packBytes("wifi") + packBytes("python"));
  assert.equal(packBytes("koreader"), Math.round(catalog.packs.koreader.bytes * LZ4_RATIO));
  assert(updateDownload());
  assert.equal($("download").textContent, "Download plan");
  const packs = {};
  manifest = {release: "v1", packs};
  assert(!updateDownload());
  assert.match($("status").textContent, /wifi/);
  download();
  assert.equal(zip, undefined);
  addMode = true;
  owned = new Set(["wifi"]);
  ownedPacks = new Set(["wifi"]);
  for (const id of ["portmaster-runtime", "python"]) {
    packs[id] = {file: id + ".birdpack", bytes: 3,
      sha256: require('node:crypto').createHash('sha256').update(Buffer.from([1,2,3])).digest('hex')};
  }
  packs["portmaster-runtime"].expanded_bytes = 42;
  assert.equal(totals(selected).download, 6);
  assert.equal(totals(selected).installed, catalog.sizes.base + packBytes("wifi") + 6 + 42);
  for (const release of ["v2", null]) {
    card = {release};
    assert(!updateDownload());
    assert.match($("status").textContent, /require birdOS v1/);
    download();
  }
  assert.deepEqual(requests, []);
  card = {release: "v1"};
  assert(updateDownload());
  assert.equal($("status").textContent, "");
  const job = download();
  closureAdd("hdmi");
  assert(!updateDownload());
  download();
  job.then(async () => {
    assert.deepEqual(requests, ["packs/portmaster-runtime.birdpack", "packs/python.birdpack"]);
    assert($("download").disabled);
    assert.match($("status").textContent, /dtb-hdmi-on/);
    process.stdout.write(Buffer.from(await zip.arrayBuffer()));
  }).catch(e => { console.error(e); process.exitCode = 1; });
})();
"""
        import io
        import zipfile
        result = subprocess.run(["node", "-"], cwd=ROOT, input=(harness + script + scenario).encode(),
                                stdout=subprocess.PIPE, check=True)
        with zipfile.ZipFile(io.BytesIO(result.stdout)) as archive:
            cfg = json.loads(archive.read("BIRD/bird-config.json"))
            self.assertEqual(cfg["release"], "v1")
            self.assertEqual(cfg["dtb"], "hdmi-off")
            self.assertEqual(cfg["packs"], ["portmaster-runtime", "python", "wifi"])
            self.assertEqual([f for f in archive.namelist() if f.endswith(".birdpack")],
                             ["BIRD-DATA/Bird/packs/portmaster-runtime.birdpack", "BIRD-DATA/Bird/packs/python.birdpack"])

    def test_radio_packs_carry_firmware_and_modules(self):
        wifi = self.model["packs"]["wifi"]
        self.assertTrue(any("firmware/rtw88" in p for p in wifi))
        self.assertTrue(any("realtek/rtw88" in p for p in wifi))
        bt = self.model["packs"]["bluetooth"]
        self.assertTrue(any("firmware/rtl_bt" in p for p in bt))
        self.assertTrue(any("kernel/net/bluetooth" in p for p in bt))

    def test_usb_host_pack_owns_its_modules(self):
        usb = self.model["packs"]["usb-host"]
        for module in ("usb/host/ehci-hcd.ko", "usb/storage/usb-storage.ko", "hid/usbhid/usbhid.ko",
                       "sound/usb/snd-usb-audio.ko"):
            self.assertTrue(any(p.endswith(module) for p in usb), module)
        presets = {p["id"]: p["options"] for p in self.model["presets"]}
        self.assertIn("usb-host", presets["full"])
        self.assertNotIn("usb-host", presets["standard"])

    def test_every_pack_is_sized(self):
        sizes = bc.load_sizes()
        for pid in self.model["packs"]:
            self.assertIn(pid, sizes)

    def test_prefix_matching(self):
        self.assertTrue(bc.matches("usr/lib/iwd/x", "usr/lib/iwd"))
        self.assertFalse(bc.matches("usr/lib/iwdx", "usr/lib/iwd"))
        self.assertTrue(bc.matches("usr/lib/libbluetooth.so.3.19", "usr/lib/libbluetooth.so"))
        self.assertTrue(bc.matches("usr/lib/systemd/system/hdmi-hotplug.path", "usr/lib/systemd/system/hdmi-hotplug."))


class Backdrop(unittest.TestCase):
    GEN = ROOT / "firmware/generate-launcher-bootlogo.py"

    def png(self, path, rgb):
        import struct, zlib, binascii
        raw = b"".join(b"\0" + bytes(rgb) * 720 for _ in range(480))
        def chunk(t, d):
            return struct.pack(">I", len(d)) + t + d + struct.pack(">I", binascii.crc32(t + d) & 0xFFFFFFFF)
        path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 720, 480, 8, 2, 0, 0, 0))
                         + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))

    def test_theme_backdrop_is_pinned_by_its_own_digest(self):
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            self.png(tmp / "bg.png", (10, 20, 30))
            digest = hashlib.sha256((tmp / "bg.png").read_bytes()).hexdigest()
            r = subprocess.run([sys.executable, str(self.GEN), str(tmp / "a.bmp"), "--backdrop", str(tmp / "bg.png")],
                               capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            subprocess.run([sys.executable, str(self.GEN), str(tmp / "a.bmp"), "--backdrop", str(tmp / "bg.png"),
                            "--backdrop-sha256", digest, "--static-base-output", str(tmp / "a.xrgb"),
                            "--contract", str(tmp / "c")], check=True, capture_output=True)
            base = (tmp / "a.xrgb").read_bytes()
            self.assertEqual(len(base), 852848)
            self.assertEqual(base[:4], bytes((30, 20, 10, 0)))  # B,G,R,X
            self.assertIn(f"backdrop-sha256\t{digest}", (tmp / "c").read_text())


@unittest.skipUnless(shutil.which("mksquashfs") and shutil.which("unsquashfs"), "squashfs-tools missing")
class Packs(unittest.TestCase):
    def test_build_core_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            sysroot = tmp / "system"
            core = sysroot / "usr/lib/libretro/snes9x_libretro.so"
            core.parent.mkdir(parents=True)
            core.write_bytes(b"\x7fELF" + b"x" * 1000)
            (sysroot / "usr/lib/libretro/mgba_libretro.so").write_bytes(b"other")
            out = tmp / "out"
            subprocess.run([sys.executable, str(HERE / "build-packs.py"), "--system-root", str(sysroot),
                            "--release", "test-1", "--out", str(out), "--only", "core-snes9x"],
                           check=True, capture_output=True)
            manifest = json.loads((out / "packs-manifest.json").read_text())
            self.assertEqual(list(manifest["packs"]), ["core-snes9x"])
            subprocess.run(["unsquashfs", "-d", str(tmp / "x"), str(out / "core-snes9x.birdpack")],
                           check=True, capture_output=True)
            header = (tmp / "x/pack.tsv").read_text().splitlines()
            self.assertEqual(header[:3], ["birdpack\t1", "id\tcore-snes9x", "release\ttest-1"])
            self.assertTrue(header[3].startswith("usr/lib/libretro/snes9x_libretro.so\t1004\t"))
            self.assertFalse((tmp / "x/usr/lib/libretro/mgba_libretro.so").exists())

    def test_build_hdmi_dtb_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / "system").mkdir()
            dtb = tmp / "dtb.img"
            dtb.write_bytes(b"\xd0\x0d\xfe\xed" + b"d" * 100)
            out = tmp / "out"
            subprocess.run([sys.executable, str(HERE / "build-packs.py"), "--system-root", str(tmp / "system"),
                            "--release", "test-1", "--out", str(out), "--only", "dtb-hdmi-on",
                            "--hdmi-dtb", str(dtb)], check=True, capture_output=True)
            subprocess.run(["unsquashfs", "-d", str(tmp / "x"), str(out / "dtb-hdmi-on.birdpack")],
                           check=True, capture_output=True)
            self.assertEqual((tmp / "x/boot/dtb-hdmi-on.dtb").read_bytes(), dtb.read_bytes())


if __name__ == "__main__":
    unittest.main()
