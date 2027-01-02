#!/usr/bin/env python3
"""BB3: ordinary Calculator task scripts from its visible controls."""
from pathlib import Path
import json
import sys
import tempfile

CASES = Path(__file__).with_name("conformance") / "calculator"
sys.dont_write_bytecode = True
sys.path.insert(0, str(CASES))
from adapter import Calculator, build, compiler, visible_value


def main():
    if sys.platform != "linux" or not compiler():
        print("SKIP: native Linux compiler required")
        return 77
    cases = json.loads((CASES / "presses.json").read_text())
    with tempfile.TemporaryDirectory(prefix="bird-calculator-conformance-") as tmp:
        work = Path(tmp)
        exe = build(work)
        initial = None
        for case in cases:
            home = work / case["name"]
            home.mkdir()
            ui = Calculator(exe, home)
            try:
                frame = ui.frame()
                if initial is None:
                    initial = frame
                else:
                    assert initial == frame, "Calculator must reopen with no remembered expression"
                for index, step in enumerate(case["steps"]):
                    for button in step["buttons"]:
                        ui.press(button)
                    calculated = ui.frame()
                    literal_home = work / ("literal-" + case["name"] + "-" + str(index))
                    literal_home.mkdir()
                    literal = Calculator(exe, literal_home)
                    try:
                        blank = literal.frame()
                        assert blank == initial
                        for button in step["literal_reference_buttons"]:
                            literal.press(button)
                        assert visible_value(blank, literal.frame(), calculated), (case["name"], step["visible_result"])
                        literal.close()
                    finally:
                        if literal.app.process.poll() is None:
                            literal.app.end(0)
                    assert not list(literal_home.iterdir())
                ui.close()
            finally:
                if ui.app.process.poll() is None:
                    ui.app.end(0)
            # Calculator is not a persistent app.
            assert not list(home.iterdir())
            print("PASS", case["name"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
