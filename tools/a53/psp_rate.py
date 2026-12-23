#!/usr/bin/env python3
"""Read ordinary PPSSPP v1.20.2 INIs offline; never modify settings.

The result is an inference from files, not proof of runtime settings or game FPS.
"""
import argparse
import json
from pathlib import Path
import re

# Graphics/CPU settings in pinned afbc66a3 Core/Config.cpp.
# Non-VR H700 defaults; dynamic defaults remain unknown. Title files normally
# contain PER_GAME fields only; LoadGameConfig reads all present setting keys.
FIELDS = {
    "Graphics": {"FrameSkip": (int, 0), "AutoFrameSkip": (bool, False),
                 "RenderDuplicateFrames": (bool, False), "ShaderChainRequires60FPS": (bool, False),
                 "SkipBufferEffects": (bool, False), "VerticalSync": (bool, True),
                 "FrameRate": (int, 0), "FrameRate2": (int, -1),
                 "InternalResolution": (int, None), "SkipGPUReadbackMode": (int, 0),
                 "InflightFrames": (int, 3), "MultiThreading": (bool, True),
                 "LogFrameDrops": (bool, False), "iShowStatusFlags": (int, 0)},
    "CPU": {"CPUSpeed": (int, 0), "CPUCore": (int, None)},
    "Sound": {"Enable": (bool, True)},
}
LEGACY = {"vsyncinterval", "vsync", "frameskiptype", "forcemaxemulatedfps"}


def parse(text, label, warnings):
    result, section = {}, None
    interesting = {s.lower(): {k.lower() for k in keys} for s, keys in FIELDS.items()}
    interesting["graphics"] |= LEGACY
    for line_no, raw in enumerate(text.splitlines(), 1):
        line = raw.strip().removeprefix("\ufeff").strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line[0] == "[" and "]" in line:
            name = line[1:line.index("]")].lower()
            if name not in interesting:
                section = None
            elif name in result:
                warnings.append(f"{label}:{line_no}: duplicate [{name}], first section wins")
                section = None
            else:
                section = name
                result[section] = {}
            continue
        if section is None or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().lower()
        if key not in interesting[section]:
            continue
        if key in result[section]:
            warnings.append(f"{label}:{line_no}: duplicate {key}, first key wins")
            continue
        value = value.strip()
        # Normal writer output, quotes and # comments. Unusual escaped values
        # are not guessed; typed parser below marks them unknown.
        if not (value.startswith('"') and value.endswith('"')):
            value = value.split("#", 1)[0].strip()
        if value.startswith('"') and value.endswith('"'):
            value = value[1:-1]
        result[section][key] = (value, line_no)
    return result


def typed(raw, kind):
    if kind is bool:
        return {"true": True, "false": False, "1": True, "0": False}.get(raw.lower())
    # Refuse unusual integer syntax instead of modeling every C++ stream conversion.
    if not re.fullmatch(r"[+-]?[0-9]{1,10}", raw):
        return None
    n = int(raw)
    return n if -(2**31) <= n < 2**31 else None


def analyze(global_text, title_text=None):
    warnings, fields, legacy = [], {}, []
    for section, keys in FIELDS.items():
        for key, (_, default) in keys.items():
            fields[key] = {"value": default, "source": "upstream non-VR default" if default is not None else "dynamic default (unknown)"}
    for label, text in (("global", global_text), ("title", title_text)):
        if text is None:
            continue
        parsed = parse(text, label, warnings)
        for key in sorted(LEGACY):
            if key in parsed.get("graphics", {}):
                value, line = parsed["graphics"][key]
                legacy.append({"key": key, "value": value, "source": label, "line": line})
        for section, keys in FIELDS.items():
            for key, (kind, _) in keys.items():
                item = parsed.get(section.lower(), {}).get(key.lower())
                if item is None:
                    continue
                raw, line = item
                value = typed(raw, kind)
                if value is None:
                    warnings.append(f"{label}:{line}: {key} value isn't reviewed writer syntax; runtime unknown")
                fields[key] = {"value": value, "source": label, "line": line}
        # Global and game loads each perform this cleanup. Do not resurrect
        # globally cleared SkipBufferEffects when title changes auto.
        if fields["AutoFrameSkip"]["value"] is True and fields["SkipBufferEffects"]["value"] is True:
            fields["SkipBufferEffects"] = {"value": False, "source": f"{label} post-load cleanup", "previous": fields["SkipBufferEffects"]}
    n, auto, buf = (fields[k]["value"] for k in ("FrameSkip", "AutoFrameSkip", "SkipBufferEffects"))
    mode, ratio = "unknown", None
    if n == 0:
        mode, ratio = "no configured skipping", "1/1"
    elif isinstance(n, int) and n > 0 and auto is False:
        mode, ratio = "fixed skipping", f"1/{n+1}"
    elif isinstance(n, int) and n > 0 and auto is True and buf is False:
        mode = "adaptive skipping"
    elif isinstance(n, int) and n > 0 and auto is True and buf is True:
        mode, ratio = "fixed skipping", f"1/{n+1}"
    duplicate = fields["RenderDuplicateFrames"]["value"]
    if n is not None and n != 0 or duplicate is False or buf is True:
        duplicate_possible = False
    elif duplicate is True and n == 0 and buf is False:
        duplicate_possible = True
    else:
        duplicate_possible = None
    return {"settings": fields, "legacy_not_current_keys": legacy, "warnings": warnings,
            "source_model": {"mode": mode, "regular_flip_opportunity_draw_ratio": ratio,
                             "configured_duplicate_path": duplicate_possible,
                             "note": "Configured skipping is not measured game FPS; dirty/actual flip and emulated VPS/audio must be measured separately. Shader-driven duplicates, runtime, appended config, compatibility and present-mode constraints remain unverified."}}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("global_ini", type=Path)
    p.add_argument("--title", type=Path, help="the actual title's _ppsspp.ini, if present")
    args = p.parse_args()
    print(json.dumps(analyze(args.global_ini.read_text(encoding="utf-8-sig"),
                             args.title.read_text(encoding="utf-8-sig") if args.title else None),
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
