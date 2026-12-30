#!/usr/bin/env python3
"""Positive build-time patch metadata index with entirely invented records.

No game, patch, archive, content fetch or player. The real metadata builder
joins original and patched names and emits a deterministic compact catalogue.
"""
import importlib.util
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("patch_catalog", ROOT/"apps/patches/index.py")
index = importlib.util.module_from_spec(spec)
spec.loader.exec_module(index)


def game(name, roms, description="", page=""):
    rows = ['game (', f'    name "{name}"']
    if description:
        rows.append(f'    description "{description}"')
    if page:
        rows.append(f'    patch "{page}"')
    rows.extend(f'    rom ( name "{file}" size {size} crc {crc} )'
                for file,size,crc in roms)
    return "\n".join(rows+[')'])+"\n"


def put(root, folder, system, records):
    path = root/"metadat"/folder/(system+".dat")
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text("".join(records),encoding="utf-8")


with tempfile.TemporaryDirectory(prefix="bird-patch-catalog-ordinary-") as tmp:
    root=Path(tmp)
    gba="Nintendo - Game Boy Advance"
    saturn="Sega - Saturn"
    exact=game("Original One (USA)",[("original-one.gba",131072,"A1000001")])
    put(root,"no-intro",gba,[
        exact,game("Original-Two",[("original-two.gba",262144,"A1000002")]),
        game("Original Three (Europe)",[("original-three-eu.gba",524288,"A1000003")]),
    ])
    put(root,"redump",gba,[
        exact,game("Original Three (Japan)",[("original-three-jp.gba",524288,"A1000004")]),
    ])
    put(root,"hacks",gba,[
        game("Original One (USA) [T-En]",[("translated.gba",140000,"B2000001")],
            "English translation by Original Team","https://example.invalid/one"),
        game("Original Two [T-Ja]",[("translated-two.gba",270000,"B2000002")],
            "Japanese translation by Original Team","https://example.invalid/two"),
        game("Original Three [Hack]",[("original-mod.gba",530000,"B2000003")],
            "Original example change","https://example.invalid/three"),
    ])
    put(root,"redump",saturn,[game("Original Disc",[("original.cue",128,"C3000001"),
                                               ("original.bin",400000,"C3000002")])])
    put(root,"hacks",saturn,[game("Original Disc [Hack]",[("example.cue",130,"D4000001"),
                                                   ("example.bin",402000,"D4000002")],
                                "Original disc change","https://example.invalid/disc")])
    expected=[
        "a1000001\t131072\tGBA\tENGLISH TRANSLATION\tby Original Team\texample.invalid/one\tb2000001\t140000",
        "a1000002\t262144\tGBA\tTRANSLATION\tby Original Team\texample.invalid/two\tb2000002\t270000",
        "a1000003\t524288\tGBA\tHACK\tOriginal example change\texample.invalid/three\tb2000003\t530000",
        "a1000004\t524288\tGBA\tHACK\tOriginal example change\texample.invalid/three\tb2000003\t530000",
        "c3000002\t400000\tSATURN\tHACK\tOriginal disc change\texample.invalid/disc\td4000002\t402000",
    ]
    before={p.relative_to(root):p.read_bytes() for p in root.rglob("*.dat")}
    rows,total,unmatched=index.build(root)
    assert (rows,total,unmatched)==(expected,4,0),(rows,total,unmatched)
    assert index.build(root)==(expected,4,0)
    assert {p.relative_to(root):p.read_bytes() for p in root.rglob("*.dat")}==before
print("PASS: exact, normalized, region-alternative, duplicate and disc metadata joins; inputs unchanged")
