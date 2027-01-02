#!/usr/bin/env python3
"""BF3 external screen evidence across the three panel sizes and ten UI languages.

Captures only; visual observations are separate from automated completeness.
"""
import argparse
import json
from pathlib import Path
import os
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
DATA=Path(__file__).with_name("conformance")/"screen-audit"
sys.path.insert(0,str(DATA))
from adapter import audit, APPS, SHAPES, LANGUAGES

EXPECTED = {"calculator": 3, "clock": 10, "notes": 3, "guide": 3,
            "playtime": 7, "battery": 3, "shortcuts": 6, "licenses": 3}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True,
                        help="new empty folder outside the repository for screenshot evidence")
    parser.add_argument("--tree",type=Path,default=Path(__file__).resolve().parents[3],
                        help="source checkout")
    parser.add_argument("--apps",nargs="+",choices=tuple(APPS),default=list(APPS))
    args=parser.parse_args()
    if sys.platform!="linux" or not shutil.which(os.environ.get("CC","cc")):
        print("SKIP: Linux and native compiler required")
        return 77
    root=args.tree.resolve()
    output=args.output.resolve()
    if output==root or root in output.parents:
        parser.error("output must be outside the source checkout")
    output.mkdir(parents=True,exist_ok=True)
    if any(output.iterdir()):
        parser.error("output must be empty")
    with tempfile.TemporaryDirectory(prefix="bird-screen-audit-") as temporary:
        rows=audit(root,Path(temporary),output,args.apps)
    (output/"observations.json").write_text(json.dumps(rows,indent=2,ensure_ascii=False)+"\n")
    paths=[(r["width"],r["height"],r["language"],r["file"]) for r in rows]
    assert len(paths)==len(set(paths))
    assert len(rows)==sum(EXPECTED[app] for app in args.apps)*len(SHAPES)*len(LANGUAGES)
    # This count verifies actual frames, not the absence of clipped text.
    print(f"Captured {len(rows)} whole panels; inspect PNGs and observations.json. No automatic text-fit claim.")
    return 0


if __name__=="__main__":
    sys.exit(main())
