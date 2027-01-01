#!/usr/bin/env python3
"""Verify (default), explicitly fetch, or extract the locked Debian rootless tools.

Run from a Debian amd64 host with curl, sqv, the existing Debian archive keyring,
dpkg-deb and Python 3. No package manager or system changes. A refused download
stops the command; there is no retry, mirror fallback or signature override.
"""
import argparse
import hashlib
import lzma
from pathlib import Path
import subprocess
import tempfile

BASE = "https://deb.debian.org/debian/"
SNAPSHOT = "https://snapshot.debian.org/archive/debian/20261122T000000Z/"
# Native reference headers must match the independent CI image's patched libc.
# These two packages come from a separately signed, immutable security snapshot.
REDRAW_SNAPSHOT = "https://snapshot.debian.org/archive/debian-security/20261231T000000Z/"
REDRAW_RELEASE_SHA = "32b172a24c11398596dfd8541f8555728f98d0b91a50242bee18d4886fcc10bf"
REDRAW_INDEX_SHA = "4c1604d07b9ff1957b0672751c237f1ebc3aec29e0a51422b17f109c20277520"
REDRAW_INDEX_SIZE = 330856
# Only packages required for the existing matched ARM64 user-mode budgets.
ARM64_USER = {
    "qemu-user", "binutils-common", "binutils-aarch64-linux-gnu",
    "gcc-14-cross-base", "gcc-14-aarch64-linux-gnu-base",
    "clang-19", "lld-19", "libclang-cpp19", "libclang1-19",
    "libclang-common-19-dev", "libllvm19", "llvm-19-linker-tools",
    "libc6-arm64-cross", "libc6-dev-arm64-cross", "linux-libc-dev-arm64-cross",
    "libgcc-14-dev-arm64-cross", "libgcc-s1-arm64-cross",
}
RELEASE_SHA = "bfacad4ca61899ce20d4a0d439f29339f66541561b67506364efb88e27dee870"
INDEX_SHA = "be3d7d96a040eda0505c1808cccc67f183bbc05dff0842c50f88e6c396557412"
INDEX_SIZE = 9679304
GUEST_INDEX_SHA = "5b9a010e6730e4019e90fcb81c92ad59f061955890d691b7d111637d3f8d3dab"
GUEST_INDEX_SIZE = 9614816
KEYRING = Path("/usr/share/keyrings/debian-archive-keyring.gpg")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verified(path, expected, size=None):
    if not path.is_file() or digest(path) != expected or (
            size is not None and path.stat().st_size != size):
        raise SystemExit(f"missing or incorrect locked file: {path}")


def obtain(path, relative, expected, fetch, size=None, *, base=BASE):
    if not path.exists() and fetch:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".download-", delete=True) as tmp:
            subprocess.run(["curl", "--proto", "=https", "--proto-redir", "=https",
                            "-fLSs", "--max-time", "180", base + relative,
                            "-o", tmp.name], check=True)
            verified(Path(tmp.name), expected, size)
            # Copy only after verification. The temporary file remains private.
            with open(tmp.name, "rb") as src, path.open("xb") as dst:
                import shutil
                shutil.copyfileobj(src, dst)
    verified(path, expected, size)


