#!/usr/bin/env python3
"""Encrypt a card's parts for a few testers, and print their link (README.md, "A build for testers").

usage: testers.py PARTS OUT --key KEYFILE --source ARCHIVE [--source-apart] [--page URL]

PARTS is what card_parts.py wrote. OUT must not exist. KEYFILE is made if it isn't there;
it must stay outside the repository, and whoever has its contents can read the build.
ARCHIVE is the changed bootloader source (.tar.gz, .tar.xz or .zip). Its license gives
everyone who gets the card a right to it, so no build goes out without it. It lies in OUT,
encrypted like the rest. With --source-apart it doesn't: send it to each tester with
the link, under the name printed.
Needs the cryptography package.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys

HERE = Path(__file__).resolve().parent
PAGE = "https://danielbuva.github.io/birdOS/"


def key_from(path: Path) -> bytes:
    if HERE.parent in path.resolve().parents:
        raise SystemExit("the key must stay outside the repository")
    if not path.exists():
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("=") + "\n")
    text = path.read_text().strip()
    if not re.fullmatch("[A-Za-z0-9_-]{43}", text):
        raise SystemExit(f"{path} is not a testers key")
    return base64.urlsafe_b64decode(text + "=")


def encrypt(parts: Path, out: Path, key: bytes, source: Path, apart=False) -> dict:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    check = runpy.run_path(str(HERE / "check-card.py"))["check"]
    offer = json.loads((HERE.parent / "site/catalog.json").read_text())["offer"]
    raw = (parts / "card.json").read_bytes()
    plan = json.loads(raw)
    name = re.fullmatch(r"v(\d+\.\d+\.\d+-dev\.\d+)-i[0-9a-f]{7}", plan.get("name", ""))
    if not name:
        raise SystemExit("only a development build (v1.2.3-dev.1-i0000000) goes to testers")
    build = dict(label=name[1], release=plan["name"], sha256=hashlib.sha256(raw).hexdigest())
    kind = re.search(r"\.(tar\.gz|tar\.xz|zip)$", source.name)
    if not kind or not source.is_file() or not 0 < source.stat().st_size < check.__globals__["FILE_LIMIT"]:
        raise SystemExit("the source must be one .tar.gz, .tar.xz or .zip under 100 MB")
    build["source"] = f"birdOS-{name[1]}-bootloader-source{kind[0]}"
    if apart:
        build["apart"] = True
    # The same checks as for a release, but testers get every theme the card holds.
    check(parts, dict(offer, cleared=sorted(plan.get("apps", {})), download=build))
    out.mkdir()
    files = {"build": json.dumps(build).encode(), **{p.name: p.read_bytes() for p in parts.iterdir()}}
    if not apart:
        files["source"] = source.read_bytes()
    for file, data in files.items():
        nonce = os.urandom(12)
        (out / file).write_bytes(nonce + AESGCM(key).encrypt(nonce, data, file.encode()))
    return build


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("parts", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--source-apart", action="store_true")
    parser.add_argument("--page", default=PAGE)
    args = parser.parse_args()
    key = key_from(args.key)
    build = encrypt(args.parts, args.out, key, args.source, args.source_apart)
    size = sum(p.stat().st_size for p in args.out.iterdir())
    print(f"{build['release']}: {len(list(args.out.iterdir()))} files, {size / 1e6:.0f} MB in {args.out}")
    if args.source_apart:
        sha = hashlib.sha256(args.source.read_bytes()).hexdigest()
        print(f"Send with the link: {args.source}, named {build['source']}, sha256 {sha}")
    print(f"Testers' link (keep it private): {args.page}#testers={base64.urlsafe_b64encode(key).decode().rstrip('=')}")


if __name__ == "__main__":
    sys.exit(main())
