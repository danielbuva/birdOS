"""Test-only compile-time square contract and K1 kit proposal."""
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
KIT=ROOT/"apps/kit"


def replace_once(text,old,new):
    assert text.count(old)==1,old
    return text.replace(old,new,1)


def contract(at):
    normal=ROOT/"launcher/bird-device-contract.h"
    square=at/"square.h"
    square.write_text(replace_once(replace_once(normal.read_text(),
        "#define BIRD_DEVICE_FB_HEIGHT 480U","#define BIRD_DEVICE_FB_HEIGHT 720U"),
        "#define BIRD_DEVICE_FB_MAPPING_BYTES 1382400U","#define BIRD_DEVICE_FB_MAPPING_BYTES 2073600U"))
    return normal,square


def kit_source():
    kit=(KIT/"bird-kit.c").read_text()
    proposal=kit
    for old,new in (
        ("(396 - l->y)", "(KIT_H - 84 - l->y)"),
        ("one_line(404, KIT_QUIET, text);", "one_line(KIT_H - 76, KIT_QUIET, text);"),
        ("hint_line(440, text);", "hint_line(KIT_H - 40, text);"),
    ):
        proposal=replace_once(proposal,old,new)
    return kit,proposal
