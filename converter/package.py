#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build the installer as an app for Mac, Windows and Linux.

    package.py OUT [VERSION]

Needs Go, and llvm-rc for the Windows icon (Debian: llvm). It runs on any
computer. The Mac app can only be sealed on a Mac (codesign), and without a
seal macOS calls a downloaded app damaged, so elsewhere the Mac file is left out
unless --unsealed is given. Nothing here is signed with a paid certificate.
"""
import os
from pathlib import Path
import plistlib
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
NAME = "birdOS Installer"


def build(system, arch, out, *flags, cwd=HERE):
    env = {**os.environ, "CGO_ENABLED": "0", "GOOS": system, "GOARCH": arch, "GOTOOLCHAIN": "local"}
    env.pop("GOFLAGS", None)
    subprocess.run(["go", "build", "-trimpath", "-buildvcs=false", "-ldflags", " ".join(("-s -w -buildid=", *flags)), "-o", out, "."],
                   cwd=cwd, env=env, check=True)
    return out


def universal(slices, out):
    """One file for both kinds of Mac: what lipo makes."""
    kinds, align = {"amd64": (0x01000007, 3), "arm64": (0x0100000c, 0)}, 14
    head, body, at = struct.pack(">II", 0xcafebabe, len(slices)), b"", 1 << align
    for arch, path in slices.items():
        code = path.read_bytes()
        head += struct.pack(">IIIII", *kinds[arch], at, len(code), align)
        body = body.ljust(at - (1 << align), b"\0") + code
        at = (1 << align) + (len(body) + (1 << align) - 1 >> align << align)
    out.write_bytes(head.ljust(1 << align, b"\0") + body)
    out.chmod(0o755)


def icons():
    """The app icon as PNG by size, made by icon/draw.js from brand/svg."""
    return {int(p.stem): p.read_bytes() for p in sorted((HERE/"icon").glob("*.png"))}


def icns():
    kinds = {128: b"ic07", 256: b"ic08", 512: b"ic09"}
    body = b"".join(kinds[n] + struct.pack(">I", len(p) + 8) + p for n, p in icons().items() if n in kinds)
    return b"icns" + struct.pack(">I", len(body) + 8) + body


def ico():
    images = {n: p for n, p in icons().items() if n <= 256}
    out, at, data = struct.pack("<HHH", 0, 1, len(images)), 6 + 16*len(images), b""
    for n, p in images.items():
        out += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(p), at + len(data))
        data += p
    return out + data


MANIFEST = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
<assemblyIdentity version="1.0.0.0" name="birdOS.converter" type="win32"/>
<trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges>
<requestedExecutionLevel level="asInvoker" uiAccess="false"/></requestedPrivileges></security></trustInfo>
<application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings>
<longPathAware xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">true</longPathAware></windowsSettings></application>
</assembly>
"""


def resources(work, version):
    """rsrc_windows_amd64.syso, which Go links in by its name."""
    numbers = ([int(n) for n in version.split("-")[0].split(".") if n.isdigit()] + [0]*4)[:4]
    (work/"app.ico").write_bytes(ico())
    (work/"app.manifest").write_text(MANIFEST)
    (work/"app.rc").write_text(f"""1 ICON "app.ico"
1 24 "app.manifest"
1 VERSIONINFO
FILEVERSION {",".join(map(str, numbers))}
PRODUCTVERSION {",".join(map(str, numbers))}
FILEOS 0x40004
FILETYPE 1
BEGIN
 BLOCK "StringFileInfo" BEGIN BLOCK "040904b0" BEGIN
  VALUE "FileDescription", "{NAME}"
  VALUE "ProductName", "{NAME}"
  VALUE "FileVersion", "{version}"
  VALUE "ProductVersion", "{version}"
  VALUE "OriginalFilename", "{NAME}.exe"
  VALUE "LegalCopyright", "GPL-2.0-or-later"
 END END
 BLOCK "VarFileInfo" BEGIN VALUE "Translation", 0x409, 1200 END
END
""")
    subprocess.run([shutil.which("llvm-rc") or "llvm-rc", "/FO", work/"app.res", work/"app.rc"], cwd=work, check=True, stdout=subprocess.DEVNULL)
    tool = shutil.which("llvm-cvtres") or next(iter(sorted(Path("/usr/lib").glob("llvm-*/bin/llvm-cvtres"))), "llvm-cvtres")
    subprocess.run([tool, "/machine:x64", f"/out:{work/'rsrc_windows_amd64.syso'}", work/"app.res"], check=True)
    return work/"rsrc_windows_amd64.syso"


