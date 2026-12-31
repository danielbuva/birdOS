#!/usr/bin/env python3
"""Q10: compile the actual Vulkan diagnostic, never run it."""
from pathlib import Path
import runpy
import sys
sys.argv.append("--check")
runpy.run_path(str(Path(__file__).with_name("test-vulkan-page-compilers.py")),run_name="__main__")
