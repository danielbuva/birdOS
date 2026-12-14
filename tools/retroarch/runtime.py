"""Compose offline H700 link inputs or a disposable Game Boy runtime from trusted files."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile

LIB = "usr/lib/"
LOADER = "ld-linux-aarch64.so.1"
FRONTEND = "usr/bin/retroarch"
CORE = "tmp/cores/gambatte_libretro.so"
ZLIB = LIB + "libz.so.1.3.1"
# Explicit dlopen roots for the measured direct KMS, ALSA and PipeWire session.
MODULES = [
    "libEGL_mesa.so.0", "gbm/dri_gbm.so", "alsa-lib/libasound_module_pcm_pipewire.so",
    "spa-0.2/audioconvert/libspa-audioconvert.so",
    *("spa-0.2/support/libspa-" + name + ".so" for name in ("dbus", "journal", "support")),
    *("pipewire-0.3/libpipewire-module-" + name + ".so" for name in (
        "adapter", "client-device", "client-node", "metadata", "protocol-native", "rt", "session-manager")),
]


def inspect(path):
    with path.open("rb") as stream:
        header = stream.read(20)
    if header[:6] != b"\x7fELF\x02\x01" or header[18:] != b"\xb7\0":
        raise ValueError(f"expected AArch64 ELF64: {path}")
    output = subprocess.check_output([shutil.which("llvm-readelf") or "readelf", "-d", "-l", path], text=True)
    needed = re.findall(r"\(NEEDED\).*?\[(.*?)\]", output)
    if any(not re.fullmatch(r"[a-zA-Z0-9+._-]+", name) or name in (".", "..") for name in needed):
        raise ValueError("invalid dependency")
    paths = re.findall(r"\(R(?:UN)?PATH\).*?\[(.*?)\]", output)
    # Buildroot leaves an empty DT_RUNPATH tag after stripping build paths.
    if paths == [""]:
        paths = []
    if any(p not in ("/usr/lib/pulseaudio", "/usr/lib/pipewire-0.3",
                     "/home/runner/work/distribution/distribution/build.ROCKNIX-H700.aarch64/"
                     "toolchain/aarch64-rocknix-linux-gnu/sysroot/usr/lib") for p in paths):
        raise ValueError(f"unexpected library search path: {path} {paths}")
    interp = re.findall(r"Requesting program interpreter: (.*?)\]", output)
    return needed, interp, paths


class Bundle:
    def __init__(self, reference, providers=None):
        self.reference = reference
        self.owner = "source" if providers is None else "ROCKNIX"
        self.sources = {} if providers is None else {ZLIB: providers / "libz.so.1.3.1", CORE: providers / "gambatte_libretro.so"}
        self.files = {}
        self.links = {}
        self.edges = {}
        self.rpath = {}

    def add(self, name, source=None, chain=()):
        # Only the fixed, relative SO aliases in this release are supported.
        path = source or self.sources.get(name, self.reference / name)
        if path.is_symlink():
            target = str(path.readlink())
            if "/" in target or target in (".", "..") or name in chain:
                raise ValueError(f"unexpected link: {name}")
            self.links[name] = target
            return self.add(str(Path(name).with_name(target)), chain=(*chain, name))
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"missing or empty: {path}")
        self.files[name] = path
        return name

    def elf(self, name):
        while name in self.links:
            name = str(Path(name).with_name(self.links[name]))
        if name not in self.files:
            name = self.add(name)
        if name not in self.edges:
            needed, interp, paths = inspect(self.files[name])
            if paths:
                self.rpath[name] = paths
            if interp and interp not in (["/lib/" + LOADER], ["/usr/lib/" + LOADER]):
                raise ValueError(f"unexpected interpreter: {name}")
            if name == FRONTEND and not interp:
                raise ValueError("missing interpreter")
            self.edges[name] = []
            for dep in needed:
                directory = LIB
                for search in paths:
                    if search.startswith("/usr/lib/") and (self.reference / search[1:] / dep).exists():
                        directory = search[1:] + "/"
                self.edges[name].append(self.elf(directory + dep))
        return name

    def runtime(self, frontend):
        self.sources[FRONTEND] = frontend
        self.links["lib"] = "usr/lib"
        self.elf(FRONTEND)
        self.elf(CORE)
        self.elf(LIB + LOADER)
        for name in MODULES:
            self.elf(LIB + name)
        self.add("tmp/cores/gambatte_libretro.info", self.reference / "usr/lib/libretro/gambatte_libretro.info")
        self.add("tmp/joypads/H700 Gamepad.cfg", self.reference / "usr/share/libretro/autoconfig/H700 Gamepad.cfg")
        self.links["usr/share/X11/xkb"] = "/usr/share/xkeyboard-config-2"
        for src, dst, pattern, count in (
            ("usr/share/retroarch-assets/rgui", "tmp/assets/rgui", "**/*", 133),
            ("usr/share/xkeyboard-config-2", "usr/share/xkeyboard-config-2", "**/*", 293),
        ):
            base = self.reference / src
            paths = [path for path in base.glob(pattern) if path.is_file()]
            if len(paths) != count:
                raise ValueError(f"incomplete {src}")
            for path in paths:
                self.add(str(Path(dst) / path.relative_to(base)), path)
        for name in ("alsa/alsa.conf", "glvnd/egl_vendor.d/50_mesa.json",
                     "pipewire/client.conf", "pipewire/client-rt.conf"):
            self.add("usr/share/" + name)
        for name in ("50-pipewire.conf", "99-pipewire-default.conf"):
            dest = self.add("usr/share/alsa/alsa.conf.d/" + name)
            self.links["etc/alsa/conf.d/" + name] = "/" + dest

    def write(self, out):
        files = {}
        with tarfile.open(out.with_suffix(".tar"), "x", format=tarfile.USTAR_FORMAT) as archive:
            for name in sorted(self.files.keys() | self.links.keys()):
                info = tarfile.TarInfo(name)
                if name in self.links:
                    info.type, info.linkname, info.mode = tarfile.SYMTYPE, self.links[name], 0o777
                    archive.addfile(info)
                    continue
                path = self.files[name]
                info.size = path.stat().st_size
                info.mode = 0o755 if name.startswith("usr/bin/") or name == LIB + LOADER else 0o644
                with path.open("rb") as stream:
                    archive.addfile(info, stream)
                files[name] = dict(size=info.size, sha256=sha256(path.read_bytes()).hexdigest(),
                                   owner="source" if name in self.sources else self.owner)
        manifest = dict(files=files, links=self.links, needed=self.edges, search=self.rpath)
        out.with_suffix(".json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
        print(len(self.edges), "ELFs,", sum(x["size"] for x in files.values()), "payload bytes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("providers", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--frontend", type=Path, help="build runtime instead of link SDK")
    args = parser.parse_args()
    bundle = Bundle(args.reference, args.providers)
    if args.frontend:
        bundle.runtime(args.frontend)
    else:
        for lib in Path(__file__).with_name("link.txt").read_text().split():
            bundle.elf(LIB + "lib" + lib + ".so")
    bundle.write(args.out)


if __name__ == "__main__":
    main()
