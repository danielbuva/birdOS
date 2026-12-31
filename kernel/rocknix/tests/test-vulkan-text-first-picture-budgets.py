#!/usr/bin/env python3
"""V3: isolated actual Vulkan text paint, not the GPU cube or startup."""
from pathlib import Path
from app_first_picture_budget import check_first_picture
check_first_picture("vulkan-text", [Path(__file__).with_name("vulkan-page-ordinary-host.c")])