def metadata(index):
    for record in lzma.open(index, "rt").read().split("\n\n"):
        yield dict(line.split(": ", 1) for line in record.splitlines()
                   if ": " in line and not line[0].isspace())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--lock", type=Path, default=Path(__file__).with_name("packages.tsv"))
    parser.add_argument("--fetch", action="store_true", help="explicitly fetch missing locked files once")
    parser.add_argument("--extract", action="store_true", help="extract into a new workspace/root (must not exist)")
    parser.add_argument("--snapshot", action="store_true", help="use the exact dated official Debian snapshot, never fall back")
    lane = parser.add_mutually_exclusive_group()
    lane.add_argument("--arm64-user", action="store_true", help="select only the ARM64 user-mode budget packages from the lock")
    lane.add_argument("--arm64-guest", action="store_true", help="add locked full-system and arm64 guest image inputs to the user subset")
    lane.add_argument("--native-redraw", action="store_true", help="fetch the locked native reference libc headers (not the ARM64 sysroot)")
    args = parser.parse_args()
    if args.native_redraw and (not args.snapshot or args.extract):
        parser.error("--native-redraw requires --snapshot and does not extract into the cross-tool root")
    base = REDRAW_SNAPSHOT if args.native_redraw else SNAPSHOT if args.snapshot else BASE
    work = args.workspace.resolve()
    if args.fetch:
        work.mkdir(parents=True, exist_ok=True)
    if args.extract and ((work / "root").exists() or (args.arm64_guest and (work / "arm64").exists())):
        raise SystemExit("root already exists; use a fresh workspace")
    release = work / "InRelease"
    suite = "trixie-security" if args.native_redraw else "trixie"
    release_sha = REDRAW_RELEASE_SHA if args.native_redraw else RELEASE_SHA
    indexes = [("amd64", work / "Packages.xz",
                REDRAW_INDEX_SHA if args.native_redraw else INDEX_SHA,
                REDRAW_INDEX_SIZE if args.native_redraw else INDEX_SIZE)]
    if args.arm64_guest:
        indexes.append(("arm64", work / "arm64-Packages.xz", GUEST_INDEX_SHA, GUEST_INDEX_SIZE))
    obtain(release, f"dists/{suite}/InRelease", release_sha, args.fetch, base=base)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        authenticated = Path(tmp) / "Release"
        subprocess.run(["sqv", "--keyring", str(KEYRING), "--output", str(authenticated),
                        "--cleartext", str(release)], check=True)
        text = authenticated.read_text()
        section = text.split("SHA256:\n", 1)[1]
        signed = {" ".join(line.split()) for line in section.splitlines() if line.startswith(" ")}
        for arch, _, sha, size in indexes:
            if f"{sha} {size} main/binary-{arch}/Packages.xz" not in signed:
                raise SystemExit("signed release does not name the locked index")
    fields = ("Package", "Version", "Architecture", "Size", "SHA256", "Filename")
    rows = set()
    for arch, index, sha, size in indexes:
        obtain(index, f"dists/{suite}/main/binary-{arch}/Packages.xz", sha, args.fetch, size, base=base)
        rows.update(tuple(row.get(key, "") for key in fields) for row in metadata(index))
    packages = []
    lock = Path(__file__).with_name("redraw-packages.tsv") if args.native_redraw else args.lock
    locked = [tuple(line.split("\t")) for line in lock.read_text().splitlines()]
    if args.native_redraw and (len(locked) != 2 or {row[:3] for row in locked} != {
            ("libc6-dev", "2.41-12+deb13u6", "amd64"), ("libc-dev-bin", "2.41-12+deb13u6", "amd64")}):
        raise SystemExit("native redraw libc development lock must match the pinned container")
    if args.arm64_user or args.arm64_guest:
        locked = [row for row in locked if row and row[0] in ARM64_USER]
        if len(locked) != len(ARM64_USER) or {row[0] for row in locked} != ARM64_USER:
            raise SystemExit("ARM64 user-mode lock subset is incomplete or duplicated")
    if args.arm64_guest:
        extra = [tuple(line.split("\t")) for line in Path(__file__).with_name("guest-packages.tsv").read_text().splitlines()]
        if len(extra) != 15 or len({row[0] for row in extra}) != 15 or {row[0] for row in extra} & ARM64_USER:
            raise SystemExit("guest lock subset is incomplete or duplicated")
        locked.extend(extra)
    for row in locked:
        if len(row) != 6 or row not in rows:
            raise SystemExit("package lock does not match signed index")
        name, version, arch, size, sha, rel = row
        guest = args.arm64_guest and arch == "arm64" and name in {"busybox-static", "linux-image-6.12.117+deb13-cloud-arm64"}
        if (arch not in ("amd64", "all") and not guest) or not rel.startswith("pool/") or ".." in rel.split("/"):
            raise SystemExit("unexpected architecture or package path")
        package = work / "debs" / Path(rel).name
        obtain(package, rel, sha, args.fetch, int(size), base=base)
        info = subprocess.check_output(["dpkg-deb", "-f", str(package), "Package",
                                        "Version", "Architecture"], text=True)
        if info.splitlines() != [f"Package: {name}", f"Version: {version}", f"Architecture: {arch}"]:
            raise SystemExit(f"package identity differs: {name}")
        packages.append((package, guest))
    if args.extract:
        root = work / "root"
        root.mkdir()
        if args.arm64_guest:
            (work / "arm64").mkdir()
        for package, guest in packages:
            subprocess.run(["dpkg-deb", "-x", str(package), str(work / "arm64" if guest else root)], check=True)
    print(f"{len(packages)} signed-index packages verified")


if __name__ == "__main__":
    main()
