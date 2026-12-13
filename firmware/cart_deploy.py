"""Build and publish the optional, card-wide cartridge shelf outside the boot release."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

# Build in a fresh output directory so Python cannot reuse timestamp-based
# bytecode for a same-size edit to the builder, procedural shells or font.
if __name__ == "__main__" and sys.argv[1:2] == ["build"]:
    sys.pycache_prefix = sys.argv[2]

import cart_theme  # noqa: E402

PACK = "cart.birdtheme"


def resolve(value: str) -> tuple[str, str | None]:
    # Prefer an exact id, then the longest matching id. Both may contain '-'.
    paths = cart_theme.THEMES.glob("*/theme.json")
    for path in sorted(paths, key=lambda p: len(p.parent.name), reverse=True):
        name = path.parent.name
        if value != name and not value.startswith(name + "-"):
            continue
        if path.parent.is_symlink() or path.is_symlink():
            raise SystemExit(f"unsafe BIRD_CART_THEME source: {path}")
        theme = json.loads(path.read_text())
        if theme.get("kind") != "cart-shelf":
            continue
        if value == name:
            return name, None
        variant = value[len(name) + 1:]
        if variant in theme.get("variants", {}):
            return name, variant
        raise SystemExit(f"unknown BIRD_CART_THEME variant {variant!r} for {name}")
    raise SystemExit(f"unknown BIRD_CART_THEME {value!r}: expected a cart-shelf theme id")


def build(output: Path) -> None:
    pack, _ = cart_theme.build(*resolve(os.environ["BIRD_CART_THEME"]))
    checksum = hashlib.sha256(pack).hexdigest()
    (output / PACK).write_bytes(pack)
    (output / (PACK + ".sha256")).write_text(checksum + "\n")
    print(f"{PACK}: {len(pack)} bytes, SHA-256: {checksum}")


def destination(data: Path) -> Path:
    for directory in (data, data / "Bird", data / "Bird/themes"):
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            raise SystemExit(f"unsafe cartridge shelf directory: {directory}")
    path = data / "Bird/themes" / PACK
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise SystemExit(f"unsafe cartridge shelf destination: {path}")
    return path


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install(output: Path, data: Path, expected: str) -> None:
    source = output / PACK
    target = destination(data)
    if source.is_symlink() or not source.is_file():
        raise SystemExit(f"unsafe cartridge shelf output: {source}")
    pack = source.read_bytes()
    if hashlib.sha256(pack).hexdigest() != expected:
        raise SystemExit(f"cartridge shelf build digest mismatch: {source}")
    if target.exists() and digest(target) == expected:
        return
    target.parent.mkdir(exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=target.parent, delete=False)
    staged = Path(tmp.name)
    try:
        with tmp:
            tmp.write(pack)
            tmp.flush()
            os.fsync(tmp.fileno())
        if digest(staged) != expected:
            raise SystemExit("cartridge shelf staging digest mismatch")
        os.replace(staged, target)
    finally:
        staged.unlink(missing_ok=True)
    if digest(target) != expected:
        raise SystemExit(f"cartridge shelf readback failed: {target}")


if __name__ == "__main__":
    command, *args = sys.argv[1:]
    if command == "check":
        resolve(os.environ["BIRD_CART_THEME"])
        if args:
            target = destination(Path(args[0]))
            print(digest(target) if target.exists() else "missing")
    elif command == "build":
        build(Path(args[0]))
    elif command == "install":
        install(Path(args[0]), Path(args[1]), args[2])
    else:
        raise SystemExit("expected check [DATA], build OUTPUT or install OUTPUT DATA SHA256")
