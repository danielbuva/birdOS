#!/usr/bin/env python3
"""T3j: native check of the optional recompiler file-dialog stand-in.

This is the stand-in's own no-argument ABI, not an invocation of actual GTK
or a recompiled game. No display or Vulkan facility is required.
"""
import ctypes
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "apps/vulkan/recomp.c"
CC = shutil.which("cc")
READELF = shutil.which("readelf")
if sys.platform != "linux" or not CC or not READELF:
    print("SKIP: dialog stand-in needs a Linux compiler and readelf")
    sys.exit(77)

# Dialog discovery and normal cancellation, as provided by the stand-in.
EXPECTED = (
    "g_free", "g_signal_connect_data", "g_signal_handler_disconnect", "g_slist_free",
    "g_slist_length", "g_slist_nth_data", "g_type_check_instance_cast",
    "g_type_check_instance_is_a", "gdk_window_get_events", "gdk_window_set_events",
    "gdk_x11_display_get_type", "gdk_x11_get_server_time", "gtk_dialog_add_button",
    "gtk_dialog_get_type", "gtk_dialog_run", "gtk_events_pending",
    "gtk_file_chooser_add_filter", "gtk_file_chooser_dialog_new",
    "gtk_file_chooser_get_current_name", "gtk_file_chooser_get_filename",
    "gtk_file_chooser_get_filenames", "gtk_file_chooser_get_filter",
    "gtk_file_chooser_get_type", "gtk_file_chooser_set_current_folder",
    "gtk_file_chooser_set_current_name", "gtk_file_chooser_set_do_overwrite_confirmation",
    "gtk_file_chooser_set_select_multiple", "gtk_file_filter_add_pattern",
    "gtk_file_filter_new", "gtk_file_filter_set_name", "gtk_init_check",
    "gtk_main_iteration", "gtk_widget_destroy", "gtk_widget_get_display",
    "gtk_widget_get_type", "gtk_widget_get_window", "gtk_widget_show_all",
    "gtk_window_get_type", "gtk_window_present_with_time",
)

with tempfile.TemporaryDirectory(prefix="bird-recomp-stub-") as tmp:
    library = Path(tmp) / "libgtk-3.so.0"
    subprocess.run([CC, "-Os", "-s", "-shared", "-fPIC", "-nostdlib",
                    "-Wall", "-Wextra", "-Werror", "-Wl,-z,max-page-size=4096",
                    f"-Wl,-soname,{library.name}", "-o", library, SOURCE],
                   check=True, timeout=30)
    dynamic = subprocess.check_output([READELF, "-d", library], text=True)
    assert "(NEEDED)" not in dynamic
    assert "(SONAME)" in dynamic and f"[{library.name}]" in dynamic
    stub = ctypes.CDLL(str(library))
    for name in EXPECTED:
        call = getattr(stub, name)
        call.argtypes = []
        call.restype = ctypes.c_long
        for _ in range(3):
            assert call() == 0, name

print(f"PASS {len(EXPECTED)} native stand-in exports, zero return on each ordinary call, no linked runtime libraries")
