#!/usr/bin/env python3
"""Build the original Lynx diagnostic using the exact Debian cc65 package.

No downloads, external firmware or generated ROM in Git.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

PACKAGE_SHA = "b3923a7a4a434e3cefc9a1e444b3b799893341b006c708a2ec3eb1ff91ef8b0f"
ROM_SHA = "6bb508d8773c3c61bc89dbf119b1f0ad1f437e9e8c19a004fe09cbbcb8db884f"
SILENT_SHA = "a04a2ffe3bb7e8f52a885d00f31dae5c64930a6562bd18b16062c912aaef1134"
SOURCE = Path(__file__).with_name("FrameLynx.c")


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build(package, output, silent=False):
    if sha256(package) != PACKAGE_SHA:
        raise ValueError("cc65 package differs from the pinned input")
    if output.exists():
        raise ValueError("refusing to overwrite an existing ROM")
    with tempfile.TemporaryDirectory(prefix="bird-lynx-") as tmp:
        root = Path(tmp)
        sdk = root / "sdk"
        subprocess.run(["dpkg-deb", "-x", package.resolve(), sdk], check=True)
        project = root / "project"
        project.mkdir()
        (project / "main.c").write_bytes(SOURCE.read_bytes())
        env = dict(os.environ, CC65_HOME=str(sdk / "usr/share/cc65"),
                   PATH=str(sdk / "usr/bin") + os.pathsep + os.environ["PATH"])
        command = [str(sdk / "usr/bin/cl65"), "-t", "lynx", "-O"]
        if silent:
            command += ["-D", "FRAME_LYNX_SILENT"]
        subprocess.run(command + ["-o", "frame.lnx", "main.c"],
                       cwd=project, env=env, check=True)
        rom = project / "frame.lnx"
        expected = SILENT_SHA if silent else ROM_SHA
        if rom.stat().st_size != (3820 if silent else 3940) or sha256(rom) != expected:
            raise ValueError("diagnostic ROM differs from the verified build")
        with output.open("xb") as stream:
            stream.write(rom.read_bytes())
    print(f"{expected}  {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="exact Debian cc65 2.19-2 amd64 .deb")
    parser.add_argument("output", type=Path)
    parser.add_argument("--silent", action="store_true")
    args = parser.parse_args()
    try:
        build(args.package, args.output, args.silent)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"build-lynx: {error}\n")


if __name__ == "__main__":
    main()
