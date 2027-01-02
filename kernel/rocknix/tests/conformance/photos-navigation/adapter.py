"""External Photos build + panel transport; pinned decoder sources supplied locally."""
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "apps/kit"))
sys.dont_write_bytecode = True
import try_app


def build(tree, work, sources):
    cc = shutil.which("gcc") or shutil.which("clang")
    cmake = shutil.which("cmake")
    # A local source manifest records the selected revisions. Do not fetch
    # anything in a test or substitute an imitation decoder.
    expected = dict((parts[1], parts[4]) for line in
                    (tree / "apps/photos/upstream.tsv").read_text().splitlines()
                    if (parts := line.split("\t"))[0] == "git")
    actual = dict((parts[0], parts[1]) for line in
                  (sources / "source-manifest.tsv").read_text().splitlines()
                  if len(parts := line.split("\t")) >= 2)
    for name in ("libjpeg-turbo", "zlib", "libpng", "libwebp", "stb"):
        assert expected[name] == actual.get(name), name
        assert (sources / name).is_dir(), name
    prefix = work / "lib"
    prefix.mkdir()
    common = ["-DCMAKE_BUILD_TYPE=Release", f"-DCMAKE_C_COMPILER={cc}",
              f"-DCMAKE_INSTALL_PREFIX={prefix}", "-DCMAKE_INSTALL_LIBDIR=lib",
              f"-DCMAKE_PREFIX_PATH={prefix}", "-DBUILD_SHARED_LIBS=OFF",
              "-DCMAKE_POLICY_VERSION_MINIMUM=3.5"]

    def compile_library(name, *opts):
        build_dir = work / name
        with (work / f"{name}.log").open("w") as log:
            for cmd in ([cmake, "-S", sources / name, "-B", build_dir, *common, *opts],
                        [cmake, "--build", build_dir, "-j2"],
                        [cmake, "--install", build_dir]):
                result = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT,
                                        timeout=240)
                if result.returncode:
                    raise RuntimeError((work / f"{name}.log").read_text()[-6000:])

    compile_library("libjpeg-turbo", "-DENABLE_SHARED=OFF", "-DWITH_TURBOJPEG=OFF",
                    "-DWITH_TOOLS=OFF", "-DWITH_TESTS=OFF", "-DREQUIRE_SIMD=OFF")
    compile_library("zlib", "-DZLIB_BUILD_SHARED=OFF", "-DZLIB_BUILD_TESTING=OFF",
                    "-DZLIB_BUILD_EXAMPLES=OFF")
    compile_library("libpng", "-DPNG_SHARED=OFF", "-DPNG_TESTS=OFF", "-DPNG_TOOLS=OFF",
                    "-DPNG_FRAMEWORK=OFF", f"-DZLIB_ROOT={prefix}")
    compile_library("libwebp", "-DWEBP_BUILD_ANIM_UTILS=OFF", "-DWEBP_BUILD_CWEBP=OFF",
                    "-DWEBP_BUILD_DWEBP=OFF", "-DWEBP_BUILD_GIF2WEBP=OFF",
                    "-DWEBP_BUILD_IMG2WEBP=OFF", "-DWEBP_BUILD_VWEBP=OFF",
                    "-DWEBP_BUILD_WEBPINFO=OFF", "-DWEBP_BUILD_WEBPMUX=OFF",
                    "-DWEBP_BUILD_EXTRAS=OFF", "-DWEBP_BUILD_LIBWEBPMUX=OFF")
    exe = work / "photos"
    kit, photos = tree / "apps/kit", tree / "apps/photos"
    subprocess.run([cc, "-std=gnu11", "-O2", "-I", prefix / "include",
                    "-I", sources / "stb", *(photos / f"{name}.c" for name in
                    ("photos", "decode", "scale")), kit / "bird-kit.c", kit / "qrcodegen.c",
                    *(prefix / "lib" / name for name in ("libjpeg.a", "libpng16.a",
                    "libz.a", "libwebp.a", "libsharpyuv.a")), "-lm", "-lpthread",
                    "-o", exe], check=True, timeout=120)
    return exe


def until(predicate, seconds=10):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(.02)
    raise AssertionError("Photos UI did not reach expected observation")


class PhotosUI:
    def __init__(self, exe, home, media, roms, start=None):
        env = {"HOME": str(home), "TZ": "UTC", "LC_ALL": "C",
               "BIRD_MEDIA": str(media), "BIRD_ROMS": str(roms),
               "BIRD_APP": str(home), "BIRD_START_PICTURE": str(home / "start.rgb"),
               "KIT_LANGUAGE": "en", "KIT_WORDS": str(home),
               "KIT_CONTROLS": str(home / "controls"), "KIT_LAYOUT": str(home / "layout"),
               "KIT_LAYOUT_STYLE": str(home / "layout-style"), "KIT_LOOK": str(home / "look"),
               "KIT_VOLUME": str(home / "volume"), "KIT_DIM_AFTER": "300000"}
        self.app = try_app.App([exe] + ([start] if start else []), env=env)

    def frame(self):
        last = None

        def stable():
            nonlocal last
            assert self.app.process.poll() is None, self.app.process.returncode
            frame = self.app.pixels()
            if frame == last and any(frame):
                return frame
            last = frame
        return until(stable)

    def press(self, button):
        self.app.send(1, try_app.KEYS[button], 1)
        self.app.send(1, try_app.KEYS[button], 0)

    def changed(self, button):
        before = self.frame()
        self.press(button)
        until(lambda: self.app.pixels() != before)
        return self.frame()

    def close(self):
        self.press("b")
        assert self.app.process.wait(timeout=5) == 0
        assert self.app.end(0) == 0

    def __enter__(self):
        return self

    def __exit__(self, *error):
        if self.app.process.poll() is None:
            self.app.end(0)