def mac(work, out, version, sealed):
    app = work/f"{NAME}.app"
    (app/"Contents/MacOS").mkdir(parents=True)
    (app/"Contents/Resources").mkdir()
    universal({a: build("darwin", a, work/f"mac-{a}") for a in ("amd64", "arm64")}, app/"Contents/MacOS/bird-converter")
    (app/"Contents/Resources/icon.icns").write_bytes(icns())
    with open(app/"Contents/Info.plist", "wb") as f:
        plistlib.dump(dict(
            CFBundleIdentifier="io.github.danielbuva.birdos.converter", CFBundleName=NAME, CFBundleDisplayName=NAME,
            CFBundleExecutable="bird-converter", CFBundleIconFile="icon", CFBundlePackageType="APPL",
            CFBundleShortVersionString=version.split("-")[0], CFBundleVersion=version.split("-")[0],
            LSMinimumSystemVersion="12.0", LSUIElement=True, NSHumanReadableCopyright="GPL-2.0-or-later",
            NSRemovableVolumesUsageDescription="To read and write the memory card you choose.",
            NSDownloadsFolderUsageDescription="To find the birdOS file you downloaded.",
            NSDesktopFolderUsageDescription="To find the birdOS file you downloaded."), f)
    if sealed:
        subprocess.run(["codesign", "--force", "--sign", "-", app], check=True)
        subprocess.run(["codesign", "--verify", "--strict", app], check=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(app.rglob("*")):
            if p.is_file():
                info = zipfile.ZipInfo(str(p.relative_to(work)), (2026, 1, 1, 0, 0, 0))
                info.external_attr = (0o100755 if p.parent.name == "MacOS" else 0o100644) << 16
                info.create_system, info.compress_type = 3, zipfile.ZIP_DEFLATED
                z.writestr(info, p.read_bytes())


def main(out, version="0.1.0-alpha.1", *more):
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    # Keep third party sources out of the repository. Distribute the BSD
    # notice from the exact version selected by Go with the downloads.
    subprocess.run(["go", "mod", "download"], cwd=HERE, check=True)
    for name, source in (("XZ", "github.com/ulikunitz/xz"), ("ZSTD", "github.com/klauspost/compress")):
        module = subprocess.check_output(["go", "list", "-m", "-f", "{{.Dir}}", source], cwd=HERE, text=True).strip()
        shutil.copyfile(Path(module)/"LICENSE", out/f"{name}-LICENSE.txt")
    with tempfile.TemporaryDirectory() as name:
        work = Path(name)
        for arch, says in (("amd64", "x86_64"), ("arm64", "arm64")):
            program = build("linux", arch, work/f"linux-{arch}")
            with tarfile.open(out/f"birdOS-Installer-linux-{says}.tar.gz", "w:gz") as t:
                t.add(program, NAME.replace(" ", "-"), filter=lambda i: (setattr(i, "uid", 0), setattr(i, "gid", 0), setattr(i, "uname", ""), setattr(i, "gname", ""), i)[-1])
        source = work/"source"
        shutil.copytree(HERE, source, ignore=shutil.ignore_patterns("__pycache__", "*.syso"))
        shutil.copy(resources(work, version), source)
        build("windows", "amd64", out/"birdOS-Installer-windows.exe", "-H=windowsgui", cwd=source)
        sealed = shutil.which("codesign") is not None
        if sealed or "--unsealed" in more:
            mac(work, out/"birdOS-Installer-mac.zip", version, sealed)
        else:
            print("no Mac app: it has to be sealed on a Mac")
    for p in sorted(out.iterdir()):
        print(f"{p.stat().st_size:>10} {p.name}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(*sys.argv[1:])
