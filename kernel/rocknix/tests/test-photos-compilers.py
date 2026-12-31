#!/usr/bin/env python3
"""Q10g: actual Photos recipe C translation units with generated SDK headers.

BIRD_PHOTOS_SOURCE/CC/CXX as in V1d; BIRD_ARM64_GCC supplies the
matched GCC 14.2.0 cross-driver. Build the pinned decoder libraries once
with the real recipe, then additionally compile each project-owned Photos
TU with GCC and Clang expanded warnings using the recipe's real headers.
No media or package binary is ever run.
"""
import json
import os
from pathlib import Path
import runpy
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
UNITS = {str(ROOT / "apps/photos" / name): name for name in
         ("photos.c", "decode.c", "scale.c", "heic.c")}
WARN = ["-Wformat=2", "-Wno-format-nonliteral", "-Wstrict-prototypes"]


def elf_object(path):
    data = path.read_bytes()[:64]
    assert data[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<HH", data, 16) == (1,183)


def checked_compile(command, args, obj, name, compiler):
    result = subprocess.run([*command, *args, *WARN], text=True, capture_output=True)
    assert result.returncode == 0 and not result.stderr, (name, compiler, result.stderr)
    elf_object(obj)
    print(f"PASS {name}: {compiler} ARM64 compile, no diagnostics", flush=True)


def driver(config_path, args):
    config = json.loads(Path(config_path).read_text())
    cc = config["cc"]
    units = [UNITS[arg] for arg in args if arg in UNITS]
    if "-c" not in args or not units:
        # CMake, upstream decoder files, and final links keep recipe flags.
        os.execvp(cc[0], [*cc, *args])
    assert len(units) == 1 and "-o" in args
    index = args.index("-o") + 1
    original = Path(args[index])
    comparison = original.with_suffix(".gcc-check.o")
    gcc_args = list(args)
    gcc_args[index] = str(comparison)
    try:
        checked_compile(config["gcc"], gcc_args, comparison, units[0], "gcc")
        checked_compile(cc, args, original, units[0], "clang")
    finally:
        comparison.unlink(missing_ok=True)


def main():
    source = os.environ.get("BIRD_PHOTOS_SOURCE")
    cc, cxx, gcc = [shlex.split(os.environ.get(name, "")) for name in
                    ("BIRD_PHOTOS_CC", "BIRD_PHOTOS_CXX", "BIRD_ARM64_GCC")]
    if not source or not cc or not cxx or not gcc or not shutil.which("cmake"):
        print("SKIP: extracted Photos pins, matched ARM64 C/C++ drivers and CMake required")
        sys.exit(77)
    for compiler, version in ((cc, "clang version 19.1.7"),
                              (cxx, "clang version 19.1.7"), (gcc, "14.2.0")):
        assert version in subprocess.check_output([*compiler, "--version"], text=True)
    assert "cmake version 3.31.6" in subprocess.check_output(["cmake", "--version"], text=True)
    helper = runpy.run_path(str(HERE / "test-photos-default-device-build.py"))
    source = helper["checked_sources"](source)
    env = {k: v for k, v in os.environ.items()
           if k not in ("BIRD_DEVICE", "BIRD_LOCAL_LAUNCHER_DIR")}
    with tempfile.TemporaryDirectory(prefix="bird-photos-compile-") as tmp:
        work = Path(tmp)
        for name in helper["SOURCES"]:
            (work / name).symlink_to(source / name, target_is_directory=True)
        config = work / "drivers.json"
        config.write_text(json.dumps({"cc": cc, "gcc": gcc}))
        compiler = work / "cc"
        compiler.write_text("#!/bin/sh\nexec " + shlex.join(
            [sys.executable, "-B", str(Path(__file__).resolve()), "--driver", str(config)]) + ' "$@"\n')
        compiler.chmod(0o755)
        cpp = work / "cxx"
        cpp.write_text("#!/bin/sh\nexec " + shlex.join(cxx) + ' "$@"\n')
        cpp.chmod(0o755)
        result = subprocess.run(["bash", ROOT / "apps/photos/build.sh", work / "out"],
                                cwd=work, env={**env, "CC": str(compiler), "CXX": str(cpp)},
                                text=True, capture_output=True, timeout=600)
        print(result.stdout, end="")
        if result.returncode:
            print(result.stderr, file=sys.stderr)
        assert result.returncode == 0
        for name in UNITS.values():
            for compiler_name in ("gcc", "clang"):
                assert f"PASS {name}: {compiler_name} ARM64 compile, no diagnostics" in result.stdout
        for program in helper["PROGRAMS"]:
            image = (work / "out/bin" / program).read_bytes()[:64]
            assert image[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<H", image, 18) == (183,)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--driver":
        driver(sys.argv[2], sys.argv[3:])
    else:
        main()
