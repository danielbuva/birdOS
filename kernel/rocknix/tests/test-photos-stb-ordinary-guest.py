#!/usr/bin/env python3
"""T3y/af/ag: real pinned Photos ordinary tiny image/EXIF guest checks.

Use the V1d comparison toolchain and source pins. The unmodified recipe
compiles decoder objects/libraries; a test-only driver links a separate
diagnostic against those real objects. Only that diagnostic runs in QEMU,
on original 4x2 images generated in scratch. No user media,
viewer, file mutation, fault inputs, external content or device.
"""
import json
import os
from pathlib import Path
import runpy
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OBJECTS = {"decode.o", "scale.o", "libjpeg.a", "libpng16.a", "libz.a",
           "libwebp.a", "libsharpyuv.a"}


def driver(config_path, args):
    config = json.loads(Path(config_path).read_text())
    cc = config["cc"]
    out = config["output"]
    # Only the recipe's final native Photos link has this exact output.
    if "-o" in args and args[args.index("-o") + 1] == out:
        actual = [a for a in args if Path(a).name in OBJECTS]
        assert {Path(a).name for a in actual} == OBJECTS and len(actual) == len(OBJECTS)
        subprocess.run([*cc, "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-static", "-Wl,--gc-sections", "-I", ROOT / "apps/photos",
                        HERE / "photos-stb-ordinary-guest.c", *actual, "-lm", "-lpthread",
                        "-o", config["diagnostic"]], check=True)
    os.execvp(cc[0], [*cc, *args])


def main():
    source = os.environ.get("BIRD_PHOTOS_SOURCE")
    cc, cxx = [shlex.split(os.environ.get(name, "")) for name in
               ("BIRD_PHOTOS_CC", "BIRD_PHOTOS_CXX")]
    qemu = os.environ.get("BIRD_Q8_QEMU")
    if not source or not cc or not cxx or not qemu or not shutil.which("cmake"):
        print("SKIP: pinned decoder sources, matched ARM64 drivers, CMake and QEMU required")
        sys.exit(77)
    try:
        from PIL import Image, ImageOps
    except ImportError:
        print("SKIP: Pillow required to generate the original tiny patterns")
        sys.exit(77)
    for compiler in (cc, cxx):
        assert "clang version 19.1.7" in subprocess.check_output([*compiler, "--version"], text=True)
    assert "version 10.0.13" in subprocess.check_output([qemu, "--version"], text=True)
    assert "cmake version 3.31.6" in subprocess.check_output(["cmake", "--version"], text=True)
    helper = runpy.run_path(str(HERE / "test-photos-default-device-build.py"))
    source = helper["checked_sources"](source)
    env = {k: v for k, v in os.environ.items()
           if k not in ("BIRD_DEVICE", "BIRD_LOCAL_LAUNCHER_DIR")}
    with tempfile.TemporaryDirectory(prefix="bird-photos-stb-") as tmp:
        work = Path(tmp)
        for name in helper["SOURCES"]:
            (work / name).symlink_to(source / name, target_is_directory=True)
        config = work / "driver.json"
        diagnostic = work / "diagnostic"
        config.write_text(json.dumps({"cc": cc, "output": str(work / "out/bin/photos"),
                                      "diagnostic": str(diagnostic)}))
        compiler = work / "cc"
        compiler.write_text("#!/bin/sh\nexec " + shlex.join(
            [sys.executable, "-B", str(Path(__file__).resolve()), "--driver", str(config)]) + ' "$@"\n')
        compiler.chmod(0o755)
        cpp = work / "cxx"
        cpp.write_text("#!/bin/sh\nexec " + shlex.join(cxx) + ' "$@"\n')
        cpp.chmod(0o755)
        subprocess.run(["bash", ROOT / "apps/photos/build.sh", work / "out"],
                       cwd=work, env={**env, "CC": str(compiler), "CXX": str(cpp)},
                       check=True, timeout=600)
        original = Image.new("P", (4, 2))
        original.putpalette([240,32,16,16,96,208,64,192,32,240,208,48] + [0]*756)
        original.putdata([0,1,2,3,1,3,0,2])
        bmp, gif = work / "original.bmp", work / "original.gif"
        original.convert("RGB").save(bmp)
        original.save(gif, optimize=False)
        alpha = Image.new("RGBA", (4, 2))
        alpha.putdata([(240,32,16,255),(16,96,208,128),(64,192,32,64),(240,208,48,0),
                       (16,96,208,200),(240,208,48,32),(240,32,16,1),(64,192,32,255)])
        png, webp = work / "original.png", work / "original.webp"
        alpha.save(png)
        alpha.save(webp, lossless=True, exact=True)
        inputs = [bmp, gif, png, webp]
        reference = bytearray()
        for orientation in range(1, 9):
            jpeg = work / f"original-{orientation}.jpg"
            exif = Image.Exif()
            exif[274] = orientation
            original.convert("RGB").save(jpeg, quality=100, subsampling=0, exif=exif)
            inputs.append(jpeg)
            with Image.open(jpeg) as image:
                upright = ImageOps.exif_transpose(image).convert("RGB")
                for turn in range(4):
                    expected = upright.rotate(-90 * turn, expand=True)
                    assert expected.size == ((2,4) if (orientation >= 5) ^ bool(turn & 1) else (4,2))
                    reference.extend(expected.tobytes())
        oracle = work / "jpeg-reference.rgb"
        oracle.write_bytes(reference)
        inputs.append(oracle)
        before = [p.read_bytes() for p in inputs]
        result = subprocess.run([qemu, diagnostic, *inputs], capture_output=True,
                                text=True, check=True, timeout=30)
        print(result.stdout, end="")
        assert [p.read_bytes() for p in inputs] == before
        for kind in ("BMP", "GIF", "PNG", "WebP"):
            for turn in range(4):
                assert f"PASS {kind} quarter-turn {turn}: eight exact original pixels" in result.stdout
        for orientation in range(1, 9):
            for turn in range(4):
                assert f"PASS JPEG orientation {orientation} quarter-turn {turn}: eight reference pixels" in result.stdout


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--driver":
        driver(sys.argv[2], sys.argv[3:])
    else:
        main()
