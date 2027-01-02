"""Current shortcut-settings UI adapter (only program execution and output files)."""
from pathlib import Path
import os
import subprocess
import sys

# The family test does not assume a particular language, code layout, or toolchain.
# This adapter is where the present program's build and emulated display plumbing live.
def build(source, binary):
    subprocess.run(
        [os.environ.get("CC", "cc"), "-std=gnu11", "-O1",
         "-Wall", "-Wextra", "-Werror", "-o", str(binary),
         str(source / "apps/shortcuts/shortcuts.c"),
         str(source / "apps/kit/bird-kit.c"),
         str(source / "apps/kit/qrcodegen.c")],
        check=True, timeout=90,
    )


def open_with_buttons(source, binary, state, buttons):
    """Run on the existing kit's ordinary file-panel/button-pipe adapter."""
    sys.path.insert(0, str(source / "apps/kit"))
    from try_app import App

    # No device, real user file, or installed system settings are inputs.
    controls = state.parent / "display-controls"
    controls.mkdir(exist_ok=True)
    for filename in ("layout", "style"):
        (controls / filename).write_bytes(b"")
    env = {
        "BIRD_STATE": str(state),
        "KIT_LANGUAGE": "en",
        "KIT_WORDS": str(controls),
        "KIT_LAYOUT": str(controls / "layout"),
        "KIT_LAYOUT_STYLE": str(controls / "style"),
        "KIT_CONTROLS": str(controls / "absent"),
    }
    app = App([str(binary)], env)
    try:
        app.settle(0.3)
        first = app.pixels()
        assert first and any(first), "no first frame from settings app"
        for button in buttons:
            app.press(button)
        app.press("b")
        assert app.end() == 0, "settings app did not close normally"
        return first
    finally:
        if app.process.poll() is None:
            app.end()
